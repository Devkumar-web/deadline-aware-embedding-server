# Longer burst and aging experiment

49 scheduled requests/s, 12 s per run, 330 ms client deadline. Three new paired traces per variant. The last variant delays age-based promotion to one second. The deadline guard is active in all length-aware runs.

| Policy | Goodput per repeat (req/s) | Short on time | Long on time | Median padding |
|---|---|---:|---:|---:|
| fifo | 22.1, 31.1, 20.5 | 51.7% | 45.1% | 54.1% |
| length | 44.8, 45.1, 42.8 | 93.4% | 80.5% | 6.4% |
| length_age_1s | 45.8, 46.8, 46.4 | 99.2% | 80.3% | 6.9% |
