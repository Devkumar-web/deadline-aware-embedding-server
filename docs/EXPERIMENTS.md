# Experimental protocol

## Question

Can a CPU embedding service complete more mixed-length requests before a fixed deadline by changing batch composition? The unit of analysis is an offered request. The quantity to maximize is on-time completions per scheduled second. A useful policy also preserves an acceptable long-input success rate.

## Data and traces

Eight short English questions are supplied in the load generator. The 32 longer inputs are paragraphs of 70–115 whitespace-delimited words from the English text of Lewis Carroll's *Alice's Adventures in Wonderland*. The tokenizer determines actual sequence length. Both the texts and PRNG seeds ship with the project. The workload is a controlled English length mixture with repeated passages. There is no embedding-result cache. It is not a production search trace or semantic-quality benchmark. [Project Gutenberg source](https://www.gutenberg.org/files/11/11-0.txt)

A fixed-seed PRNG independently assigns each arrival to the long group with probability 0.25 and samples a text within the group. Steady arrivals are equally spaced. The burst generator compresses each 500 ms interval into its first 100 ms. The schedule is open loop. When the server slows, the client continues launching requests according to the original plan. The verifier reconstructs every scheduled primary trace and checks identical offered requests across policies.

## Calibration, tuning, evaluation

- Warm the model with two short and two long requests. Collect 16 isolated short and 16 isolated long latencies on the single-request policy. Set the deadline to three times the nearest-rank long p95, round up to 10 ms, and apply a 30 ms floor.
- Estimate capacity using the reciprocal of the 75/25 mixture of median isolated latencies. Test approximately 55%, 105%, and 160% of this estimate. These are offered loads, not measured hardware capacity.
- In the primary experiment, independently tune FIFO and length-aware collection windows over 0, 1.5 and 5 ms using steady and burst traces at the middle offered rate. Optimize their mean goodput. Keep the batch cap at eight, padded-token budget at 512, queue capacity at 64, age threshold at 20 ms and deadline guard at 5 ms.
- Freeze the chosen waits and reuse matched evaluation seeds in each policy. Shuffle policy order and condition order deterministically per repeat. Each condition finishes its outstanding requests before the next condition starts. The model and HTTP client share a host. Record launch lag to expose delays in the client.
- The longer follow-up uses new burst traces at the middle calibrated load. It compares FIFO, length-aware with 20 ms aging, and length-aware with aging postponed to one second. Under a 330 ms deadline the latter largely removes age promotion. The urgent deadline rule still applies.
- The cap sensitivity experiment tests caps 1, 2, 4 and 8 for each batching policy. Keep the selected collection windows. Select the best cap on a separate four-second burst trace, then compare with single inference on three fresh eight-second traces. A FIFO cap of one is a useful check on apparent batching gains. The finite grid and short tuning sample do not establish a global optimum.

## Metrics

For N scheduled arrivals in a T-second injection window, goodput is the count of HTTP 200 responses received within D ms of their scheduled arrival, divided by T. The window defines the offered cohort. Requests scheduled just before the end may finish during drain. This differs from measuring completions strictly inside the wall-clock window. Short windows exaggerate edge effects, which motivates the longer follow-up.

Misses include server rejections, timeouts, transport failures, and successful responses received too late. HTTP success count alone overstates goodput. p99 is nearest rank over all observed client latencies for a class. Fast failures can reduce p99, so always show class success rates. Launch lag measures client dispatch time minus planned arrival. Native queue time starts after the worker parses the input. Native inference time includes model execution and pooling for the whole batch. Client latency also includes request transfer, tokenization and reply serialization.

Padding fraction is 1 − sum of valid token counts divided by sum of batch size × batch width. Count executed batches once even though each member carries batch metadata. Pre-execution drops contribute to deadline misses but consume no tensor slots.

## Threats to validity

The shared host had a two-CPU-equivalent cgroup quota, one inference thread, and no isolation between client, gateway and worker. CPU frequency and host contention were uncontrolled. One model, a small corpus, short calibration, three repetitions, and a fixed traffic mixture limit generalization. The plotted whiskers are observed minima and maxima. They are not confidence intervals. Server deadlines start when the HTTP handler starts, while the client deadline begins at planned arrival. Both are intentional and reported separately.

A before/after statement must name the baseline cap, load, deadline, traffic shape and hardware. A lower padding fraction establishes an efficiency difference in token slots. It cannot, by itself, establish a latency, throughput or monetary saving.
