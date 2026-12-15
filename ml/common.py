"""Общие части нейросетевой части: перечень аспектов, вход модели, кодирование меток."""

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "data" / "work" / "labels"
SAMPLES = ROOT / "data" / "work" / "samples"
SPEC = tomllib.loads((ROOT / "llm" / "aspects.toml").read_text())
ASPECTS = [a["key"] for a in SPEC["aspect"]]          # aspect_id = индекс + 1, порядок как в dim_aspect
CLASSES = ["none", "neg", "pos"]

QWEN = "qwen3.8-flash-next"
STRONG = ["claude-sonnet-5-5", "gemini-3.1-pro", "grok-4.7"]
# Три учителя от трёх разработчиков, ни один не входит в эталонную панель: при трёх у каждого учителя есть
# большинство остальных для сравнения, а разделившиеся голоса склоняются в одну сторону. См. docs/decisions/ADR-0004.
TEACHERS = [QWEN, "gpt-6-luna", "hy4flash"]
COMPARE = ["nemotron-3.5-super-vl", "deepseek-v4.1-flash-1017", "glm-5.3-flash"]


def model_input(product_type, product, title, text) -> str:
    """Что читает ученик: те же поля, что видели языковые модели, без оценки в звёздах."""
    return f"{product_type or 'unknown'} | {(product or '')[:100]} | {title or ''} | {(text or '').replace('<br />', ' ')}"


def read_jsonl(path):
    path = Path(path)
    return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []


def labels(sample_set: str, model: str) -> dict[str, dict]:
    """{id отзыва: {"neg": [...], "pos": [...]}} для одной модели, без пустых ответов."""
    files = list((LABELS / sample_set).glob(f"{model}__*.jsonl"))
    out = {}
    for f in files:
        for r in read_jsonl(f):
            if not r.get("void"):
                out[r["id"]] = r
    return out


def to_classes(label: dict) -> list[int]:
    """Метка в виде одного класса на аспект: 0 — нет, 1 — жалоба, 2 — похвала."""
    return [1 if a in label["neg"] else 2 if a in label["pos"] else 0 for a in ASPECTS]
