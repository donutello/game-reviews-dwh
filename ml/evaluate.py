"""Оценка каждого метода на контрольной выборке относительно эталона панели сильных моделей.

Методы: сами языковые модели (их разметка), базовые методы (ml/baselines.py) и модели-ученики
(runs/<имя>/control.jsonl с машины с видеокартой). Для каждого аспекта и тональности: точность, полнота и F1 вопроса
«да/нет» «ругают (хвалят) ли этот аспект?»; строки "__macro__" усредняют F1 по аспектам.
Также согласие самой панели (α Криппендорфа по аспектам) и стоимость и скорость каждого метода.
Пишет data/work/eval/{model_eval.csv, panel_agreement.json, method_cost.csv, summary.json}.
"""

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from ml.common import ASPECTS, COMPARE, LABELS, QWEN, ROOT, STRONG, TEACHERS, labels, read_jsonl, to_classes

EVAL = ROOT / "data" / "work" / "eval"
GPU = ROOT / "data" / "work" / "gpu"
RUNS = ROOT / "data" / "work" / "runs"

NAMES = {QWEN: "LLM-учитель qwen3.8-flash (локально)", "gpt-6-luna": "LLM gpt-6-luna (дешёвая)",
         "hy4flash": "LLM hy4flash (бесплатная)", "nemotron-3.5-super-vl": "LLM nemotron-3.5 (бесплатная)",
         "deepseek-v4.1-flash-1017": "LLM deepseek-v4.1-flash", "glm-5.3-flash": "LLM glm-5.3-flash",
         "keywords": "Ключевые слова", "tfidf-qwen": "TF-IDF + логрегрессия (метки qwen)",
         "tfidf-consensus": "TF-IDF + логрегрессия (консенсус учителей)"}


RUN_NAMES = {
    "modernbert-soft": "Нейросеть ModernBERT (основная: мягкие метки трёх учителей)",
    "modernbert-hard": "Нейросеть ModernBERT (жёсткие метки одного учителя qwen)",
    "distilbert-soft": "Нейросеть DistilBERT (мягкие метки трёх учителей)",
}
# Сравнение мягких и жёстких меток запускает каждый вариант с несколькими начальными значениями; "-s<seed>" — повтор.
SEED_RUN = re.compile(r"^modernbert-(soft|hard)(-s\d+)?$")


def labelled_reviews(model: str) -> int:
    """Отзывы, на которые модель ответила, во всех выборках, включая пустые ответы."""
    return sum(len(read_jsonl(f)) for s in ("train", "dev", "control") for f in (LABELS / s).glob(f"{model}__*.jsonl"))


def scores(pred: np.ndarray, gold: np.ndarray):
    rows = []
    for a, aspect in enumerate(ASPECTS):
        for c, pol in ((1, "neg"), (2, "pos")):
            p, g = pred[:, a] == c, gold[:, a] == c
            tp, fp, fn = int((p & g).sum()), int((p & ~g).sum()), int((~p & g).sum())
            prec = tp / (tp + fp) if tp + fp else 0.0
            rec = tp / (tp + fn) if tp + fn else 0.0
            f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
            rows.append({"aspect": aspect, "polarity": pol, "precision": prec, "recall": rec, "f1": f1, "support": int(g.sum())})
    out = list(rows)
    for pol in ("neg", "pos", "both"):
        sel = [r for r in rows if (pol == "both" or r["polarity"] == pol) and r["support"] >= 5]
        out.append({"aspect": "__macro__", "polarity": pol,
                    **{k: float(np.mean([r[k] for r in sel])) for k in ("precision", "recall", "f1")},
                    "support": sum(r["support"] for r in sel)})
    return out


def alpha_nominal(matrix: np.ndarray) -> float:
    """α Криппендорфа для номинальных данных; матрица = единицы x разметчики, без пропусков."""
    values = np.unique(matrix)
    coincid = defaultdict(float)
    for unit in matrix:
        m = len(unit)
        for i in range(m):
            for j in range(m):
                if i != j:
                    coincid[unit[i], unit[j]] += 1 / (m - 1)
    n_c = {v: sum(coincid[v, k] for k in values) for v in values}
    n = sum(n_c.values())
    d_o = sum(coincid[a, b] for a in values for b in values if a != b)
    d_e = sum(n_c[a] * n_c[b] for a in values for b in values if a != b) / (n - 1)
    return 1 - d_o / d_e if d_e else 1.0


def main():
    EVAL.mkdir(parents=True, exist_ok=True)
    control = read_jsonl(GPU / "control.jsonl")
    ids = [r["id"] for r in control]
    gold = np.array([r["reference"] for r in control])
    methods = {}
    for m in TEACHERS + COMPARE:
        lab = labels("control", m)
        if all(i in lab for i in ids):
            methods[NAMES.get(m, m)] = np.array([to_classes(lab[i]) for i in ids])
    for f in sorted((EVAL / "predictions").glob("*.jsonl")):
        p = {r["id"]: r["classes"] for r in read_jsonl(f)}
        if not all(i in p for i in ids):
            print(f"skipping {f.stem}: stale predictions")
            continue
        methods[NAMES.get(f.stem, f.stem)] = np.array([p[i] for i in ids])
    students, seeds = {}, {"soft": {}, "hard": {}}
    for run in sorted(RUNS.glob("*/control.jsonl")):
        meta = json.loads((run.parent / "metrics.json").read_text())
        p = {r["id"]: np.argmax(r["probs"], -1) for r in read_jsonl(run)}
        if not all(i in p for i in ids):
            print(f"skipping {run.parent.name}: it predicted an older control set")
            continue
        pred = np.array([p[i] for i in ids])
        seed_run = SEED_RUN.match(run.parent.name)
        if seed_run:
            seeds[seed_run.group(1)][meta.get("seed")] = round(next(
                r["f1"] for r in scores(pred, gold) if r["aspect"] == "__macro__" and r["polarity"] == "both"), 4)
            if seed_run.group(2):  # повтор учитывается только в сравнении, а не в таблицах и на дашборде
                continue
        name = RUN_NAMES.get(run.parent.name, f"Нейросеть {run.parent.name}")
        methods[name] = pred
        students[name] = meta

    rows = []
    for name, pred in methods.items():
        for r in scores(pred, gold):
            rows.append({"method": name, **r})
    with open(EVAL / "model_eval.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["method", "aspect", "polarity", "precision", "recall", "f1", "support"])
        w.writeheader()
        w.writerows(rows)

    # согласие самой панели и каждой сильной модели с двумя другими
    strong = {m: labels("control", m) for m in STRONG}
    mats = np.array([[to_classes(strong[m][i]) for m in STRONG] for i in ids])  # отзыв x разметчик x аспект
    agreement = {"alpha_by_aspect": {a: round(alpha_nominal(mats[:, :, k]), 3) for k, a in enumerate(ASPECTS)},
                 "alpha_all_cells": round(alpha_nominal(mats.transpose(0, 2, 1).reshape(-1, len(STRONG))), 3),
                 "full_agreement_share": round(float((mats.min(1) == mats.max(1)).mean()), 4),
                 "no_majority_cells": int(sum(len(set(mats[i, :, k])) == 3 for i in range(len(ids)) for k in range(len(ASPECTS)))),
                 "reviews": len(ids), "models": STRONG}
    (EVAL / "panel_agreement.json").write_text(json.dumps(agreement, indent=1, ensure_ascii=False))

    # стоимость и скорость каждого метода — по журналу запросов и запускам на видеокарте
    ledger = [json.loads(l) for l in (ROOT / "llm" / "ledger.jsonl").read_text().splitlines()]
    cost_rows = []
    for m in TEACHERS + COMPARE + STRONG:
        calls = [r for r in ledger if r["model"] == m and r["stage"].startswith("label")]
        if not calls:
            continue
        reviews = labelled_reviews(m)  # пустые ответы учитываются: за них тоже заплачено
        tokens = sum(r["prompt"] + r["completion"] for r in calls)
        cost_rows.append({"method": NAMES.get(m, m), "kind": "LLM",
                          "tokens_per_review": round(tokens / reviews), "weighted_per_review": round(sum(r["weighted"] for r in calls) / reviews, 1),
                          "seconds_per_call": round(np.mean([r["secs"] for r in calls]), 1)})
    for name, meta in students.items():
        cost_rows.append({"method": name, "kind": "student", "tokens_per_review": 0, "weighted_per_review": 0,
                          "reviews_per_second_gpu": meta.get("reviews_per_second_gpu"),
                          "corpus_seconds": meta.get("corpus_seconds"), "train_seconds": meta.get("train_seconds")})
    with open(EVAL / "method_cost.csv", "w", newline="") as f:
        keys = sorted({k for r in cost_rows for k in r})
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(cost_rows)

    summary = {r["method"]: round(r["f1"], 4) for r in rows if r["aspect"] == "__macro__" and r["polarity"] == "both"}
    (EVAL / "summary.json").write_text(json.dumps({"macro_f1": summary, "agreement": agreement, "seeds": seeds},
                                                  indent=1, ensure_ascii=False))
    for k, v in sorted(summary.items(), key=lambda x: -x[1]):
        print(f"{v:.3f}  {k}")
    print("panel alpha:", agreement["alpha_all_cells"])


if __name__ == "__main__":
    main()
