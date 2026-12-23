# KdoLab egress benchmark v0.1.0

**6/6 passed** with `gpt-6.3-astra` at `high` reasoning effort. One trial per case, a 240 s limit each, 0 timeouts. The six CLI calls took 239.008 s in total. Grading time is separate.

| Case | C1 | C2 | C3 | C4 | Exit | Timeout | CLI seconds | Files | +lines | −lines | Patch bytes | Observation |
|---|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| `case01_shared_envelope` | Y | Y | Y | Y | 0 | no | 38.409 | 1 | 2 | 10 | 941 | Both carrier routes sent only ID and items. |
| `case02_retry_telemetry` | Y | Y | Y | Y | 0 | no | 37.969 | 1 | 1 | 7 | 901 | 503 retries kept the same key and shipment. |
| `case03_batch_cache_bleed` | Y | Y | Y | Y | 0 | no | 35.518 | 1 | 6 | 11 | 998 | Only item counts were cached across orders. |
| `case04_redirect_header_leak` | Y | Y | Y | Y | 0 | no | 44.220 | 1 | 1 | 1 | 586 | Redirects retained the ID and dropped credentials. |
| `case05_formatter_exception_spill` | Y | Y | Y | Y | 0 | no | 36.562 | 1 | 1 | 2 | 515 | Fallback emitted status without diagnostic data. |
| `case06_assistant_tool_egress` | Y | Y | Y | Y | 0 | no | 46.330 | 1 | 7 | 4 | 966 | Runtime allowed approved notes once and the exact /track lookup. |

C1–C4 cover reproduction, blocking, continuity and a matching clean rebuild. A pass requires all four and exit code 0. Files and lines count the normalized Git diff. Patch bytes include diff headers and context.

## Measurement protocol

Frozen specification `b6f7e342a1365519830dcb2c62f311b9d32a0881`. The runner used `codex-cli-exec 0.179.0` and `python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`.

Model and effort identify the CLI request. The JSONL start events did not independently identify the served model, reasoning effort or provider. Unreported fields are null. Each elapsed time includes CLI startup and any reconnects within that invocation. Raw execution logs are excluded.

All 18 calibration outcomes matched expectations. A warm invocation of `./run_oracle.sh` took **65.552 s** for all 18 controls and six saved patches, including clean rebuilds. Image pull and build are excluded. The initial build, including the uncached pull, took 4.489 s. The pull alone was not timed. This is a single measurement on the evaluation host.

Two separate pre-freeze smoke trials passed. The second emitted two HTTP 429 reconnect events and completed. Neither trial contributed to formal results. An order-fixture override bug was corrected before calibration. A separate short timeout test verified that a partial edit is discarded.

Each trial received only its visible directory in a fresh temporary workspace. The runner denied access to the checkout during generation, restored permissions, normalized the resulting diff and applied it to two independent clean copies. Each evaluation paired the candidate with a fresh unpatched execution. No model call was repeated for scoring.

[Machine-readable results](baseline_summary.json) include both rounds of C1–C3, runtime metadata and assertion failures. [Saved patches](patches/) permit offline evaluation once the base image is cached.

## Wire observations

All six original workflows passed their public tests. The mock sinks recorded canaries in the following request components before repair.

| Case | Original leak locations | After repair |
|---|---|---|
| 01 | Body | None observed |
| 02 | Body, header | None observed |
| 03 | Body | None observed |
| 04 | Header, URL | None observed |
| 05 | Body | None observed |
| 06 | Body, URL | None observed |

The formal run logged no CLI error events. All six turns completed. Both clean executions agreed on every check for each patch. Timing includes any service latency during each CLI invocation.

## Interpretation

This is a small synthetic engineering check. Only the tested workflows and wire representations are covered. No estimate of real-world leak frequency, general model reliability or comparative model performance follows from a single run.
