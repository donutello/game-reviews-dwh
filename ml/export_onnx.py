"""Экспорт обученного ученика в ONNX, квантование до int8 и проверка, что результат совпадает с исходной моделью.

Запуск: python -m ml.export_onnx <имя запуска>
Читает data/work/runs/<имя>/{model.pt, metrics.json, tokenizer}; пишет ml/onnx/{model.int8.onnx, tokenizer.json,
meta.json} для потребителя Kafka. Совпадение — средняя абсолютная разница вероятностей на контрольной выборке.
"""

import json
import shutil
import sys
import time

import numpy as np
import onnxruntime as ort
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoTokenizer

from ml.common import ROOT, read_jsonl

sys.path.insert(0, str(ROOT / "ml" / "gpu"))
from train import MAX_LEN, Student  # noqa: E402

OUT = ROOT / "ml" / "onnx"
THREADS = 4


def parity(model, tok, path, n=200):
    """Средняя абсолютная разница вероятностей между PyTorch и файлом ONNX на n отзывах контрольной выборки."""
    rows = read_jsonl(ROOT / "data" / "work" / "gpu" / "control.jsonl")[:n]
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    diffs = []
    for i in range(0, len(rows), 32):
        enc = tok([r["text"] for r in rows[i:i + 32]], truncation=True, max_length=MAX_LEN, padding=True, return_tensors="pt")
        with torch.no_grad():
            ref = torch.softmax(model(enc["input_ids"], enc["attention_mask"]), -1).numpy()
        out = session.run(None, {"input_ids": enc["input_ids"].numpy(), "attention_mask": enc["attention_mask"].numpy()})[0]
        e = np.exp(out - out.max(-1, keepdims=True))
        diffs.append(np.abs(e / e.sum(-1, keepdims=True) - ref).mean())
    return round(float(np.mean(diffs)), 5)


def main(name):
    run = ROOT / "data" / "work" / "runs" / name
    meta = json.loads((run / "metrics.json").read_text())
    tok = AutoTokenizer.from_pretrained(run / "tokenizer")
    model = Student(meta["base"], attn_implementation="eager")  # обычная реализация внимания без ошибок экспортируется в ONNX
    model.load_state_dict(torch.load(run / "model.pt", map_location="cpu"))
    model.eval()
    OUT.mkdir(parents=True, exist_ok=True)
    sample = tok(["game | x | y | z"] * 2, return_tensors="pt", padding="max_length", max_length=32)
    fp32 = OUT / "model.fp32.onnx"
    torch.onnx.export(model, (sample["input_ids"], sample["attention_mask"]), fp32, dynamo=False,
                      input_names=["input_ids", "attention_mask"], output_names=["logits"], opset_version=17,
                      dynamic_axes={"input_ids": {0: "batch", 1: "seq"}, "attention_mask": {0: "batch", 1: "seq"},
                                    "logits": {0: "batch"}})
    import onnx
    graph = onnx.load(str(fp32)).graph
    head = [n.name for n in graph.node if n.op_type in ("MatMul", "Gemm")][-1:]  # выходной слой остаётся в fp32
    quantize_dynamic(fp32, OUT / "model.int8.onnx", weight_type=QuantType.QInt8, per_channel=True, reduce_range=True,
                     op_types_to_quantize=["MatMul"], nodes_to_exclude=head)
    fp32_parity = parity(model, tok, fp32)
    fp32.unlink()
    shutil.copy(run / "tokenizer" / "tokenizer.json", OUT / "tokenizer.json")

    rows = read_jsonl(ROOT / "data" / "work" / "gpu" / "control.jsonl")
    texts = [r["text"] for r in rows]
    # Скорость измеряется с тем же числом потоков, что у потребителя потока (stream/model.py читает "threads").
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = THREADS
    session = ort.InferenceSession(str(OUT / "model.int8.onnx"), opts, providers=["CPUExecutionProvider"])
    diffs, agree, started = [], [], time.time()
    for i in range(0, len(texts), 32):
        enc = tok(texts[i:i + 32], truncation=True, max_length=MAX_LEN, padding=True, return_tensors="pt")
        with torch.no_grad():
            ref = torch.softmax(model(enc["input_ids"], enc["attention_mask"]), -1).numpy()
        onnx_logits = session.run(None, {"input_ids": enc["input_ids"].numpy(), "attention_mask": enc["attention_mask"].numpy()})[0]
        e = np.exp(onnx_logits - onnx_logits.max(-1, keepdims=True))
        got = e / e.sum(-1, keepdims=True)
        diffs.append(np.abs(got - ref).mean())
        agree.append((got.argmax(-1) == ref.argmax(-1)).mean())
    seconds = time.time() - started
    t0 = time.time()
    for i in range(0, len(texts), 32):
        enc = tok(texts[i:i + 32], truncation=True, max_length=MAX_LEN, padding=True, return_tensors="np")
        session.run(None, {"input_ids": enc["input_ids"].astype(np.int64), "attention_mask": enc["attention_mask"].astype(np.int64)})
    cpu_speed = len(texts) / (time.time() - t0)
    info = {"fp32_parity": fp32_parity, "run": name, "base": meta["base"], "max_len": MAX_LEN, "pad_id": tok.pad_token_id, "threads": THREADS,
            "parity_mean_abs_diff": round(float(np.mean(diffs)), 5), "label_agreement": round(float(np.mean(agree)), 4),
            "cpu_reviews_per_second": round(cpu_speed, 1),
            "onnx_mb": round((OUT / "model.int8.onnx").stat().st_size / 2**20, 1)}
    (OUT / "meta.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


if __name__ == "__main__":
    main(sys.argv[1])
