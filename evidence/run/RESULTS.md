# CPU benchmark results

5,400 scheduled requests across 54 measured runs. Deadline 330 ms. 3 repetitions of 2 seconds per condition. Host CPU AMD EPYC 7763 64-Core Processor. Linux cgroup CPU quota 200000 100000. ONNX intra-op threads 1.

On-time completions per second use the scheduled arrival and the time the client received the response body. Each cell shows the median and the observed range across repetitions.

| Traffic | Offered req/s | Single | FIFO | Length-aware |
|---|---:|---:|---:|---:|
| steady | 26 | 26.0 (26.0–26.0) | 26.0 (26.0–26.0) | 26.0 (26.0–26.0) |
| steady | 49 | 49.0 (49.0–49.0) | 19.5 (14.0–21.0) | 42.0 (39.0–49.0) |
| steady | 75 | 69.0 (46.0–75.0) | 14.5 (10.0–27.0) | 72.5 (49.5–74.5) |
| burst | 26 | 26.0 (26.0–26.0) | 18.0 (16.5–20.0) | 25.5 (22.5–26.0) |
| burst | 49 | 42.5 (42.0–43.5) | 12.0 (8.5–21.0) | 34.0 (33.5–38.5) |
| burst | 75 | 53.0 (48.5–55.0) | 19.5 (14.5–23.0) | 52.5 (38.5–59.5) |

## Per-class outcomes

Success uses all offered requests in the class. The latency column is the median of run-level p99 values across all responses, including fast rejections. Read latency alongside success.

| Traffic | Offered req/s | Policy | Short on time | Long on time | Short / long p99 ms | Padding |
|---|---:|---|---:|---:|---:|---:|
| steady | 26 | single | 100.0% | 100.0% | 48.8 / 79.0 | 0.0% |
| steady | 26 | fifo | 100.0% | 100.0% | 120.9 / 158.5 | 5.1% |
| steady | 26 | length | 100.0% | 100.0% | 101.2 / 125.9 | 0.0% |
| steady | 49 | single | 100.0% | 100.0% | 127.7 / 139.3 | 0.0% |
| steady | 49 | fifo | 42.7% | 21.1% | 519.9 / 501.4 | 50.1% |
| steady | 49 | length | 92.2% | 77.6% | 381.6 / 510.3 | 3.6% |
| steady | 75 | single | 87.5% | 74.3% | 350.2 / 363.7 | 0.0% |
| steady | 75 | fifo | 26.4% | 11.4% | 508.8 / 519.8 | 53.9% |
| steady | 75 | length | 91.3% | 74.3% | 342.9 / 364.9 | 6.2% |
| burst | 26 | single | 100.0% | 100.0% | 214.4 / 242.4 | 0.0% |
| burst | 26 | fifo | 73.4% | 61.7% | 456.3 / 463.9 | 47.0% |
| burst | 26 | length | 98.2% | 87.2% | 308.7 / 333.6 | 3.7% |
| burst | 49 | single | 86.7% | 88.2% | 370.0 / 374.0 | 0.0% |
| burst | 49 | fifo | 30.3% | 22.4% | 578.5 / 576.4 | 52.9% |
| burst | 49 | length | 74.8% | 64.5% | 415.9 / 429.7 | 5.4% |
| burst | 75 | single | 71.0% | 64.8% | 377.7 / 382.5 | 0.0% |
| burst | 75 | fifo | 27.0% | 20.0% | 540.1 / 535.2 | 54.2% |
| burst | 75 | length | 72.2% | 49.5% | 459.9 / 464.8 | 6.9% |

## Measurement details

HTTP outcomes across all runs: {200: 3740, 504: 1660}. Largest run-level p99 launch delay: 30.17 ms. Selected collection windows in microseconds: {'single': 0, 'fifo': 0, 'length': 0}.

Padding is the fraction of executed input slots occupied by pad tokens. Each batch contributes once. Calibration, tuning scores, raw request timings and aggregate counts are in this folder.
