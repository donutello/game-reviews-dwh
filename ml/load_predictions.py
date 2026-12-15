"""Загрузка результатов нейросетевой части в хранилище (схема ml), откуда их берёт dbt.

  python -m ml.load_predictions labels                     разметка выборок -> ml.llm_labels (и как запуски моделей)
  python -m ml.load_predictions run <имя> [--production]   предсказания ученика по всему корпусу -> ml.predictions
  python -m ml.load_predictions eval                       data/work/eval/*.csv -> ml.model_eval, ml.method_cost

Выполняется в контейнере tools (переменные окружения PG* указывают на хранилище).
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
import psycopg
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "data" / "work"
SPEC_KEYS = None


def aspects():
    import tomllib
    return [a["key"] for a in tomllib.loads((ROOT / "llm" / "aspects.toml").read_text())["aspect"]]


def load_labels(con):
    keys = aspects()
    con.execute("truncate ml.llm_labels")
    con.execute("delete from ml.predictions where model_run like 'llm:%'")
    con.execute("delete from ml.model_runs where model_run like 'llm:%'")
    n = 0
    for set_dir in sorted((WORK / "labels").iterdir()):
        if set_dir.name in ("pilot", "probe"):
            continue
        for f in sorted(set_dir.glob("*__*.jsonl")):
            model = f.name.split("__")[0]
            rows = [json.loads(l) for l in f.read_text().splitlines()]
            rows = [r for r in rows if not r.get("void")]
            with con.cursor() as cur:
                with cur.copy("copy ml.llm_labels (review_id, sample_set, model, neg, pos) from stdin") as cp:
                    for r in rows:
                        cp.write_row((r["id"], set_dir.name, model, r["neg"], r["pos"]))
                run = f"llm:{model}"
                cur.execute("insert into ml.model_runs (model_run, method, description) values (%s, 'llm', %s) "
                            "on conflict (model_run) do nothing", (run, f"Разметка языковой моделью {model}"))
                with cur.copy("copy ml.predictions (review_id, model_run, neg, pos, neg_set, pos_set) from stdin") as cp:
                    for r in rows:
                        neg = [1.0 if k in r["neg"] else 0.0 for k in keys]
                        pos = [1.0 if k in r["pos"] else 0.0 for k in keys]
                        cp.write_row((r["id"], run, neg, pos, [i + 1 for i, v in enumerate(neg) if v],
                                      [i + 1 for i, v in enumerate(pos) if v]))
            n += len(rows)
    print(f"{n} LLM labels loaded")


def load_run(con, name, production):
    run_dir = WORK / "runs" / name
    meta = json.loads((run_dir / "metrics.json").read_text())
    table = pq.read_table(run_dir / "predictions.parquet")
    con.execute("delete from ml.predictions where model_run = %s", (name,))
    con.execute("insert into ml.model_runs (model_run, method, description, params) values (%s, 'student', %s, %s) "
                "on conflict (model_run) do update set params = excluded.params",
                (name, f"Нейросеть {meta['base']} ({meta['target']})", json.dumps(meta)))
    if production:
        con.execute("update ml.model_runs set is_production = (model_run = %s)", (name,))
    n = 0
    with con.cursor() as cur:
        with cur.copy("copy ml.predictions (review_id, model_run, neg, pos, neg_set, pos_set) from stdin") as cp:
            for batch in table.to_batches(100_000):
                ids = batch.column("id").to_pylist()
                neg = np.array(batch.column("neg").to_pylist(), dtype=np.float32)
                pos = np.array(batch.column("pos").to_pylist(), dtype=np.float32)
                none = 1.0 - neg - pos
                label = np.stack([none, neg, pos], -1).argmax(-1)
                for i, rid in enumerate(ids):
                    cp.write_row((rid, name, neg[i].round(4).tolist(), pos[i].round(4).tolist(),
                                  (np.where(label[i] == 1)[0] + 1).tolist(), (np.where(label[i] == 2)[0] + 1).tolist()))
                n += len(ids)
                print(f"{n} predictions", flush=True)
    print(f"run {name}: {n} predictions loaded, production={production}")


def load_eval(con):
    ev = WORK / "eval"
    con.execute("truncate ml.model_eval")
    with open(ev / "model_eval.csv") as f, con.cursor() as cur:
        rows = [(r["method"], None, r["aspect"], r["polarity"], float(r["precision"]), float(r["recall"]),
                 float(r["f1"]), int(r["support"]), "control-1000", None) for r in csv.DictReader(f)]
        cur.executemany("insert into ml.model_eval values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", rows)
    con.execute("create table if not exists ml.method_cost (method text, kind text, tokens_per_review real, "
                "weighted_per_review real, seconds_per_call real, reviews_per_second_gpu real, corpus_seconds real, "
                "train_seconds real)")
    con.execute("truncate ml.method_cost")
    with open(ev / "method_cost.csv") as f, con.cursor() as cur:
        num = lambda v: float(v) if v not in ("", None) else None
        cur.executemany("insert into ml.method_cost values (%s,%s,%s,%s,%s,%s,%s,%s)", [
            (r["method"], r["kind"], num(r.get("tokens_per_review")), num(r.get("weighted_per_review")),
             num(r.get("seconds_per_call")), num(r.get("reviews_per_second_gpu")), num(r.get("corpus_seconds")),
             num(r.get("train_seconds"))) for r in csv.DictReader(f)])
    agreement = json.loads((ev / "panel_agreement.json").read_text())
    con.execute("insert into meta.load_log values (now(), 'panel_agreement', %s)", (json.dumps(agreement, ensure_ascii=False),))
    print(f"{len(rows)} evaluation rows loaded")


def load_embeddings(con, name):
    """Векторы отзывов (усреднённые выходы кодировщика) в mart.review_embedding для pgvector."""
    table = pq.read_table(WORK / "runs" / name / "embeddings.parquet")
    con.execute("drop table if exists mart.review_embedding")
    con.execute("create table mart.review_embedding (review_hk text primary key, embedding halfvec(768))")
    with con.cursor() as cur:
        with cur.copy("copy mart.review_embedding (review_hk, embedding) from stdin") as cp:
            for batch in table.to_batches(20_000):
                for rid, vec in zip(batch.column("id").to_pylist(), batch.column("embedding").to_pylist()):
                    cp.write_row((rid, "[" + ",".join(f"{v:.4f}" for v in vec) + "]"))
    print(con.execute("select count(*) from mart.review_embedding").fetchone()[0], "embeddings loaded")


if __name__ == "__main__":
    with psycopg.connect(autocommit=True) as con:
        if sys.argv[1] == "labels":
            load_labels(con)
        elif sys.argv[1] == "run":
            load_run(con, sys.argv[2], "--production" in sys.argv)
        elif sys.argv[1] == "eval":
            load_eval(con)
        elif sys.argv[1] == "embeddings":
            load_embeddings(con, sys.argv[2])
