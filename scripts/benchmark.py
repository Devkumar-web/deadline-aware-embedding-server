"""Calibrate, tune on separate traces, then evaluate with matched open-loop arrivals."""

import argparse
import asyncio
from collections import Counter
import gzip
import json
import math
import platform
import random
import statistics as st
import subprocess
import time
from pathlib import Path

import aiohttp
from service import ROOT, service

SHORT = [
    "Where did Alice go?",
    "Find the white rabbit.",
    "Who owns the watch?",
    "Where is the key?",
    "What did Alice drink?",
    "Who is at the tea party?",
    "What does the sign say?",
    "How big is the door?",
]
LONG = (ROOT / "scripts/passages.txt").read_text().splitlines()
POLICIES = ("single", "fifo", "length")


def percentile(values, p):
    if not values:
        return None
    return sorted(values)[math.ceil(p * len(values)) - 1]


def trace(rate, seconds, pattern, seed):
    rng = random.Random(seed)
    rows = []
    for i in range(round(rate * seconds)):
        section = "long" if rng.random() < 0.25 else "short"
        pool = LONG if section == "long" else SHORT
        at = i / rate
        if pattern == "burst":
            # Same count per second. Compress each half-second into its first 100 ms.
            at = math.floor(at * 2) / 2 + (at % 0.5) * 0.2
        rows.append((at, section, rng.randrange(len(pool))))
    return rows


async def warm(client, url):
    for text in [SHORT[0], LONG[0]] * 2:
        async with client.post(
            url + "/embed", json={"text": text, "deadline_ms": 5000}
        ) as r:
            r.raise_for_status()
            await r.read()


async def replay(client, url, plan, deadline):
    clock = asyncio.get_running_loop().time
    start = clock() + 0.05

    async def one(i, at, section, index):
        target = start + at
        sent = clock()
        text = (LONG if section == "long" else SHORT)[index]
        try:
            async with client.post(
                url + "/embed", json={"text": text, "deadline_ms": deadline}
            ) as r:
                payload = await r.read()
                end = clock()
                data = json.loads(payload)
                code = r.status
        except (aiohttp.ClientError, TimeoutError):
            end = clock()
            data = {}
            code = 0
        data.pop("embedding", None)
        return dict(
            seq=i,
            offset=at,
            group=section,
            text_index=index,
            code=code,
            elapsed_ms=(end - target) * 1000,
            launch_lag_ms=(sent - target) * 1000,
            **data,
        )

    tasks = []
    for i, (at, section, index) in enumerate(plan):
        await asyncio.sleep(max(0, start + at - clock()))
        tasks.append(asyncio.create_task(one(i, at, section, index)))
    return await asyncio.gather(*tasks)


def summarize(rows, deadline, seconds):
    def ok(r):
        return r["code"] == 200 and r["elapsed_ms"] <= deadline

    result = {
        "n": len(rows),
        "ontime": sum(map(ok, rows)),
        "codes": dict(Counter(r["code"] for r in rows)),
        "launch_p99_ms": percentile([r["launch_lag_ms"] for r in rows], 0.99),
    }
    result["goodput"] = result["ontime"] / seconds
    batches = {}
    for r in rows:
        if "batch" in r:
            batches.setdefault(r["batch"], []).append(r)
    tokens = sum(r["tokens"] for group in batches.values() for r in group)
    padded = sum(
        group[0]["batch_size"] * group[0]["width"] for group in batches.values()
    )
    result["padding_fraction"] = 1 - tokens / padded if padded else None
    for group in ("short", "long"):
        part = [r for r in rows if r["group"] == group]
        result[group] = {
            "n": len(part),
            "ontime": sum(map(ok, part)),
            "p99_ms": percentile([r["elapsed_ms"] for r in part], 0.99),
        }
    return result


async def calibrate():
    timings = {"short": [], "long": []}
    async with service("single") as (client, url):
        await warm(client, url)
        for i in range(16):
            for key, pool in [("short", SHORT), ("long", LONG)]:
                start = time.perf_counter()
                async with client.post(
                    url + "/embed",
                    json={"text": pool[i % len(pool)], "deadline_ms": 5000},
                ) as r:
                    r.raise_for_status()
                    await r.read()
                timings[key].append((time.perf_counter() - start) * 1000)
    return timings


async def main(out, seconds, repeats):
    out.mkdir(parents=True, exist_ok=False)
    cal = await calibrate()
    deadline = max(30, math.ceil(3 * percentile(cal["long"], 0.95) / 10) * 10)
    base = 1000 / (0.75 * st.median(cal["short"]) + 0.25 * st.median(cal["long"]))
    rates = [max(1, round(base * x)) for x in (0.55, 1.05, 1.6)]
    meta = {
        "cpu": next(
            line.split(":")[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "cpu_quota": Path("/sys/fs/cgroup/cpu.max").read_text().strip()
        if Path("/sys/fs/cgroup/cpu.max").exists()
        else "unknown",
        "platform": platform.platform(),
        "compiler": subprocess.check_output(
            ["g++", "-dumpfullversion"], text=True
        ).strip(),
        "threads": 1,
        "calibration_ms": cal,
        "deadline_ms": deadline,
        "rates": rates,
        "seconds": seconds,
        "repeats": repeats,
        "batch": 8,
        "budget": 512,
        "capacity": 64,
        "age_us": 20000,
        "guard_us": 5000,
    }
    best = {"single": 0}
    tuning = []
    for p in POLICIES[1:]:
        for wait in (0, 1500, 5000):
            async with service(p, wait_us=wait) as (client, url):
                await warm(client, url)
                scores = []
                for pattern in ("steady", "burst"):
                    rows = await replay(
                        client, url, trace(rates[1], seconds, pattern, 71), deadline
                    )
                    scores.append(summarize(rows, deadline, seconds)["goodput"])
                tuning.append(
                    dict(policy=p, wait_us=wait, mean_goodput=st.mean(scores))
                )
        best[p] = max(
            (r for r in tuning if r["policy"] == p), key=lambda r: r["mean_goodput"]
        )["wait_us"]
    meta.update(tuning=tuning, selected_wait_us=best)
    (out / "environment.json").write_text(json.dumps(meta, indent=2))
    print("deadline, rates, waits:", deadline, rates, best, flush=True)
    summary = []
    with gzip.open(out / "requests.jsonl.gz", "wt") as raw:
        for rep in range(repeats):
            order = list(POLICIES)
            random.Random(rep + 900).shuffle(order)
            for p in order:
                async with service(p, wait_us=best[p]) as (client, url):
                    await warm(client, url)
                    conditions = [(r, k) for r in rates for k in ("steady", "burst")]
                    random.Random(rep + 121).shuffle(conditions)
                    for rate, pattern in conditions:
                        key = dict(rep=rep, policy=p, rate=rate, pattern=pattern)
                        rows = await replay(
                            client,
                            url,
                            trace(rate, seconds, pattern, 1000 + rep),
                            deadline,
                        )
                        for row in rows:
                            raw.write(json.dumps({**key, **row}) + "\n")
                        summary.append({**key, **summarize(rows, deadline, seconds)})
            print("completed repetition", rep + 1, flush=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--seconds", type=int, default=3)
    p.add_argument("--repeats", type=int, default=3)
    a = p.parse_args()
    if min(a.seconds, a.repeats) < 1:
        p.error("seconds and repeats must be positive")
    asyncio.run(main(a.out, a.seconds, a.repeats))
