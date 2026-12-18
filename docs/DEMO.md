# Five-minute technical demonstration

**Minute one.** Run `bash scripts/test.sh`. Explain why checking shape alone would miss a padding-mask bug. The integration test compares all coordinates to independently pooled single-input outputs, checks unit norm and exercises mixed lengths and Unicode.

**Minute two.** Run `.venv/bin/python scripts/demo.py`. Identify two requests from the same batch. Point out their individual token counts, shared padded width, and queue times. The password example makes the returned vectors interpretable. It is a demonstration and supplies no retrieval-quality score.

**Minute three.** Open `evidence/run/goodput.png`. Define an on-time completion from the scheduled client arrival to receipt of the entire body. Describe what happened under light load, then under a burst. Show the single-request baseline on the same chart.

**Minute four.** Open the holdout and batch-cap reports. Explain the distinction between a fixed-cap comparison that isolates batch composition and a cap-tuned comparison that a deployer would actually use. State the long-input success rate alongside aggregate goodput.

**Minute five.** Use the sequence-15 trace in DESIGN.md. Explain why a low-padding batch still missed its deadline and what evidence would justify a cost predictor. Finish by running the evidence verifiers from the README. The logs and code travel with the project.

## Questions worth practicing

1. Under what exact conditions does your oldest request win the next dispatch? Can a long-running batch invalidate a latency promise?
2. If a worker dies with pending requests, how does every waiting handler find out? What happens to readiness?
3. How do you know the grouping policy did not change the embedding values?
4. Why might the p99 go down when the server starts rejecting more work?
5. What does a cap of one do to FIFO? What does it do to length-aware selection when the queue already contains many requests?
6. If you move the client off-host, which clock differences matter? The benchmark measures elapsed time on the client. The private absolute deadlines used between gateway and native worker rely on a shared Linux clock.
7. How much of the measured speed difference comes from padding, waiting, age priority, or run-to-run noise? Use the actual experiments and identify effects they cannot isolate.
