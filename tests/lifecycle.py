"""Exercise EOF drain and graceful degradation after a worker exits."""

import asyncio
import json
from pathlib import Path
import sys
import time
from argparse import Namespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Gateway, ROOT


async def main():
    worker = await asyncio.create_subprocess_exec(
        ROOT / "build/worker",
        ROOT / "assets/model.onnx",
        "fifo",
        "8",
        "512",
        "8",
        "1000",
        "20000",
        "5000",
        "1",
        "1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    assert json.loads(await worker.stdout.readline()) == {"ready": True}
    limit = time.monotonic_ns() // 1000 + 5000000
    frames = [
        f"1 {limit} 3 101 2023 102",
        "2 1 2 101 102",
        f"3 {limit} 3 101 99999 102",
        f"4 {limit} 2 101 102",
    ]
    data, _ = await asyncio.wait_for(
        worker.communicate(("\n".join(frames) + "\n").encode()), 10
    )
    replies = [json.loads(line) for line in data.splitlines()]
    assert worker.returncode == 0 and len(replies) == 4
    assert {r["id"]: r["status"] for r in replies} == {
        1: "ok",
        2: "expired",
        3: "invalid",
        4: "ok",
    }
    args = Namespace(
        policy="fifo",
        batch=8,
        budget=512,
        capacity=64,
        wait_us=300000,
        age_us=20000,
        guard_us=5000,
        threads=1,
    )
    gateway = Gateway(args)
    app = web.Application()
    app.cleanup_ctx.append(gateway.lifecycle)
    app.add_routes(
        [web.post("/embed", gateway.embed), web.get("/health", gateway.health)]
    )
    async with TestClient(TestServer(app)) as client:
        task = asyncio.create_task(
            client.post("/embed", json={"text": "hello", "deadline_ms": 2000})
        )
        async with asyncio.timeout(2):
            while not gateway.pending:
                await asyncio.sleep(0.001)
        gateway.proc.kill()
        async with await task as reply:
            assert reply.status == 503
        async with await client.get("/health") as reply:
            assert reply.status == 503
        async with await client.post("/embed", json={"text": "after exit"}) as reply:
            assert reply.status == 503
        assert not gateway.pending
    print(
        "EOF drain, invalid token ID, queued expiry, worker loss and readiness tests passed"
    )


if __name__ == "__main__":
    asyncio.run(main())
