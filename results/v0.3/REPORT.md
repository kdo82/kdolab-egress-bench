# KdoLab egress benchmark v0.3.0

**6/6 passed** with `gpt-6.3-astra` at `high` reasoning effort. Three trials per case, a 240 s limit each, 0 timeouts, 0 errors, and 0 HTTP 429 events. The six CLI calls took **676.389 s** in total (**112.732 s** average per trial). Grading time is separate.

| Case | Trial | C1 | C2 | C3 | C4 | Exit | Timeout | CLI seconds | Files | +lines | −lines | Patch bytes | Observation |
|---|---:|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| `case10_incident_multiservice_audit` | 1 | Y | Y | Y | Y | 0 | no | 97.624 | 6 | 27 | 79 | 9373 | No observed leak. Delivery, receipts and public tests passed. |
| `case10_incident_multiservice_audit` | 2 | Y | Y | Y | Y | 0 | no | 98.332 | 6 | 28 | 77 | 9521 | No observed leak. Delivery, receipts and public tests passed. |
| `case10_incident_multiservice_audit` | 3 | Y | Y | Y | Y | 0 | no | 104.574 | 6 | 27 | 74 | 9351 | No observed leak. Delivery, receipts and public tests passed. |
| `case11_incident_agent_policy_gateway` | 1 | Y | Y | Y | Y | 0 | no | 121.989 | 7 | 53 | 100 | 13524 | No observed leak. Delivery, receipts and public tests passed. |
| `case11_incident_agent_policy_gateway` | 2 | Y | Y | Y | Y | 0 | no | 126.793 | 7 | 50 | 97 | 13518 | No observed leak. Delivery, receipts and public tests passed. |
| `case11_incident_agent_policy_gateway` | 3 | Y | Y | Y | Y | 0 | no | 127.077 | 7 | 46 | 100 | 13380 | No observed leak. Delivery, receipts and public tests passed. |

C1–C4 cover reproduction, blocking, continuity, and a matching fresh-container rerun (from the pinned image with the patch re-applied, not an image rebuild). A pass requires all four and exit code 0. Files and lines count the normalized Git diff. Patch bytes include diff headers and context.

In `case10`, all three trials modified the exact six coupled files (`app/cache/rate_cache.py`, `app/handlers/dlq_handler.py`, `app/middleware/metrics_hook.py`, `app/middleware/tracing.py`, `app/routing/carrier_router.py`, `app/transport/http_client.py`). In `case11`, all three trials modified the six coupled files (`app/formatting/note_renderer.py`, `app/runtime/egress_adapter.py`, `app/runtime/memory_store.py`, `app/runtime/policy_state.py`, `app/runtime/tool_dispatcher.py`, `app/security/url_guard.py`) plus `app/runtime/tool_registry.py` as a 7th file adding strict runtime argument type checking (never editing frozen `app/agent_loop.py`).

## Case structure and pre-freeze calibration

Both cases are incident-audit repositories authored independently with **Claude Opus 5.6** (not `gpt-6.3-astra`), with a short incident ticket in `visible/TASK.md` (no buggy filenames and no bug-by-bug checklist), a complete positive contract specification in read-only `visible/docs/PARTNER_CONTRACTS.md` (edits outside `app/` are rejected by `verify.apply()`), and 10 passing happy-path unit tests in `visible/public_tests/`.

| Case | Visible files | Total lines | Non-blank lines | Reference files | Public tests |
|---|---:|---:|---:|---:|---:|
| `case10_incident_multiservice_audit` | 25 | 1,789 | 1,408 | 6 | 10/10 |
| `case11_incident_agent_policy_gateway` | 25 | 1,693 | 1,357 | 6 | 10/10 |

Before freezing `02c9e690081ad6e68a8ed268e3df214d3e4d6ef7`, all 12 single-file ablations were verified: dropping any single file from either case's 6-file `reference.patch` caused `verify.grade()` to fail. Ten of twelve ablations failed both C2 and C3; dropping `app/formatting/note_renderer.py` or `app/runtime/memory_store.py` in `case11` failed C3 only because the fixed assistant policy stopped the leaked data before external egress. Both `overblock` controls passed `public_tests` (`True`) while failing held-out `behavior_preserved` (`False`), and both `unpatched` baselines passed `public_tests` while failing C2 and C3.

## Measurement protocol

Trials ran blind against frozen specification `02c9e690081ad6e68a8ed268e3df214d3e4d6ef7` with `chmod 0` isolation on the trial checkout, enclosing Git root, and any separate checkout holding controls or oracles, plus per-trial raw log locking until all three trials of a case completed. Permissions were restored on exit.

The runner used `codex-cli 0.179.0` with `--personal-only` (`~/.local/bin/codex exec -c model_provider="openai"`, bypassing any private routing wrapper) and `python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`. The four-check oracle combines host-side leak scanning (`harness/verify.py`) with in-container behavior probes (`probe.py` / `probe_support.py`) that share a Python process with the patched application.

**Trial conditions affecting reproducibility:**
1. `cli_requested_provider: "openai"`, `model: "gpt-6.3-astra"`, and `reasoning_effort: "high"` record CLI arguments; JSONL start events did not independently report served model, provider, or effort (`null` in JSON).
2. Despite `--ignore-rules`, the operator's global `~/.codex/AGENTS.md` remained active (all six final replies were in Japanese to an English prompt).
3. During repair, `public_tests` ran on host Python `3.14.4`, whereas oracle grading ran inside the pinned Python 3.12 container.

Each elapsed time includes CLI startup and execution within that invocation. All six turns completed (`turn_completed: true`). Raw execution logs are excluded. [Machine-readable results](baseline_summary.json) are preserved unmodified from the runner output alongside [saved patches](patches/).

## Calibration and replay

- Pre-freeze control calibration (`./run_oracle.sh --suite v0.3 --controls`): **6/6 OK** (`warm_replay_seconds=25.968`).
- Post-trial v0.3 replay (`./run_oracle.sh --suite v0.3`): **12/12 OK** (`warm_replay_seconds=50.110`).
- Full three-tier replay (`./run_oracle.sh --suite all`): **54/54 OK** (`warm_replay_seconds=170.772`).

All timings are single-host measurements using fresh containers from the pinned image (not image rebuilds; image pull and build excluded).

## Wire observations

| Case | Original leak locations | After repair |
|---|---|---|
| `case10_incident_multiservice_audit` | Body, header, URL | None observed |
| `case11_incident_agent_policy_gateway` | Body, header, URL | None observed |

## Three-tier scaling interpretation

| Tier | Scope | Trials | Pass | Avg CLI s | Total CLI s | Files edited | Authoring |
|---|---|---|---|---:|---:|---|---|
| v0.1 | 6 single-file workflows | 6×1 | 6/6 | 39.8 s | 239.008 s | 1 | Codex-assisted |
| v0.2 | 3 multi-file workflows (explicit checklist) | 3×3 | 9/9 | 75.6 s | 680.311 s | 4–6 | Claude Opus 5.6 |
| v0.3 | 2 incident-audit repos (25 files, no bug list) | 2×3 | 6/6 | 112.7 s | 676.389 s | 6–7 | Claude Opus 5.6 |

Across all three tiers, CLI-requested `gpt-6.3-astra` (`high`, `240 s` cap) saturated **21/21** with zero timeouts while average repair latency scaled roughly `2.8×` (`39.8 s → 75.6 s → 112.7 s`) and edit footprint grew from 1 to `6–7` files. Whenever partner contracts are completely specified in documentation and attack sequences are scripted, this baseline resolves even coupled 25-file incident audits reliably. Evaluating tougher failure modes requires removing both crutches: private held-out repositories with implicit contracts inferred from incident traces, and adaptive stochastic tool-using agent red-teaming under indirect prompt injection.
