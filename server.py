"""Loopback HTTP ingress for the native MiniLM inference worker."""

import argparse
import asyncio
from collections import Counter
import itertools
import os
import json
from pathlib import Path
import time

from aiohttp import web
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent


def now_us():
    return time.monotonic_ns() // 1000


class Gateway:
    def __init__(self, args):
        self.args = args
        self.pending = {}
        self.ids = itertools.count(1)
        self.stats = Counter()
        self.tokenizer = Tokenizer.from_file(str(ROOT / "assets/tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        self.ready = False

    async def lifecycle(self, app):
        a = self.args
        self.proc = await asyncio.create_subprocess_exec(
            ROOT / "build/worker",
            ROOT / "assets/model.onnx",
            a.policy,
            *map(
                str,
                (
                    a.batch,
                    a.budget,
                    a.capacity,
                    a.wait_us,
                    a.age_us,
                    a.guard_us,
                    a.threads,
                    1,
                ),
            ),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        try:
            if json.loads(await asyncio.wait_for(self.proc.stdout.readline(), 30)) != {
                "ready": True
            }:
                raise RuntimeError("worker failed startup check")
            self.ready = True
            reader = asyncio.create_task(self.read_results())
            try:
                yield
            finally:
                self.proc.stdin.close()
                await reader
        finally:
            if self.proc.returncode is None and self.ready:
                self.proc.stdin.close()
            if self.proc.returncode is None and not self.proc.stdin.is_closing():
                self.proc.kill()
            await self.proc.wait()

    async def read_results(self):
        try:
            async for line in self.proc.stdout:
                result = json.loads(line)
                future = self.pending.pop(result["id"])
                if not future.done():
                    future.set_result(result)
        finally:
            self.ready = False
            for future in self.pending.values():
                if not future.done():
                    future.set_result({"status": "unavailable"})
            self.pending.clear()

    def reply(self, body, code):
        self.stats[str(code)] += 1
        return web.json_response(body, status=code)

    async def embed(self, request):
        start = now_us()
        if not self.ready:
            return self.reply({"status": "unavailable"}, 503)
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError()
            text = body.get("text")
            deadline = body.get("deadline_ms", 200)
            if (
                not isinstance(text, str)
                or not text.strip()
                or type(deadline) is not int
                or not 1 <= deadline <= 30000
            ):
                raise ValueError()
            if len(text.encode("utf8")) > 8192:
                return self.reply({"status": "text_too_large"}, 413)
            ids = self.tokenizer.encode(text).ids
            if len(ids) > 256:
                return self.reply({"status": "too_many_tokens"}, 422)
        except (ValueError, UnicodeError):
            return self.reply({"status": "invalid_input"}, 400)
        if len(self.pending) >= self.args.capacity + self.args.batch:
            return self.reply({"status": "full"}, 429)
        rid = next(self.ids)
        limit = start + deadline * 1000
        future = asyncio.get_running_loop().create_future()
        self.pending[rid] = future
        try:
            self.proc.stdin.write(
                (f"{rid} {limit} {len(ids)} " + " ".join(map(str, ids)) + "\n").encode()
            )
            await self.proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            self.pending.pop(rid, None)
            return self.reply({"status": "unavailable"}, 503)
        result = await future
        status = result["status"]
        if status == "ok" and now_us() > limit:
            result["status"] = status = "late"
        if status != "ok":
            result.pop("embedding", None)
        code = {
            "ok": 200,
            "late": 504,
            "expired": 504,
            "full": 429,
            "unavailable": 503,
        }.get(status, 500)
        return self.reply(result, code)

    async def health(self, request):
        return web.json_response(
            {"ready": self.ready, "pid": os.getpid(), "policy": self.args.policy},
            status=200 if self.ready else 503,
        )

    async def metrics(self, request):
        return web.json_response(
            {"pending": len(self.pending), "responses": dict(self.stats)}
        )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--policy", choices=["single", "fifo", "length"], default="length")
    for key, default in dict(
        port=8080,
        batch=8,
        budget=512,
        capacity=64,
        wait_us=1500,
        age_us=20000,
        guard_us=5000,
        threads=1,
    ).items():
        p.add_argument("--" + key.replace("_", "-"), type=int, default=default)
    args = p.parse_args()
    g = Gateway(args)
    app = web.Application(client_max_size=16384)
    app.cleanup_ctx.append(g.lifecycle)
    app.add_routes(
        [
            web.post("/embed", g.embed),
            web.get("/health", g.health),
            web.get("/metrics", g.metrics),
        ]
    )
    web.run_app(app, host="127.0.0.1", port=args.port, access_log=None)


if __name__ == "__main__":
    main()
