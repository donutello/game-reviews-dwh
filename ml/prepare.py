"""Превращает разметку языковых моделей в цели обучения ученика и эталон контрольной выборки.

- Веса учителей: на dev — каппа Коэна каждого учителя с большинством остальных (идея: доверять учителю настолько,
  насколько он согласен с остальными; dev не используется для итоговой оценки).
- Обучающие отзывы: те, которые разметили все учителя, поэтому мягкий и жёсткий варианты учатся на одних отзывах.
- Мягкая цель обучающего отзыва: взвешенное голосование учителей по каждому аспекту.
- Жёсткая цель: только метка локальной модели qwen (вариант «один учитель»).
- Эталон контрольной выборки: большинство трёх сильных моделей (значение, на котором сошлись две из трёх,
  иначе — «нет»).
Пишет data/work/gpu/{train,dev,control}.jsonl и data/work/gpu/weights.json.
"""

import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.metrics import cohen_kappa_score

from ml.common import ASPECTS, QWEN, ROOT, SAMPLES, STRONG, TEACHERS, labels, model_input, read_jsonl, to_classes

OUT = ROOT / "data" / "work" / "gpu"


def majority(votes: list[int]) -> int:
    value, n = Counter(votes).most_common(1)[0]
    return value if n > len(votes) / 2 else 0


def teacher_weights(dev_labels: dict[str, dict]) -> dict[str, float]:
    weights = {}
    for t in dev_labels:
        others = [o for o in dev_labels if o != t]
        ids = [i for i in dev_labels[t] if all(i in dev_labels[o] for o in others)]
        if not others or len(ids) < 200:
            continue
        mine, theirs = [], []
        for i in ids:
            mine += to_classes(dev_labels[t][i])
            cols = [to_classes(dev_labels[o][i]) for o in others]
            theirs += [majority([c[a] for c in cols]) if len(cols) > 1 else cols[0][a] for a in range(len(ASPECTS))]
        weights[t] = round(max(0.0, cohen_kappa_score(mine, theirs)), 4)
    return weights


def soft_target(review_id, teacher_labels, weights):
    total, dist = 0.0, np.zeros((len(ASPECTS), 3))
    for t, labs in teacher_labels.items():
        if review_id in labs and weights.get(t, 0) > 0:
            dist[np.arange(len(ASPECTS)), to_classes(labs[review_id])] += weights[t]
            total += weights[t]
    return (dist / total).round(4).tolist() if total else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev_labels = {t: labels("dev", t) for t in TEACHERS}
    missing = [t for t, v in dev_labels.items() if len(v) < 200]
    if missing:
        raise SystemExit(f"too few dev labels to weigh {missing}: finish the labelling first")
    weights = teacher_weights(dev_labels)
    print("teacher weights:", weights)
    stats = {"weights": weights}
    for name in ("train", "dev", "control"):
        items = read_jsonl(SAMPLES / f"{name}.jsonl")
        teach = {t: labels(name, t) for t in weights}
        qwen = teach.get(QWEN, {})
        strong = {m: labels(name, m) for m in STRONG} if name == "control" else {}
        rows, used = [], Counter()
        for it in items:
            soft = soft_target(it["id"], teach, weights)
            if soft is None or it["id"] not in qwen:
                continue
            n_teachers = sum(it["id"] in teach[t] for t in teach)
            if name == "train" and n_teachers < len(teach):
                continue
            used.update(t for t in teach if it["id"] in teach[t])
            row = {"id": it["id"], "rating": it["rating"],
                   "text": model_input(it["product_type"], it["product"], it["title"], it["text"]),
                   "soft": soft, "hard": to_classes(qwen[it["id"]]),
                   "consensus": [int(np.argmax(s)) for s in soft],
                   "n_teachers": n_teachers}
            if strong:
                if not all(it["id"] in strong[m] for m in STRONG):
                    continue
                cols = [to_classes(strong[m][it["id"]]) for m in STRONG]
                row["reference"] = [majority([c[a] for c in cols]) for a in range(len(ASPECTS))]
            rows.append(row)
        with open(OUT / f"{name}.jsonl", "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        stats[name] = {"reviews": len(rows), "labelled_by": dict(used)}
        print(name, stats[name])
    (OUT / "weights.json").write_text(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
