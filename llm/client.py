"""Языковые модели за API в стиле OpenAI: локальный сервер vLLM (qwen) и API-брокер.

Потоковые ответы, повторы до получения ответа, ограничение числа одновременных запросов к каждому серверу и журнал
взвешенных токенов, чтобы не превысить бюджет брокера.
"""

import asyncio
import json
import os
import random
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "llm" / "ledger.jsonl"
BUDGET = 20_000_000  # всего взвешенных токенов брокера: 10 млн и ещё 10 млн с 2026-11-28
BUDGET_STOP = BUDGET - 500_000  # остановка с запасом, чтобы запросы в работе не превысили бюджет
CONNECT, READ, TOTAL = 8.0, 240.0, 1200.0


class Wait(Exception):
    """Сбой, после которого стоит повторить запрос."""


class Refused(Exception):
    """Ошибка, которую повтор не исправит (неверный запрос, неизвестная модель)."""


class OverBudget(Exception):
    pass


@dataclass
class Server:
    name: str
    base: str
    key: str
    limit: int
    extra: dict = field(default_factory=dict)
    shared_metrics: bool = False  # vLLM: запросы всех клиентов считаются по /metrics
    multipliers: dict = field(default_factory=dict)

    def __post_init__(self):
        self.inflight = 0
        self.lock = asyncio.Lock()
        self.top, self.clean, self.last_cut = self.limit, 0, 0.0

    def refused(self):
        """Ответ 429: одно снижение на серию отказов, но не ниже 2."""
        if time.time() - self.last_cut > 20:
            self.limit, self.clean, self.last_cut = max(2, self.limit - 1), 0, time.time()
            print(f"gate {self.name}: limit {self.limit}", flush=True)

    def answered(self):
        self.clean += 1
        if self.clean >= 30 and self.limit < self.top:
            self.limit, self.clean = self.limit + 1, 0
            print(f"gate {self.name}: limit {self.limit}", flush=True)


def local_server() -> Server:
    return Server("local", os.environ["LLM_URL"], os.environ["LLM_KEY"], limit=5,
                  extra={"chat_template_kwargs": {"enable_thinking": False}, "temperature": 0},
                  shared_metrics=True)


def broker_server(limit: int = 6) -> Server:
    s = Server("broker", os.environ["PANEL_URL"], os.environ["PANEL_KEY"], limit=limit)
    for attempt in range(10):  # брокер иногда обрывает соединение до его установки
        try:
            r = httpx.get(f"{s.base}/models", headers={"Authorization": f"Bearer {s.key}"}, timeout=30)
            s.multipliers = {m["id"]: float(m.get("multiplier") or 1) for m in r.json()["data"]}
            return s
        except (httpx.HTTPError, ValueError, KeyError):
            time.sleep(2 + 3 * attempt)
    raise Wait("the broker's model list can't be read")


def spent() -> float:
    """Сколько взвешенных токенов брокера уже потрачено, по журналу."""
    if not LEDGER.exists():
        return 0.0
    total = 0.0
    for line in LEDGER.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("server") == "broker":
            total += row["weighted"]
    return total


class Client:
    def __init__(self, server: Server, http: httpx.AsyncClient, stage: str):
        self.s, self.http, self.stage = server, http, stage

    async def _busy_elsewhere(self) -> int:
        r = await self.http.get(f"{self.s.base}/metrics", headers={"Authorization": f"Bearer {self.s.key}"}, timeout=10)
        lines = [l for l in r.text.splitlines() if l.startswith(("vllm:num_requests_running{", "vllm:num_requests_waiting{"))]
        return int(sum(float(l.rsplit(" ", 1)[1]) for l in lines))

    async def _acquire(self):
        while True:
            async with self.s.lock:
                room = self.s.inflight < self.s.limit
                if room and self.s.shared_metrics:
                    try:
                        others = max(0, await self._busy_elsewhere() - self.s.inflight)
                    except (httpx.HTTPError, ValueError):
                        others = 0
                    room = self.s.inflight + others < self.s.limit
                if room:
                    self.s.inflight += 1
                    return
            await asyncio.sleep(1.0)

    async def _release(self):
        async with self.s.lock:
            self.s.inflight -= 1

    async def ask(self, model: str, prompt: str, system: str | None = None, tries: int = 40) -> str:
        """Текст ответа. Повторяет запрос при сетевых ошибках, 429 и 5xx; записывает расход в журнал."""
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        last = ""
        for attempt in range(tries):
            if self.s.name == "broker" and spent() >= BUDGET_STOP:
                raise OverBudget(f"ledger at {spent():,.0f} weighted tokens")
            await self._acquire()
            try:
                text, usage, secs = await asyncio.wait_for(self._once(model, messages), TOTAL)
                self._log(model, usage, secs)
                self.s.answered()
                if int(usage.get("prompt_tokens") or 0) > 50_000:  # наши запросы — около 2 тысяч токенов
                    raise OverBudget(f"{model}: the server billed {usage.get('prompt_tokens')} prompt tokens for one call")
                return text
            except (Wait, httpx.HTTPError, asyncio.TimeoutError) as e:
                last = f"{type(e).__name__}: {e}"[:300]
                print(f"retry {model} #{attempt + 1}: {last[:160]}", flush=True)
                if "http 429" in last:
                    self.s.refused()
            finally:
                await self._release()
            await asyncio.sleep(random.uniform(1, min(60, 2 ** (attempt + 1))))
        raise Wait(f"{model} unanswered: {last}")

    async def _once(self, model, messages):
        body = {"model": model, "messages": messages, "stream": True,
                "stream_options": {"include_usage": True}, "max_tokens": 16000, **self.s.extra}
        started = time.monotonic()
        async with self.http.stream("POST", f"{self.s.base}/chat/completions", json=body,
                                    headers={"Authorization": f"Bearer {self.s.key}"}) as r:
            if r.status_code != 200:
                detail = (await r.aread())[:300].decode(errors="replace").replace(self.s.key, "***")
                if r.status_code == 429 or r.status_code >= 500:
                    raise Wait(f"http {r.status_code}: {detail}")
                raise Refused(f"http {r.status_code}: {detail}")
            text, finish, usage = "", "", {}
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except ValueError:
                    raise Wait("bad stream") from None
                if chunk.get("error"):
                    raise Wait(f"stream error {str(chunk['error'])[:200]}")
                for ch in chunk.get("choices") or []:
                    text += (ch.get("delta") or {}).get("content") or ""
                    finish = ch.get("finish_reason") or finish
                usage = chunk.get("usage") or usage
            if not finish:
                raise Wait("stream ended early")
            return text, usage, time.monotonic() - started

    def _log(self, model, usage, secs):
        p, c = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        mult = self.s.multipliers.get(model, 0.0) if self.s.name == "broker" else 0.0
        row = {"t": time.time(), "server": self.s.name, "stage": self.stage, "model": model,
               "prompt": p, "completion": c, "mult": mult, "weighted": (p + c) * mult, "secs": round(secs, 2)}
        with LEDGER.open("a") as f:
            f.write(json.dumps(row) + "\n")


def new_http() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(READ, connect=CONNECT), limits=httpx.Limits(max_connections=50))
