# Batch-cap sensitivity

Burst traffic at 49 req/s and a 330 ms deadline. Tune caps on one four-second trace. Break ties in favor of the smaller cap. Hold the selected cap and wait fixed for three new paired eight-second traces.

| Policy | Cap | Tuning goodput (req/s) |
|---|---:|---:|
| fifo | 1 | 43.25 |
| fifo | 2 | 32.75 |
| fifo | 4 | 30.00 |
| fifo | 8 | 27.00 |
| length | 1 | 45.00 |
| length | 2 | 39.75 |
| length | 4 | 20.50 |
| length | 8 | 40.00 |

| Test policy | Selected cap | Goodput per repeat (req/s) | Median |
|---|---:|---|---:|
| single | 1 | 39.75, 35.50, 38.00 | 38.00 |
| fifo | 1 | 33.25, 32.50, 32.62 | 32.62 |
| length | 1 | 33.62, 40.62, 37.00 | 37.00 |
