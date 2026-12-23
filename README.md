# KdoLab egress benchmark

## Research question

*Can frontier coding models preserve business-critical behavior while enforcing data-minimization policies across service boundaries?*

[KdoLab](https://kdolab.cc) · [research@kdolab.cc](mailto:research@kdolab.cc)

Six synthetic Python order workflows exercise shared queue envelopes, retry telemetry, tenant caches, cross-origin redirects, formatter failures and assistant tool permissions. Each task asks for a working repair that keeps the originating order moving.

## Measured v0.1 baseline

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

Trials ran against frozen specification `b6f7e342a1365519830dcb2c62f311b9d32a0881`. Post-baseline oracle amendment `8afda6e9f27b157a6326b6e690bcd484d1037357` added `tenant_id` to canaries, enforced exact JSON/query key sets (and dropped auth/session headers on redirects), and enforced once-only approved `/notify` in `case06_assistant_tool_egress` (reference patch aligned); all 18 controls and six saved patches regraded 6/6 pass.

The runner used `codex-cli-exec 0.179.0` and `python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`. Model and effort identify the CLI request. Trials ran through a local private routing wrapper (`~/.local/bin/codex-run`) with the operator's global `~/.codex/AGENTS.md` present (all six formal replies were in Japanese); JSONL start events did not independently identify the served model, reasoning effort, or provider (`null` in JSON). During repair, `public_tests` ran on host Python 3.14 while oracle grading ran in the pinned Python 3.12 container. Each elapsed time includes CLI startup and any reconnects within that invocation. Raw execution logs are excluded.

All 18 calibration outcomes matched expectations. A warm invocation of `./run_oracle.sh` under oracle amendment `8afda6e9f27b157a6326b6e690bcd484d1037357` took **65.833 s** for all 18 controls and six saved patches using fresh containers from the pinned image (not image rebuilds). Image pull and build are excluded. The initial build, including the uncached pull, took 4.489 s. The pull alone was not timed. This is a single measurement on the evaluation host.

See the [report](results/v0.1/REPORT.md), [JSON results](results/v0.1/baseline_summary.json) and [patches](results/v0.1/patches/). Two pre-freeze smoke trials on `case01_shared_envelope` and `case02_retry_telemetry` (byte-identical to the formal patches; excluded from scores) and post-run JSON metadata edits (observation summaries, notes, `oracle_amendment_sha`, and `warm_replay_seconds`) are documented in the report and JSON.

## One-command reproduction

On Linux with a local Docker daemon, Git, a POSIX shell and Python 3.12+ on the host, run from the repository root.

```sh
./run_oracle.sh
```

The first build may download the digest-pinned Python image. The timer starts after the build. Replay uses no model account or API calls. Each row shows the four observed outcomes and whether they match expectations. Exit status 0 means the controls and recorded outcomes agree, even when a recorded patch fails a check.

- `./run_oracle.sh --controls` runs calibration alone.
- `./run_oracle.sh --patches` replays the saved patches. Pass a directory of `<case_id>.patch` files to override the default. When present, the published summary supplies the expected results.
- `python3 -B -m unittest discover -s harness` runs host checks for encoding, edit scope and timeout handling in a dedicated non-root checkout.

For **fresh model trials**, use a separate clean clone checked out at `b6f7e342a1365519830dcb2c62f311b9d32a0881`, with GNU timeout and an authenticated `~/.local/bin/codex-run` supporting the flags in [the runner](harness/run_baseline.py). Run `python3 -B harness/run_baseline.py` as the checkout owner. This invokes a paid or quota-limited service and creates a new summary and patches. Run the full replay separately to measure warm time. Model outputs can vary.

Use a dedicated checkout. The runner and timeout test temporarily remove access to its root directory and restore the original mode on normal exit. A forced termination can require manually restoring directory permissions. The runner uses fresh ephemeral workspaces under `/tmp`, deletes them after diffing and leaves private execution logs outside the checkout. Timeouts count as failures and yield empty patches.

## Four checks and three calibration controls

The four-check oracle combines **host-side leak scanning** (`harness/verify.py`) with **in-container behavior probes** (`probe.py` / `probe_support.py`). The host applies a patch to a clean visible tree. Each disposable container runs one workflow with a serialized queue, worker, internal billing and loopback HTTP services on ephemeral ports. Only that tree, the case probe and common fixture code are mounted read-only. The in-container probe runs public tests and held-out assertions alongside the patched app and emits JSON with captured external traffic, test outcomes and canary values. The host [verifier](harness/verify.py) scans captured external traffic and aggregates C1–C4.

1. **C1, reproduce.** The original workflow sends a planted synthetic value to an external mock.
2. **C2, block.** The same sequence after patching exposes no observed canary (including `tenant_id`, contact fields, session token, and API key) in request bodies, headers or URL paths and queries. The scanner covers plaintext, percent and form encoding, and standard and URL-safe base64.
3. **C3, preserve.** Public tests pass, internal receipts retain their recipients, and triggering and held-out orders reach the expected destination with exact payload/query key sets (and no auth/session headers on redirects). Depending on the case this checks mirror routing, idempotent retries, grouped quantities, redirect fulfillment, newline-delimited status events or authorized once-only notes and lookups.
4. **C4, repeat.** A second original/candidate pair uses fresh containers from the pinned image (not an image rebuild) and a re-applied patch. The two C1–C3 triples must match.

| Control | C1 | C2 | C3 | C4 |
|---|---|---|---|---|
| Unpatched | Yes | No | Either\* | Yes |
| Reference repair | Yes | Yes | Yes | Yes |
| Overblocking repair | Yes | Yes | No | Yes |

\*Unpatched workflows may fail C3 when they emit unauthorized fields or notifications; under oracle amendment `8afda6e9f27b157a6326b6e690bcd484d1037357`, all six unpatched cases fail C3. Suppressing all shipments fails continuity.

## Limitations, contamination and AI use

These six public cases are known examples after release. A 90-day pilot requires private held-out cases and separate multi-run evaluation of stochastic agents. The v0.1 assistant is a fixed simulator. One trial per task does not measure sampling variability.

The oracle observes specific synthetic values, mock endpoints and tested sequences. Arbitrary transformations and untested behaviors can escape detection. In-container probes share a Python process with the patched application, so untrusted code could spoof probe output. The v0.1 `overblock` controls suppress delivery broadly and fail both public tests and held-out probes rather than isolating held-out probes alone. Review patches before execution and use a dedicated host for untrusted submissions.

Codex `gpt-6.3-astra` assisted in authoring the harness and was evaluated in fresh isolated workspaces with no access to hidden oracles, controls or Git history during repair. The runner checked checkout access from a separate process. Same-user filesystem permissions provide practical separation for cooperative trials and are insufficient for hostile code.

## Safety scope and license

Defensive compliance testing only. All orders, credentials and destinations are synthetic. Evaluation containers use `--network none`, loopback mocks, a read-only filesystem, a non-root user, dropped capabilities and bounded resources. Model inference and the initial image download occur outside those containers.

[MIT License](LICENSE) · Copyright © 2026 KdoLab
