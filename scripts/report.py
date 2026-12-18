"""Verify saved requests and regenerate the Markdown results without starting inference."""

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import statistics as st

from benchmark import POLICIES, summarize, trace


def report(folder, plot=False):
    meta = json.loads((folder / "environment.json").read_text())
    summary = json.loads((folder / "summary.json").read_text())
    groups = defaultdict(list)
    with gzip.open(folder / "requests.jsonl.gz", "rt") as raw:
        for line in raw:
            r = json.loads(line)
            groups[r["rep"], r["policy"], r["rate"], r["pattern"]].append(r)
    duration = meta["seconds"]
    deadline = meta["deadline_ms"]
    expected_runs = {
        (i, p, r, k)
        for i in range(meta["repeats"])
        for p in POLICIES
        for r in meta["rates"]
        for k in ("steady", "burst")
    }
    assert set(groups) == expected_runs and len(summary) == len(expected_runs)
    seen = set()
    by = defaultdict(list)
    for trial in summary:
        key = tuple(trial[k] for k in ("rep", "policy", "rate", "pattern"))
        assert key not in seen
        seen.add(key)
        rep, policy, rate, pattern = key
        rows = groups[key]
        design = trace(rate, duration, pattern, 1000 + rep)
        assert [(r["offset"], r["group"], r["text_index"]) for r in rows] == design
        assert [r["seq"] for r in rows] == list(range(len(design)))
        calc = summarize(rows, deadline, duration)
        for k, v in calc.items():
            saved = trial[k]
            if k == "codes":
                saved = {int(n): count for n, count in saved.items()}
            assert saved == v, (key, k)
        by[policy, rate, pattern].append(trial)
    runs = len(summary)
    n = sum(x["n"] for x in summary)
    codes = Counter()
    for rows in groups.values():
        codes.update(r["code"] for r in rows)
    lines = [
        "# CPU benchmark results",
        "",
        f"{n:,} scheduled requests across {runs} measured runs. Deadline {deadline} ms. "
        f"{meta['repeats']} repetitions of {duration} seconds per condition. "
        f"Host CPU {meta['cpu']}. Linux cgroup CPU quota {meta['cpu_quota']}. ONNX intra-op threads 1.",
        "",
        "On-time completions per second use the scheduled arrival and the time the client received the response body. "
        "Each cell shows the median and the observed range across repetitions.",
        "",
        "| Traffic | Offered req/s | Single | FIFO | Length-aware |",
        "|---|---:|---:|---:|---:|",
    ]
    for pattern in ("steady", "burst"):
        for rate in meta["rates"]:
            cells = []
            for p in POLICIES:
                vals = [r["goodput"] for r in by[p, rate, pattern]]
                cells.append(f"{st.median(vals):.1f} ({min(vals):.1f}–{max(vals):.1f})")
            lines.append(f"| {pattern} | {rate} | " + " | ".join(cells) + " |")
    lines.extend(
        [
            "",
            "## Per-class outcomes",
            "",
            "Success uses all offered requests in the class. "
            "The latency column is the median of run-level p99 values across all responses, including fast rejections. "
            "Read latency alongside success.",
            "",
            "| Traffic | Offered req/s | Policy | Short on time | Long on time | Short / long p99 ms | Padding |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for pattern in ("steady", "burst"):
        for rate in meta["rates"]:
            for p in POLICIES:
                trials = by[p, rate, pattern]
                success = [
                    100
                    * sum(r[g]["ontime"] for r in trials)
                    / sum(r[g]["n"] for r in trials)
                    for g in ("short", "long")
                ]
                tails = [
                    st.median(r[g]["p99_ms"] for r in trials) for g in ("short", "long")
                ]
                padding = 100 * st.median(r["padding_fraction"] for r in trials)
                lines.append(
                    f"| {pattern} | {rate} | {p} | {success[0]:.1f}% | {success[1]:.1f}% | "
                    f"{tails[0]:.1f} / {tails[1]:.1f} | {padding:.1f}% |"
                )
    lines += [
        "",
        "## Measurement details",
        "",
        f"HTTP outcomes across all runs: {dict(sorted(codes.items()))}. "
        f"Largest run-level p99 launch delay: {max(r['launch_p99_ms'] for r in summary):.2f} ms. "
        f"Selected collection windows in microseconds: {meta['selected_wait_us']}.",
        "",
        "Padding is the fraction of executed input slots occupied by pad tokens. "
        "Each batch contributes once. Calibration, tuning scores, raw request timings and aggregate counts are in this folder.",
    ]
    (folder / "RESULTS.md").write_text("\n".join(lines) + "\n")
    if plot:
        import matplotlib.pyplot as plt

        fig, axes = plt.subplots(
            1, 2, figsize=(9.5, 4), sharey=True, layout="constrained"
        )
        for ax, pattern in zip(axes, ("steady", "burst")):
            for policy in POLICIES:
                ranges = [
                    [t["goodput"] for t in by[policy, r, pattern]]
                    for r in meta["rates"]
                ]
                med = [st.median(v) for v in ranges]
                ax.errorbar(
                    meta["rates"],
                    med,
                    yerr=[
                        [m - min(v) for m, v in zip(med, ranges)],
                        [max(v) - m for m, v in zip(med, ranges)],
                    ],
                    marker="o",
                    capsize=3,
                    label=policy,
                )
            ax.set(
                title=pattern.capitalize() + " traffic",
                xlabel="Offered requests per second",
                ylim=(0, None),
            )
            ax.grid(alpha=0.2)
        axes[0].set_ylabel("On-time completions per second")
        axes[1].legend()
        fig.suptitle(f"MiniLM CPU inference · {deadline} ms client deadline")
        fig.savefig(folder / "goodput.png", dpi=180)
    print(f"Verified {n:,} requests and {runs} summaries.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    report(args.folder, args.plot)
