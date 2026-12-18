"""Sensitivity study: tune batch cap independently, including cap one, before final replay."""

import asyncio
import gzip
import json
import random
import statistics as st
from pathlib import Path
import argparse
from benchmark import replay, summarize, trace, warm
from service import service


async def main(primary, out):
    m = json.loads((primary / "environment.json").read_text())
    rate = m["rates"][1]
    deadline = m["deadline_ms"]
    out.mkdir(parents=True, exist_ok=False)
    tuning = []
    selected = {}
    for policy in ("fifo", "length"):
        for cap in (1, 2, 4, 8):
            async with service(
                policy, batch=cap, wait_us=m["selected_wait_us"][policy]
            ) as (client, url):
                await warm(client, url)
                rows = await replay(
                    client, url, trace(rate, 4, "burst", 3000), deadline
                )
                tuning.append(
                    dict(policy=policy, cap=cap, **summarize(rows, deadline, 4))
                )
        selected[policy] = max(
            (r for r in tuning if r["policy"] == policy), key=lambda r: r["goodput"]
        )["cap"]
    final = []
    with gzip.open(out / "requests.jsonl.gz", "wt") as raw:
        for rep in range(3):
            order = ["single", "fifo", "length"]
            random.Random(991 + rep).shuffle(order)
            for p in order:
                cap = selected.get(p, 1)
                async with service(p, batch=cap, wait_us=m["selected_wait_us"][p]) as (
                    client,
                    url,
                ):
                    await warm(client, url)
                    rows = await replay(
                        client, url, trace(rate, 8, "burst", 3100 + rep), deadline
                    )
                for r in rows:
                    raw.write(json.dumps(dict(rep=rep, policy=p, **r)) + "\n")
                final.append(
                    dict(policy=p, cap=cap, rep=rep, **summarize(rows, deadline, 8))
                )
            print("batch-cap repetition", rep + 1, flush=True)
    (out / "summary.json").write_text(
        json.dumps(dict(tuning=tuning, selected=selected, final=final), indent=2)
    )
    lines = [
        "# Batch-cap sensitivity",
        "",
        f"Burst traffic at {rate} req/s and a {deadline} ms deadline. "
        "Tune caps on one four-second trace. Break ties in favor of the smaller cap. "
        "Hold the selected cap and wait fixed for three new paired eight-second traces.",
        "",
        "| Policy | Cap | Tuning goodput (req/s) |",
        "|---|---:|---:|",
    ]
    for r in tuning:
        lines.append(f"| {r['policy']} | {r['cap']} | {r['goodput']:.2f} |")
    lines += [
        "",
        "| Test policy | Selected cap | Goodput per repeat (req/s) | Median |",
        "|---|---:|---|---:|",
    ]
    for p in ("single", "fifo", "length"):
        vals = [r["goodput"] for r in final if r["policy"] == p]
        lines.append(
            f"| {p} | {selected.get(p, 1)} | "
            + ", ".join(f"{v:.2f}" for v in vals)
            + f" | {st.median(vals):.2f} |"
        )
    (out / "RESULTS.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("primary", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    asyncio.run(main(a.primary, a.out))
