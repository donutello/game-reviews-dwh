"""Модель-ученик: предобученный кодировщик и по одному выходу на 3 класса для каждого аспекта (не упомянут / жалоба / похвала).

Выполняется в рабочем каталоге, который готовит ml/train.sh, на любой машине с видеокартой CUDA (или медленно на CPU).
  python train.py fit   --base answerdotai/ModernBERT-base --target soft --name modernbert-soft
  python train.py infer --name modernbert-soft --corpus corpus.parquet

fit: обучение на train.jsonl, сохраняется эпоха с лучшим macro-F1 на dev.jsonl (относительно консенсуса учителей),
пишет runs/<имя>/{model.pt, metrics.json, control.jsonl, dev.jsonl}. infer: вероятности для каждого отзыва корпуса
в runs/<имя>/predictions.parquet.
"""

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer

N_ASPECTS, N_CLASSES, MAX_LEN = 16, 3, 256
DEV = torch.device("cuda" if torch.cuda.is_available() else "cpu")


class Student(nn.Module):
    def __init__(self, base: str, **kw):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(base, **kw)
        self.head = nn.Linear(self.encoder.config.hidden_size, N_ASPECTS * N_CLASSES)

    def forward(self, input_ids, attention_mask):
        hidden = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
        pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1)       # среднее по настоящим токенам (без заполнения)
        return self.head(pooled).view(-1, N_ASPECTS, N_CLASSES)          # логиты по каждому аспекту


def read(path):
    return [json.loads(l) for l in Path(path).read_text().splitlines()]


def batches(tok, rows, size, shuffle, seed=0):
    """Пакеты из отзывов похожей длины (меньше заполнения); при обучении порядок пакетов перемешивается."""
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]["text"]))
    chunks = [order[i:i + size] for i in range(0, len(order), size)]
    if shuffle:
        np.random.default_rng(seed).shuffle(chunks)
    for idx in chunks:
        enc = tok([rows[i]["text"] for i in idx], truncation=True, max_length=MAX_LEN, padding=True, return_tensors="pt")
        yield idx, enc["input_ids"].to(DEV), enc["attention_mask"].to(DEV)


@torch.no_grad()
def predict(model, tok, rows, size=128):
    model.eval()
    probs = np.zeros((len(rows), N_ASPECTS, N_CLASSES), dtype=np.float32)
    for idx, ids, mask in batches(tok, rows, size, shuffle=False):
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=DEV.type == "cuda"):
            logits = model(ids, mask)
        probs[idx] = torch.softmax(logits.float(), -1).cpu().numpy()
    return probs


def macro_f1(pred: np.ndarray, gold: np.ndarray) -> float:
    """Средняя F1 по 32 вопросам «да/нет» «упомянут ли аспект a с тональностью c?»."""
    scores = []
    for a in range(N_ASPECTS):
        for c in (1, 2):
            p, g = pred[:, a] == c, gold[:, a] == c
            tp = (p & g).sum()
            if g.sum() == 0 and p.sum() == 0:
                continue
            scores.append(2 * tp / (p.sum() + g.sum()))
    return float(np.mean(scores))


def fit(a):
    torch.manual_seed(a.seed)
    out = Path("runs") / a.name
    out.mkdir(parents=True, exist_ok=True)
    train, dev, control = read("train.jsonl"), read("dev.jsonl"), read("control.jsonl")
    tok = AutoTokenizer.from_pretrained(a.base)
    model = Student(a.base).to(DEV)
    targets = torch.tensor(
        [r["soft"] if a.target == "soft" else np.eye(N_CLASSES)[r["hard"]].tolist() for r in train], dtype=torch.float32)
    steps = a.epochs * math.ceil(len(train) / a.batch)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, s / (0.06 * steps)) * max(0.0, (steps - s) / (steps * 0.94)))
    dev_gold = np.array([r["consensus"] for r in dev])
    best, history, step, started = -1.0, [], 0, time.time()
    for epoch in range(a.epochs):
        model.train()
        for idx, ids, mask in batches(tok, train, a.batch, shuffle=True, seed=a.seed + epoch):
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=DEV.type == "cuda"):
                logits = model(ids, mask)
            loss = -(targets[idx].to(DEV) * torch.log_softmax(logits.float(), -1)).sum(-1).mean()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(), sched.step(), opt.zero_grad()
            step += 1
            if step % 200 == 0:
                print(f"epoch {epoch} step {step}/{steps} loss {loss.item():.4f} {time.time() - started:.0f}s", flush=True)
        f1 = macro_f1(predict(model, tok, dev).argmax(-1), dev_gold)
        history.append({"epoch": epoch, "dev_macro_f1": round(f1, 4), "seconds": round(time.time() - started)})
        print(history[-1], flush=True)
        if f1 > best:
            best = f1
            torch.save(model.state_dict(), out / "model.pt")
    model.load_state_dict(torch.load(out / "model.pt", map_location=DEV))
    for name, rows in (("control", control), ("dev", dev)):
        probs = predict(model, tok, rows)
        with open(out / f"{name}.jsonl", "w") as f:
            for r, p in zip(rows, probs):
                f.write(json.dumps({"id": r["id"], "probs": np.round(p, 4).tolist()}) + "\n")
    t0, n = time.time(), min(2000, len(control) * 2)
    predict(model, tok, (control * 2)[:n], size=256)
    speed = n / (time.time() - t0)
    meta = {"name": a.name, "base": a.base, "target": a.target, "seed": a.seed, "epochs": a.epochs, "lr": a.lr, "batch": a.batch,
            "train_size": len(train), "best_dev_macro_f1": round(best, 4), "history": history,
            "gpu": torch.cuda.get_device_name(0) if DEV.type == "cuda" else "cpu",
            "reviews_per_second_gpu": round(speed, 1), "train_seconds": history[-1]["seconds"]}
    (out / "metrics.json").write_text(json.dumps(meta, indent=1))
    tok.save_pretrained(out / "tokenizer")
    print(json.dumps(meta), flush=True)


def infer(a):
    out = Path("runs") / a.name
    meta = json.loads((out / "metrics.json").read_text())
    tok = AutoTokenizer.from_pretrained(out / "tokenizer")
    model = Student(meta["base"]).to(DEV)
    model.load_state_dict(torch.load(out / "model.pt", map_location=DEV))
    table = pq.read_table(a.corpus)
    ids, texts = table.column("id").to_pylist(), table.column("text").to_pylist()
    writer, started = None, time.time()
    chunk = 200_000
    for start in range(0, len(ids), chunk):
        rows = [{"text": t} for t in texts[start:start + chunk]]
        probs = predict(model, tok, rows, size=256)
        batch = pa.table({
            "id": ids[start:start + chunk],
            "neg": pa.array(np.round(probs[:, :, 1], 4).tolist(), type=pa.list_(pa.float32())),
            "pos": pa.array(np.round(probs[:, :, 2], 4).tolist(), type=pa.list_(pa.float32())),
            "none": pa.array(np.round(probs[:, :, 0], 4).tolist(), type=pa.list_(pa.float32())),
        })
        writer = writer or pq.ParquetWriter(out / "predictions.parquet", batch.schema, compression="zstd")
        writer.write_table(batch)
        done = start + len(rows)
        print(f"{done}/{len(ids)} reviews, {done / (time.time() - started):.0f}/s", flush=True)
    writer.close()
    meta["corpus_reviews"] = len(ids)
    meta["corpus_seconds"] = round(time.time() - started)
    (out / "metrics.json").write_text(json.dumps(meta, indent=1))


@torch.no_grad()
def embed(a):
    """Усреднённые выходы кодировщика (768 чисел) для выборки отзывов: векторы для pgvector."""
    out = Path("runs") / a.name
    meta = json.loads((out / "metrics.json").read_text())
    tok = AutoTokenizer.from_pretrained(out / "tokenizer")
    model = Student(meta["base"]).to(DEV)
    model.load_state_dict(torch.load(out / "model.pt", map_location=DEV))
    model.eval()
    table = pq.read_table(a.corpus)
    ids, rows = table.column("id").to_pylist(), [{"text": t} for t in table.column("text").to_pylist()]
    vecs = np.zeros((len(rows), model.encoder.config.hidden_size), dtype=np.float16)
    for idx, input_ids, mask in batches(tok, rows, 256, shuffle=False):
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=DEV.type == "cuda"):
            hidden = model.encoder(input_ids=input_ids, attention_mask=mask).last_hidden_state
        m = mask.unsqueeze(-1).to(hidden.dtype)
        pooled = (hidden * m).sum(1) / m.sum(1).clamp(min=1)
        vecs[idx] = torch.nn.functional.normalize(pooled.float(), dim=-1).cpu().numpy().astype(np.float16)
    pq.write_table(pa.table({"id": ids, "embedding": pa.array(vecs.tolist(), type=pa.list_(pa.float16()))}),
                   out / "embeddings.parquet", compression="zstd")
    print(f"{len(ids)} embeddings written")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit", "infer", "embed"])
    ap.add_argument("--base", default="answerdotai/ModernBERT-base")
    ap.add_argument("--target", choices=["soft", "hard"], default="soft")
    ap.add_argument("--name", required=True)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--corpus", default="corpus.parquet")
    a = ap.parse_args()
    {"fit": fit, "infer": infer, "embed": embed}[a.cmd](a)
