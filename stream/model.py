"""Модель-ученик, экспортированная в ONNX (int8) и запускаемая на CPU через onnxruntime; её использует потребитель потока."""

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


def model_input(r) -> str:
    """Тот же текст, что в ml/common.model_input."""
    return (f"{r.get('product_type') or 'unknown'} | {(r.get('product') or '')[:100]} | {r.get('title') or ''} | "
            f"{(r.get('text') or '').replace('<br />', ' ')}")


class OnnxStudent:
    def __init__(self, folder):
        folder = Path(folder)
        meta = json.loads((folder / "meta.json").read_text())
        self.max_len = meta["max_len"]
        self.tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tok.enable_truncation(self.max_len)
        self.tok.enable_padding(pad_id=meta["pad_id"])
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = meta.get("threads", 4)
        self.session = ort.InferenceSession(str(folder / "model.int8.onnx"), opts, providers=["CPUExecutionProvider"])

    def predict(self, reviews) -> np.ndarray:
        """Вероятности: отзыв x аспект x (нет, жалоба, похвала)."""
        enc = self.tok.encode_batch([model_input(r) for r in reviews])
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        logits = self.session.run(None, {"input_ids": ids, "attention_mask": mask})[0]
        e = np.exp(logits - logits.max(-1, keepdims=True))
        return e / e.sum(-1, keepdims=True)
