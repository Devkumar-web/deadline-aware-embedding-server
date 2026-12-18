# Design and correctness

## Request path

1. A loopback HTTP client posts one JSON text. The asynchronous Python gateway records a Linux monotonic timestamp before reading the body. It rejects empty text, oversized bodies, and input over 256 wordpieces including special tokens. It loads the model's pinned fast tokenizer, disables implicit truncation and padding, and preserves Unicode.
2. The gateway assigns a request ID and writes a line of integers to the worker's private stdin pipe. A single event loop owns the ID-to-future map. Requests can finish out of order. The pending limit is queue capacity plus maximum batch size. A second bound in the C++ worker enforces the actual waiting-room capacity.
3. A native input thread parses and enqueues token IDs. A condition variable wakes the scheduling thread on an arrival, a collection-window timeout, or input EOF. Queue selection and removal occur under the same mutex. The scheduler releases that mutex before inference. One worker executes one batch at a time. This design provides a controlled CPU baseline and permits arrivals during execution.
4. The worker right-pads input IDs with zero, builds an attention mask and all-zero token types, and executes one ONNX session. It sums the nonpadding token states and L2-normalizes the result. For a nonzero vector, normalizing the sum gives the same result as normalizing the mean. CLS and SEP participate according to the mask. Each response has 384 coordinates.
5. A mutex keeps complete JSON replies from different native threads on separate lines. The gateway resolves the matching future and applies its deadline check before serializing the response. The client independently checks arrival of the entire response against the scheduled arrival time.

HTTP and tokenization run in Python. Queue ownership, batch selection, tensor construction, inference, pooling and normalization run in C++17. Text pipes simplify inspection and cost extra parsing, copies and formatting. Timing in the benchmark includes this cost. Both processes must share Linux's monotonic time base.

## Dispatch rules

| Policy | Choice |
|---|---|
| Single | Dispatch the oldest live request immediately, even when the collection window is positive. |
| FIFO | Collect in admission order while batch count and padded token budget permit. Stop at the first member that would exceed the budget. |
| Length-aware | Group token lengths into upper bounds 16, 32, 64, 128 and 256. Normally choose the most populated bucket. Resolve equal counts by the first queued member. |

For length-aware dispatch, an oldest request at least `age_us` old takes precedence. Otherwise, a request whose deadline falls within `guard_us` gets priority. The earliest such deadline wins and the anchor is explicitly included, even if its bucket contains earlier arrivals. Fill the chosen bucket in queue order within budget. An aged anchor can make progress at the next dispatch if it is still live. A running batch is non-preemptive. Long execution, overload and expiration prevent an absolute latency guarantee.

All policies remove already-expired queued work before selection. The two batching policies can wake early at the earliest deadline minus the fixed guard. They dispatch immediately when a batch is full or when queued work cannot all fit in the selected batch. The first queued request establishes the maximum collection window. The guard is a tunable margin, not a learned service-time prediction. A request that runs past deadline still consumes CPU. The service returns a deadline error and discards the vector.

For batch size b and maximum member length L, the padded cost proxy is b × L. Every batch obeys both the request cap and token-slot cap. A single legal request always fits the minimum budget of 256. The proxy controls input allocation and correlates with wasted computation. Attention also has a sequence-length-squared component, and real runtime depends on kernel and hardware. Measure elapsed time separately.

## Complexity and resource bounds

For Q pending requests and B selected, expiration and bucket scans traverse the queue. Sorting selected indices takes O(B log B). Repeated middle erases in the bounded deque can cost O(BQ) in the worst case. Default Q is 64 and B is 8. A larger deployment should profile this choice before replacing it with bucket-local deques or deadline heaps. In-flight input storage scales with Q × 256 token IDs and the current batch. The runtime, network stack and JSON responses have additional memory costs. A bound on admitted work does not bound the number of inbound TCP connections.

## Failure semantics

| Situation | Observable result |
|---|---|
| Invalid input or impossible deadline parameter | HTTP 400 |
| Body or text exceeds byte cap | HTTP 413 |
| More than 256 token IDs including special tokens | HTTP 422 |
| No admission slot | HTTP 429 |
| Expired in queue or completed after the server deadline check | HTTP 504 |
| Worker offline | HTTP 503 and unhealthy readiness |
| Inference failure | HTTP 500 with diagnostic on worker stderr |

A successful HTTP response can still miss the client's deadline. Deadlines influence scheduling, and a 504 may arrive after the deadline because an active batch cannot be interrupted. A disconnected client can leave work in flight until native completion. There is no persistent queue or replay. The gateway can be restarted with its worker; a supervisor is required for automatic restart. Normal EOF drains live queued work and joins the scheduling thread.

## Why these implementation choices matter in an interview

- **Why embeddings?** Padded encoder inference has a reproducible input-to-vector contract. You can compare batched output against a per-input reference and isolate the scheduling effect. Autoregressive generation adds a decode loop, KV-cache management and token-level latency metrics beyond this project's scope.
- **What did you implement?** The scheduler, C++ tensor and pooling path, bounded admission, trace instrumentation, open-loop benchmark, and verifier. MiniLM supplies pretrained weights, Hugging Face supplies tokenization, and ONNX Runtime supplies optimized inference kernels.
- **What happens at saturation?** Queue age rises, waiting requests expire, and long batches can occupy the worker past other deadlines. Compare offered load, on-time throughput, class-specific success, and rejections together.
- **Could fewer padded tokens hurt?** Yes. Waiting for a compatible request can cost more than the saved compute. Small buckets can shrink batches. A policy can also improve aggregate goodput by serving more short requests while long requests accumulate misses.
- **How would you investigate a regression?** Pick one raw request, reconstruct its scheduled offset and launch delay, then inspect its native queue time, execution time, batch size and padded width. Group rows sharing a batch within the same run. Client latency includes additional HTTP, serialization, tokenization and scheduling costs.
- **What would change on a GPU?** Recalibrate execution cost, batch sizes and deadlines, and measure host-to-device transfer and GPU utilization. CPU results cannot establish a GPU performance claim.
- **Where would you go next?** Estimate service time by batch shape on a separate calibration set, compare fixed guard and predicted-slack scheduling, and test tail behavior on an isolated client/server pair with a real traffic trace. These are experiments for a later version.

## Walk through a real miss

Open the primary request log and select repetition 0, burst traffic, 49 requests/s, sequence 15. All three policies received the same 121-token passage at the same planned offset. Single-request inference spent 229.0 ms queued and 56.7 ms executing. The client received it in 288.6 ms, within the 330 ms deadline. Under length-aware batching it joined three passages padded to width 124. It waited 287.5 ms and its batch took 166.4 ms to execute. The client observed 458.5 ms and HTTP 504. Under FIFO the request expired in the queue and the client observed 557.2 ms. Expiration is checked between batches, so the 504 can arrive well after the deadline.

This trace illustrates the limit of a fixed guard. Similar lengths can keep padding low while an entire batch still costs more than the remaining time. A scheduler that estimates service time would need separate measurements by batch shape and an explicit policy for requests it predicts will miss.
