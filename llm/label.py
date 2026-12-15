"""Разметка отзывов одной моделью: какие аспекты в каждом отзыве хвалят или ругают.

Запуск: python -m llm.label <local|broker> <модель> <items.jsonl> <каталог> [--stage S] [--limit N] [--batch 10]

Строки items.jsonl: {"id", "title", "text"}. Оценка в звёздах модели не показывается, поэтому оценки остаются
независимой проверкой разметки. Результат: <каталог>/<модель>__<хеш описания>.jsonl, одна строка на отзыв;
записывается на диск (с fsync) сразу после ответа на пакет, поэтому прерванный запуск продолжается с места остановки.
"""

import argparse
import asyncio
import hashlib
import json
import os
import random
import re
import tomllib
from pathlib import Path

from llm.client import Client, OverBudget, Refused, Wait, broker_server, local_server, new_http

SPEC = Path(__file__).with_name("aspects.toml")
MAX_CHARS = 1500


def load_spec():
    spec = tomllib.loads(SPEC.read_text())
    return spec, [a["key"] for a in spec["aspect"]]


def system_prompt(spec) -> str:
    lines = "\n".join(f'- "{a["key"]}": {a["en"]}' for a in spec["aspect"])
    return f"""You annotate Amazon customer reviews of video games and gaming hardware.
For each review decide which of these aspects the reviewer explicitly talks about, and whether they praise it
("pos") or complain about it ("neg"):
{lines}

Rules:
- Only mark an aspect the review actually talks about. Do not guess from the product type.
- If the reviewer has any concrete complaint about an aspect, mark it "neg" even if they also like something about it.
- Generic praise like "great game!" with no detail counts as "gameplay": "pos". Generic "doesn't work" for a game
  counts as "launch": "neg"; for a device, "durability": "neg".
- A review may mention no aspect at all.

Answer with a JSON array only, one object per review, in the same order:
[{{"id": "<id>", "neg": ["<aspect>", ...], "pos": ["<aspect>", ...]}}, ...]"""


def spec_hash(spec) -> str:
    return hashlib.sha256(system_prompt(spec).encode()).hexdigest()[:8]


def user_prompt(batch) -> str:
    parts = []
    for it in batch:
        text = (it.get("text") or "").replace("<br />", " ").strip()[:MAX_CHARS]
        product = f'{(it.get("product") or "")[:150]} ({it.get("product_type") or "unknown"})'
        parts.append(f'[id: {it["id"]}]\nProduct: {product}\nTitle: {it.get("title") or ""}\nReview: {text}')
    return "\n\n".join(parts)


def parse(answer: str, batch, keys) -> dict[str, dict] | None:
    """Ответ в виде {id: {"neg": [...], "pos": [...]}} или None, если он не покрывает пакет полностью и без ошибок."""
    m = re.search(r"\[.*\]", answer, re.S)
    if not m:
        return None
    try:
        rows = json.loads(m.group(0))
    except ValueError:
        return None
    want, got = {it["id"] for it in batch}, {}
    for r in rows:
        if not isinstance(r, dict) or str(r.get("id")) not in want:
            continue
        neg = [k for k in (r.get("neg") or []) if k in keys]
        pos = [k for k in (r.get("pos") or []) if k in keys and k not in neg]
        got[str(r["id"])] = {"neg": sorted(set(neg)), "pos": sorted(set(pos))}
        if "other" in r:  # только при запуске с --discover
            got[str(r["id"])]["other"] = str(r.get("other") or "")[:200]
    return got if set(got) == want else None


def done_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    ids, good = set(), []
    for line in path.read_text().splitlines():
        try:
            ids.add(json.loads(line)["id"])
            good.append(line)
        except (ValueError, KeyError):
            break  # недописанная последняя строка после прерывания
    path.write_text("".join(l + "\n" for l in good))
    return ids


DISCOVER = """
Also add to each object a field "other": a short phrase naming any complaint the reviewer makes that fits none
of the aspects above, or "" if there is none."""


async def run(server_name, model, items_path, out_dir, stage, limit, batch_size, workers, discover=False, server=None):
    spec, keys = load_spec()
    server = server or (local_server() if server_name == "local" else broker_server())
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{model.replace('/', '_')}__{spec_hash(spec)}{'__discover' if discover else ''}.jsonl"
    items = [json.loads(l) for l in Path(items_path).read_text().splitlines()]
    if limit:
        items = items[:limit]
    done = done_ids(out)
    todo = [it for it in items if it["id"] not in done]
    # Все модели читают файл в одном порядке (он уже случайный), поэтому первые отзывы размечают все учителя.
    batches = [todo[i:i + batch_size] for i in range(0, len(todo), batch_size)]
    print(f"{model}: {len(done)} done, {len(todo)} to do in {len(batches)} batches -> {out}", flush=True)
    queue: asyncio.Queue = asyncio.Queue()
    for b in batches:
        queue.put_nowait(b)
    write = asyncio.Lock()
    stats = {"ok": 0, "void": 0, "failed": 0, "stopped": None}
    system = system_prompt(spec) + (DISCOVER if discover else "")

    async with new_http() as http:
        client = Client(server, http, stage)

        async def save(rows):
            async with write:
                with out.open("a") as f:
                    for r in rows:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                    f.flush()
                    os.fsync(f.fileno())

        async def label(batch):
            for attempt in range(2):
                answer = await client.ask(model, user_prompt(batch), system=system)
                got = parse(answer, batch, keys)
                if got is not None:
                    return got
            return None

        async def worker():
            while not queue.empty() and not stats["stopped"]:
                batch = queue.get_nowait()
                try:
                    got = await label(batch)
                    if got is None and len(batch) > 1:  # переспросить по одному отзыву
                        got = {}
                        for it in batch:
                            one = await label([it])
                            got.update(one or {it["id"]: None})
                except OverBudget as e:
                    stats["stopped"] = str(e)
                    return
                except (Refused, Wait) as e:
                    print(f"{model}: batch failed: {e}", flush=True)
                    stats["failed"] += len(batch)
                    continue
                rows = []
                for it in batch:
                    lab = (got or {}).get(it["id"])
                    rows.append({"id": it["id"], "model": model, "void": lab is None, **(lab or {"neg": [], "pos": []})})
                    stats["void" if lab is None else "ok"] += 1
                await save(rows)
                n = stats["ok"] + stats["void"]
                if n % 500 < batch_size:
                    print(f"{model}: {n}/{len(todo)} labelled, {stats['void']} void", flush=True)

        await asyncio.gather(*(worker() for _ in range(workers)))
    print(f"{model}: finished {stats}", flush=True)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("server", choices=["local", "broker"])
    ap.add_argument("model")
    ap.add_argument("items")
    ap.add_argument("out_dir")
    ap.add_argument("--stage", default="label")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--discover", action="store_true", help="дополнительно спрашивать о жалобах вне перечня аспектов")
    a = ap.parse_args()
    model = os.environ["LLM_MODEL"] if a.model == "qwen" else a.model
    asyncio.run(run(a.server, model, a.items, a.out_dir, a.stage, a.limit, a.batch, a.workers, a.discover))


if __name__ == "__main__":
    main()
