"""Longer paired follow-up at the middle calibrated load, using fresh seeds."""

import argparse
import asyncio
import gzip
import json
from pathlib import Path
import random
import statistics as st
from benchmark import replay, summarize, trace, warm
from service import service


async def run(primary, out):
    meta = json.loads((primary / "environment.json").read_text())
    rate = meta["rates"][1]
    deadline = meta["deadline_ms"]
    seconds = 12
    variants = {
        "fifo": ("fifo", 20000),
        "length": ("length", 20000),
        "length_age_1s": ("length", 1000000),
    }
    out.mkdir(parents=True, exist_ok=False)
    summaries = []
    with gzip.open(out / "requests.jsonl.gz", "wt") as raw:
        for rep in range(3):
            order = list(variants)
            random.Random(401 + rep).shuffle(order)
            for label in order:
                policy, age = variants[label]
                async with service(
                    policy, wait_us=meta["selected_wait_us"][policy], age_us=age
                ) as (client, url):
                    await warm(client, url)
                    rows = await replay(
                        client, url, trace(rate, seconds, "burst", 2000 + rep), deadline
                    )
                for r in rows:
                    raw.write(json.dumps(dict(rep=rep, variant=label, **r)) + "\n")
                summaries.append(
                    dict(variant=label, rep=rep, **summarize(rows, deadline, seconds))
                )
            print("holdout repetition", rep + 1, flush=True)
    (out / "summary.json").write_text(json.dumps(summaries, indent=2))
    lines = [
        "# Longer burst and aging experiment",
        "",
        f"{rate} scheduled requests/s, {seconds} s per run, "
        f"{deadline} ms client deadline. Three new paired traces per variant. "
        "The last variant delays age-based promotion to one second. The deadline guard is active in all length-aware runs.",
        "",
        "| Policy | Goodput per repeat (req/s) | Short on time | Long on time | Median padding |",
        "|---|---|---:|---:|---:|",
    ]
    for label in variants:
        trials = sorted(
            (t for t in summaries if t["variant"] == label), key=lambda t: t["rep"]
        )
        good = ", ".join(f"{t['goodput']:.1f}" for t in trials)
        success = [
            100 * sum(t[k]["ontime"] for t in trials) / sum(t[k]["n"] for t in trials)
            for k in ("short", "long")
        ]
        pad = 100 * st.median(t["padding_fraction"] for t in trials)
        lines.append(
            f"| {label} | {good} | {success[0]:.1f}% | {success[1]:.1f}% | {pad:.1f}% |"
        )
    (out / "RESULTS.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("primary", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    asyncio.run(run(a.primary, a.out))
