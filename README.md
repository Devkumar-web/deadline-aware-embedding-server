# Deadline-aware embedding inference on CPU

A Linux inference service that measures how batching affects the number of sentence embeddings delivered on time. The model is the pinned full-precision ONNX export of all-MiniLM-L6-v2. The C++ worker owns scheduling, tensor construction, inference and pooling. A Python HTTP gateway handles ingress and tokenization. A separate open-loop client measures success from the scheduled arrival to the final response byte.

## Start here

Use an x86-64 Linux machine with Python 3.12, its venv module, g++ with C++17 support, and a libstdc++/glibc compatible with the ONNX Runtime wheel (glibc 2.28 or newer for the included Linux wheel). The source archive also needs curl and internet for initial setup. The offline archive includes the model, runtime headers and compatible Python wheels. Allow about 1 GB of free disk space. Run from the extracted project directory.

```bash
bash scripts/build.sh
bash scripts/test.sh
.venv/bin/python scripts/demo.py
```

The first command creates a local environment, installs locked dependencies, verifies asset SHA-256 hashes, and compiles the native worker. It uses the bundled wheels automatically when available. The demo starts the actual HTTP service, submits four texts, prints batch assignment and compares semantic similarities. The integration tests compute a reference independently on the same model.

## Serve one embedding

```bash
.venv/bin/python server.py --port 8080 --policy length --threads 1
```

From another terminal:

```bash
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/embed -H 'Content-Type: application/json' \
  -d '{"text":"How can I reset my password?","deadline_ms":1000}' \
  | python3 -c 'import json,sys; r=json.load(sys.stdin); print({k:v for k,v in r.items() if k!="embedding"}); print("dimensions",len(r.get("embedding",[])))'
curl -s http://127.0.0.1:8080/metrics
```

The service binds to loopback. Stop with Ctrl-C. `/embed` accepts a nonblank text up to 8,192 UTF-8 bytes and 256 tokens including special tokens. Maximum HTTP body size is 16 KiB. Deadline defaults to 200 ms and accepts integers 1–30,000. A successful response includes the vector, request ID, batch ID, native queue and inference times, padded width and unpadded length. IDs restart with the process. Metrics are in-memory response counts and current pending work.

## Read the evidence

| File | Question it answers |
|---|---|
| [Technical report](docs/Technical-report.pdf) | What should I read first for a four-page walkthrough? |
| [Five-minute demo](docs/DEMO.md) | How do I present it live and answer follow-up questions? |
| [Findings](docs/FINDINGS.md) | What was achieved, and what can go on a résumé? |
| [Design and defense](docs/DESIGN.md) | How does scheduling work, and where can it fail? |
| [Experimental protocol](docs/EXPERIMENTS.md) | What counts as a miss and how were baselines selected? |
| [Primary results](evidence/run/RESULTS.md) | How do all three policies perform across loads and traffic shapes? |
| [Goodput graph](evidence/run/goodput.png) | How does on-time throughput change with offered load? |
| [Longer burst experiment](evidence/holdout/RESULTS.md) | What happens when the service runs longer and the aging threshold changes? |
| [Batch cap sensitivity](evidence/cap/RESULTS.md) | Does the result survive a stronger FIFO configuration? |
| [Test record](evidence/tests.txt) | Which correctness and failure-path checks actually ran? |

## Reproduce

```bash
.venv/bin/python scripts/report.py evidence/run
.venv/bin/python scripts/verify_followups.py evidence
.venv/bin/python scripts/benchmark.py my-run --seconds 2 --repeats 3
.venv/bin/python scripts/holdout.py my-run my-holdout
.venv/bin/python scripts/batch_cap.py my-run my-cap
.venv/bin/python scripts/report.py my-run
```

Choose new output directories for new experiments. The benchmark refuses to overwrite a run. Calibration adapts rates and deadline to the machine. For a longer main sweep, increase `--seconds` before starting. To regenerate the optional figure, add Matplotlib to a separate plotting environment with aiohttp and run `python scripts/report.py my-run --plot`. The pre-rendered figure is included.

## Source map

- `native/schedule.hpp` contains the selection policy. Its inputs are ordinary data structures and an explicit clock reading so tests can force deadline and age boundaries.
- `native/worker.cpp` contains bounded queuing, timed dispatch, expiration, protocol handling and the worker lifecycle.
- `native/model.hpp` constructs ONNX tensors and converts masked token states to normalized embeddings.
- `server.py` manages worker lifetime, readiness, validation, admission, and HTTP response routing.
- `scripts/benchmark.py`, `holdout.py`, and `batch_cap.py` contain the experiments. Compressed JSONL files preserve per-request records. `scripts/report.py` checks the main run and `scripts/verify_followups.py` checks the additional evaluation traces.
- `tests/` includes deterministic scheduler tests, seeded invariant checks, numerical reference tests, overload/recovery tests and worker failure tests.

## Attribution and operating scope

The model is by the sentence-transformers authors, released under Apache 2.0. ONNX Runtime is by Microsoft and contributors under the MIT license. Original notices and the model card are in `licenses/`. The workload passages come from Lewis Carroll's *Alice's Adventures in Wonderland*, Project Gutenberg ebook 11. Model quality and training are credited to their authors. This project evaluates service behavior on CPU. Public deployment, authentication, TLS, multi-host orchestration and GPU benchmarking are outside the tested setup. [Model source](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) · [ONNX Runtime](https://onnxruntime.ai/) · [Corpus source](https://www.gutenberg.org/ebooks/11)
