# Findings and résumé wording

**The fixed-cap experiment shows a clear padding reduction. The deployment comparison gives single-request inference the highest observed median.** These are compatible findings on a single-threaded CPU inference workload.

At 49 scheduled burst requests/s and a 330 ms client deadline, the longer fixed-cap experiment compared FIFO and length-aware policies with the same cap of eight and the same selected collection window of zero. Median padding fell from **54.1% to 6.4%**. Across three fresh 12-second traces, short-request success increased from **51.7% to 93.4%**, and long-request success increased from **45.1% to 80.5%**. The lengths in the primary run were 7–9 tokens for questions and 87–154 for passages.

When each policy could tune its batch cap, both chose **one**. Across three new eight-second traces, single inference reached **38.00** median on-time completions/s, length-aware **37.00**, and FIFO **32.62**. At cap one and zero wait, single and FIFO dispatch the oldest live request immediately. Their different observed throughput is a useful negative control for host and run-to-run variation. The evidence does not establish a robust throughput advantage over the strongest simple baseline.

## Two résumé bullets supported by the evidence

- Built a C++17 deadline-aware embedding inference worker with ONNX Runtime, bounded admission and length-aware batching; verified 384-dimensional outputs against independent single-input inference and evaluated **14,220 scheduled requests across 72 measured runs**.
- Reduced median padding from **54.1% to 6.4%** versus FIFO at batch cap 8 on mixed-length CPU burst traffic; increased long-request deadline success from **45.1% to 80.5%** at **49 offered requests/s** and a **330 ms deadline**.

The totals cover scored evaluation runs only. Calibration, tuning, warm-up and correctness traffic are excluded. Use these bullets once you can rebuild the service, reproduce a run on your machine, and explain why single inference stayed competitive. If your run differs, keep its hardware and numbers together.

## Where to find the evidence

| Claim | Evidence |
|---|---|
| 5,400 requests, three policies, three loads, two patterns, three repeats | `evidence/run/summary.json`, `evidence/run/requests.jsonl.gz` |
| 5,292 longer burst requests across three variants and three repeats | `evidence/holdout/summary.json`, `evidence/holdout/requests.jsonl.gz` |
| 3,528 requests across three cap-selected or single configurations and three repeats | `evidence/cap/summary.json`, `evidence/cap/requests.jsonl.gz` |
| 12 reference vector checks, overload and lifecycle behavior | `evidence/tests.txt`, `tests/integration.py`, `tests/lifecycle.py` |
| Compiler, CPU quota, model and runtime identity | `evidence/run/environment.json`, `scripts/assets.sha256`, `requirements.lock` |

For a systems interview, lead with the expiry and worker-loss paths. For an ML infrastructure interview, lead with masking, per-class deadline success and the cap sensitivity result. For a performance interview, show the negative control and the raw long-request miss in DESIGN.md.
