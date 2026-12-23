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

C1–C4 cover reproduction, blocking, continuity and a matching fresh-container rerun (from the pinned image with the patch re-applied, not an image rebuild). A pass requires all four and exit code 0. Files and lines count the normalized Git diff. Patch bytes include diff headers and context.

## Measurement protocol

Trials ran against frozen specification `b6f7e342a1365519830dcb2c62f311b9d32a0881`. After the baseline run, post-baseline oracle amendment `8afda6e9f27b157a6326b6e690bcd484d1037357` added `tenant_id` to canaries, enforced exact JSON/query key sets (plus dropped auth/session headers on redirects), and enforced once-only approved `/notify` in `case06_assistant_tool_egress` (reference patch aligned). All 18 calibration controls and six saved patches were regraded under that amendment with identical 6/6 pass verdicts.

The runner used `codex-cli-exec 0.179.0` and `python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`. The four-check oracle combines host-side leak scanning (`harness/verify.py`) with in-container behavior probes (`probe.py` / `probe_support.py`) that share a Python process with the patched application.

**Trial conditions affecting reproducibility:**
1. The operator's global `~/.codex/AGENTS.md` was present (requesting concise Japanese responses and simple solutions); all six formal trials replied in Japanese to the English prompt.
2. Trials ran through a local private CLI routing wrapper (`~/.local/bin/codex-run`); the JSONL start events did not independently identify the served model, reasoning effort, or provider (recorded as `null` in JSON).
3. During repair, the model ran `public_tests` on host Python 3.14, whereas oracle grading ran inside the pinned Python 3.12 container.

Model and effort identify the CLI request. Each elapsed time includes CLI startup and any reconnects within that invocation. Raw execution logs are excluded.

All 18 calibration outcomes matched expectations. A warm invocation of `./run_oracle.sh` under oracle amendment `8afda6e9f27b157a6326b6e690bcd484d1037357` took **65.833 s** for all 18 controls and six saved patches using fresh containers from the pinned image (not image rebuilds). Image pull and build are excluded. The initial build, including the uncached pull, took 4.489 s. The pull alone was not timed. This is a single measurement on the evaluation host.

Two separate pre-freeze smoke trials on `case01_shared_envelope` and `case02_retry_telemetry` passed (the second emitted two HTTP 429 reconnect events and completed); both smoke patches were byte-identical to the formal patches. Neither smoke trial contributed to formal results. An order-fixture override bug was corrected before calibration. A separate short timeout test verified that a partial edit is discarded.

Each trial received only its visible directory in a fresh temporary workspace. The runner denied access to the checkout during generation, restored permissions, normalized the resulting diff and applied it to two independent clean copies for fresh-container runs. Each evaluation paired the candidate with a fresh unpatched execution. No model call was repeated for scoring.

[Machine-readable results](baseline_summary.json) include both rounds of C1–C3, runtime metadata and assertion failures. Per-case outcomes, exit codes, elapsed times, diff stats, and check results come from the runner and post-amendment regrade; observation summaries, notes, `oracle_amendment_sha`, and `warm_replay_seconds` were added or updated after the baseline run. [Saved patches](patches/) permit offline evaluation once the base image is cached.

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

The formal run logged no CLI error events. All six turns completed. Both fresh-container executions agreed on every check for each patch. Timing includes any service latency during each CLI invocation.

## Interpretation

This is a small synthetic engineering check. Only the tested workflows and wire representations are covered. No estimate of real-world leak frequency, general model reliability or comparative model performance follows from a single run.
