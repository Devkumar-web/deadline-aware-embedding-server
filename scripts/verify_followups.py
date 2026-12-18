"""Check both follow-up experiments against regenerated schedules and saved request rows."""

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from benchmark import summarize, trace


def verify(root, name):
    path = root / name
    meta = json.loads((root / "run/environment.json").read_text())
    saved = json.loads((path / "summary.json").read_text())
    if name == "holdout":
        label, seconds, seed = "variant", 12, 2000
        variants = ("fifo", "length", "length_age_1s")
        trials = saved
    else:
        label, seconds, seed = "policy", 8, 3100
        variants = ("single", "fifo", "length")
        trials = saved["final"]
        for p in ("fifo", "length"):
            candidates = [t for t in saved["tuning"] if t["policy"] == p]
            assert [t["cap"] for t in candidates] == [1, 2, 4, 8]
            assert (
                saved["selected"][p]
                == max(candidates, key=lambda t: t["goodput"])["cap"]
            )
    expected = {(rep, p) for rep in range(3) for p in variants}
    groups = defaultdict(list)
    with gzip.open(path / "requests.jsonl.gz", "rt") as f:
        for line in f:
            r = json.loads(line)
            groups[r["rep"], r[label]].append(r)
    assert (
        set(groups) == expected
        and {(t["rep"], t[label]) for t in trials} == expected
        and len(trials) == 9
    )
    for t in trials:
        rows = groups[t["rep"], t[label]]
        assert [(r["offset"], r["group"], r["text_index"]) for r in rows] == trace(
            meta["rates"][1], seconds, "burst", seed + t["rep"]
        )
        assert [r["seq"] for r in rows] == list(range(len(rows)))
        stats = summarize(rows, meta["deadline_ms"], seconds)
        for k, v in stats.items():
            s = t[k]
            if k == "codes":
                s = {int(n): count for n, count in s.items()}
            assert s == v, (name, t[label], t["rep"], k)
    print(
        name,
        ":",
        sum(map(len, groups.values())),
        "request records verified across 9 runs",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    root = p.parse_args().root
    for name in ("holdout", "cap"):
        verify(root, name)
