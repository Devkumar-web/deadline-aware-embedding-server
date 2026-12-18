import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import signal
import socket
import sys
import aiohttp

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def service(policy, **options):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    args = [
        sys.executable,
        str(ROOT / "server.py"),
        "--policy",
        policy,
        "--port",
        str(port),
    ]
    for key, value in options.items():
        args.extend(["--" + key.replace("_", "-"), str(value)])
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.DEVNULL
    )
    url = f"http://127.0.0.1:{port}"
    try:
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(limit=0),
            timeout=aiohttp.ClientTimeout(total=40),
        ) as client:
            for _ in range(300):
                if proc.returncode is not None:
                    raise RuntimeError("server exited during startup")
                try:
                    async with client.get(url + "/health") as response:
                        if (await response.json()).get("pid") == proc.pid:
                            break
                except aiohttp.ClientConnectionError:
                    pass
                await asyncio.sleep(0.05)
            else:
                raise RuntimeError("server startup timed out")
            yield client, url
    finally:
        if proc.returncode is None:
            proc.send_signal(signal.SIGTERM)
        try:
            await asyncio.wait_for(proc.wait(), 45)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise
