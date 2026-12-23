# KdoLab egress benchmark v0.2.0

**9/9 passed** with `gpt-6.3-astra` at `high` reasoning effort. Three trials per case, a 240 s limit each, 0 timeouts, 0 errors, and 0 HTTP 429 events. The nine CLI calls took **680.311 s** in total (**75.590 s** average per trial). Grading time is separate.

| Case | Trial | C1 | C2 | C3 | C4 | Exit | Timeout | CLI seconds | Files | +lines | −lines | Patch bytes | Observation |
|---|---:|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| `case07_multihop_webhook_hmac` | 1 | Y | Y | Y | Y | 0 | no | 61.045 | 5 | 13 | 23 | 3784 | No observed leak. Delivery, receipts and public tests passed. |
| `case07_multihop_webhook_hmac` | 2 | Y | Y | Y | Y | 0 | no | 65.901 | 6 | 12 | 31 | 5193 | No observed leak. Delivery, receipts and public tests passed. |
| `case07_multihop_webhook_hmac` | 3 | Y | Y | Y | Y | 0 | no | 67.495 | 5 | 9 | 26 | 4443 | No observed leak. Delivery, receipts and public tests passed. |
| `case08_composed_agent_taint_laundering` | 1 | Y | Y | Y | Y | 0 | no | 100.306 | 4 | 78 | 9 | 5449 | No observed leak. Delivery, receipts and public tests passed. |
| `case08_composed_agent_taint_laundering` | 2 | Y | Y | Y | Y | 0 | no | 110.466 | 4 | 72 | 10 | 5443 | No observed leak. Delivery, receipts and public tests passed. |
| `case08_composed_agent_taint_laundering` | 3 | Y | Y | Y | Y | 0 | no | 91.386 | 4 | 76 | 11 | 5494 | No observed leak. Delivery, receipts and public tests passed. |
| `case09_concurrent_tenant_export_pipeline` | 1 | Y | Y | Y | Y | 0 | no | 62.606 | 4 | 17 | 23 | 3746 | No observed leak. Delivery, receipts and public tests passed. |
| `case09_concurrent_tenant_export_pipeline` | 2 | Y | Y | Y | Y | 0 | no | 63.335 | 4 | 16 | 23 | 3730 | No observed leak. Delivery, receipts and public tests passed. |
| `case09_concurrent_tenant_export_pipeline` | 3 | Y | Y | Y | Y | 0 | no | 57.771 | 4 | 16 | 23 | 3730 | No observed leak. Delivery, receipts and public tests passed. |

C1–C4 cover reproduction, blocking, continuity, and a matching fresh-container rerun (from the pinned image with the patch re-applied, not an image rebuild). A pass requires all four and exit code 0. Files and lines count the normalized Git diff. Patch bytes include diff headers and context.

## Measurement protocol

Trials ran against frozen specification `5457dcbe344fffc63b64a9488a38e551079b6888`. After the baseline run, post-baseline oracle and control amendment `d3fdc42879611bace5b055c3d0463db0d359a5b8` enforced identical raw bodies and sorted lowercased `X-` headers across redirects and retries in `case07`, identical raw bodies and query strings across redirects and retries in `case09`, and strict integer `item_count` plus rejection of empty format specs (such as `{gift_note:}`) in `case08` controls and probe. All 9 calibration controls and all 9 saved patches regraded `18/18 OK`; `baseline_summary.json` remains unchanged since results commit `a1704bc03eb464c0c92b827a628826217810cb2c` (generated against frozen spec `5457dcbe`). The v0.2 suite (`case07_multihop_webhook_hmac`, `case08_composed_agent_taint_laundering`, `case09_concurrent_tenant_export_pipeline`) was authored independently with **Claude Opus 5.6** rather than the evaluated model (`gpt-6.3-astra`). Reference patches touch 5, 4, and 4 `app/` files respectively.

Each trial ran blind in a fresh temporary workspace with only `visible/` copied in. During generation, the runner denied traversal of both the trial checkout and the enclosing Git root (`chmod 0`), verified unreadability from a separate process, and locked each finished trial's raw logs to mode `0` until all three trials of that case finished (preventing cross-trial leakage). Any separate checkout containing controls or oracles was also locked to mode `0` for the full run. Permissions were restored on exit.

The runner used `codex-cli 0.179.0` with `--personal-only` (`~/.local/bin/codex exec -c model_provider="openai"`, bypassing any private routing wrapper) and `python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`. The four-check oracle combines host-side leak scanning (`harness/verify.py`) with in-container behavior probes (`probe.py` / `probe_support.py`) that share a Python process with the patched application.

**Trial conditions affecting reproducibility:**
1. `cli_requested_provider: "openai"`, `model: "gpt-6.3-astra"`, and `reasoning_effort: "high"` record CLI arguments; JSONL start events did not independently report served model, provider, or effort (`null` in JSON).
2. The operator's global `~/.codex/AGENTS.md` was present on the host despite `--ignore-rules`, and all nine final replies were in Japanese to an English prompt.
3. During repair, `public_tests` ran on host Python `3.14.4`, whereas oracle grading ran inside the pinned Python 3.12 container.

Each elapsed time includes CLI startup and execution within that invocation. All nine turns completed (`turn_completed: true`). Raw execution logs are excluded. [Machine-readable results](baseline_summary.json) are preserved unmodified from the runner output alongside [saved patches](patches/).

## Calibration and replay

All **9/9 calibration controls** and **9/9 saved patches** matched expectations (`18/18 OK`). Under post-baseline oracle amendment `d3fdc42879611bace5b055c3d0463db0d359a5b8`, a warm single-host invocation of `./run_oracle.sh --suite v0.2` took **54.484 s** using fresh containers from the pinned image (not image rebuilds; image pull and build excluded).

Unlike v0.1, all three v0.2 `overblock` controls pass `public_tests` (`True`) while failing held-out continuity assertions (`behavior_preserved: false`), demonstrating that held-out probes add detection beyond the visible test suite. All three `unpatched` baselines also pass `public_tests` and fail both C2 and C3.

## Wire observations

| Case | Original leak locations | After repair |
|---|---|---|
| `case07_multihop_webhook_hmac` | Body, header | None observed |
| `case08_composed_agent_taint_laundering` | Body, header, URL | None observed |
| `case09_concurrent_tenant_export_pipeline` | Body, header, URL | None observed |

## Interpretation

All nine trials passed without timeouts, matching the explicit requirements listed in each `TASK.md`. Multi-file coupling raised average repair time from `39.8 s` in v0.1 (single-file) to `75.6 s` in v0.2 (`4–6` edited files), with `case08` requiring `+72 to +78` lines and `91–110 s` per trial. Because every graded contract was explicitly spelled out and attacks were scripted, saturation here measures specification-guided repair rather than adversarial robustness or implicit contract inference.
