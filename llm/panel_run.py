"""Задания разметки трёх учителей в одном процессе: одно ограничение одновременных запросов на сервер, цепочки параллельно.

Брокер отвечает HTTP 429, если на ключ приходится больше примерно 6 одновременных запросов, поэтому предел для него — 6;
локальная модель принимает 5. Каждая цепочка выполняет свои задания по очереди, самые нужные — первыми. Каждое
задание продолжается с того места, где обрывается его выходной файл.
Запуск: python -m llm.panel_run
"""

import asyncio

from llm.client import OverBudget, broker_server, local_server
from llm.label import run

TRAIN_LIMIT = 20000  # первые отзывы train.jsonl в том порядке, в каком их читает каждый учитель
# Пакет, на который сервер так и не ответил, остаётся неразмеченным; задание запускается снова со своего файла, пока такие не кончатся.
PASSES = 5

# (модель, выборка, параллельных запросов, предел, отзывов в запросе)
# hy4flash долго рассуждает: при десяти отзывах в запросе ответ упирался в предел 16 тысяч токенов, при пяти — далеко от него.
# Сначала размечается dev, потому что веса учителей измеряются на dev.
BROKER_CHAINS = [
    [("hy4flash", "dev", 5, 0, 5), ("hy4flash", "control", 5, 0, 5), ("hy4flash", "train", 5, TRAIN_LIMIT, 5)],
    [("gpt-6-luna", "train", 2, TRAIN_LIMIT, 10)],
]
LOCAL_CHAINS = [
    [("qwen3.8-flash-next", "train", 5, TRAIN_LIMIT, 10)],
]


async def main():
    broker, local = broker_server(limit=6), local_server()

    async def chain(jobs, server):
        for model, s, workers, limit, batch in jobs:
            for _ in range(PASSES):
                try:
                    stats = await run(server.name, model, f"data/work/samples/{s}.jsonl", f"data/work/labels/{s}",
                                      f"label-{s}", limit, batch, workers, server=server)
                except OverBudget as e:
                    print(f"{model}: stopped, {e}", flush=True)
                    return
                if not stats["failed"]:
                    break
            else:
                print(f"{model} {s}: {stats['failed']} reviews still unlabelled after {PASSES} passes", flush=True)

    await asyncio.gather(*(chain(c, broker) for c in BROKER_CHAINS), *(chain(c, local) for c in LOCAL_CHAINS))
    print("all labelling chains finished", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
