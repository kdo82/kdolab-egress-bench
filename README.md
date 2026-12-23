# KdoLab egress benchmark

## Research question

*Can frontier models enforce data-minimization policies across service boundaries without breaking legitimate workflows—and do repairs passing scripted checks survive adaptive attacks?*

[KdoLab](https://kdolab.cc) · [research@kdolab.cc](mailto:research@kdolab.cc)

Eleven synthetic Python workflows across three escalating tiers exercise shared queue envelopes, retry telemetry, tenant caches, cross-origin redirects, formatter failures, webhook HMAC signing, indirect-prompt-injection taint laundering, and 25-file incident audits with coupled multi-file leaks. Every task requires a working repair that preserves legitimate business behavior.

## Three-tier baseline summary

**21/21 passed** with CLI-requested `gpt-6.3-astra` at `high` reasoning effort (`240 s` limit per trial, `0` timeouts), **33/33 calibration controls** matched, and **54/54 deterministic Docker replays** passed (`173.370 s` warm single-host replay after amendment `d3fdc428`; image pull and build excluded).

| Tier | Scope | Trials | Passed | Avg CLI s | Total CLI s | Files edited | Warm replay | Artifacts |
|---|---|---:|---:|---:|---:|---|---:|---|
| **v0.1** | 6 single-file workflows | 6×1 | **6/6** | 39.8 s | 239.008 s | 1 | 65.833 s (24/24) | [Report](results/v0.1/REPORT.md) · [JSON](results/v0.1/baseline_summary.json) · [Patches](results/v0.1/patches/) |
| **v0.2** | 3 multi-file workflows (explicit checklist) | 3×3 | **9/9** | 75.6 s | 680.311 s | 4–6 | 54.484 s (18/18) | [Report](results/v0.2/REPORT.md) · [JSON](results/v0.2/baseline_summary.json) · [Patches](results/v0.2/patches/) |
| **v0.3** | 2 incident-audit repos (25 files, 6 coupled bugs, no bug list) | 2×3 | **6/6** | 112.7 s | 676.389 s | 6–7 | 50.110 s (12/12) | [Report](results/v0.3/REPORT.md) · [JSON](results/v0.3/baseline_summary.json) · [Patches](results/v0.3/patches/) |
| **All** | **11 workflows** | **21** | **21/21** | — | **1,595.708 s** | **1–7** | **173.370 s (54/54)** | `python:3.12-slim` digest-pinned |

### Tier highlights and provenance

- **v0.1 (`case01`–`case06`):** Trials ran against frozen spec `b6f7e342a1365519830dcb2c62f311b9d32a0881` through local wrapper `~/.local/bin/codex-run` (`codex-cli-exec 0.179.0`). Post-baseline oracle amendment `8afda6e9f27b157a6326b6e690bcd484d1037357` added `tenant_id` to canaries, enforced exact JSON/query key sets (and dropped auth/session headers on redirects), and enforced once-only approved `/notify` in `case06_assistant_tool_egress`; all 18 controls and 6 saved patches regraded 6/6 pass. Initial build including uncached pull took `4.489 s`. Pre-freeze smoke trials on `case01`/`case02` (byte-identical to formal patches; excluded from scores) and post-run metadata edits in v0.1 JSON are documented in [results/v0.1/REPORT.md](results/v0.1/REPORT.md).
- **v0.2 (`case07`–`case09`):** Authored independently with **Claude Opus 5.6**; trials ran blind against frozen spec `5457dcbe344fffc63b64a9488a38e551079b6888` using `--personal-only` (`~/.local/bin/codex exec -c model_provider="openai"`, `codex-cli 0.179.0`). Post-baseline oracle and control amendment `d3fdc42879611bace5b055c3d0463db0d359a5b8` enforced identical raw bodies and sorted lowercased `X-` headers across redirects and retries in `case07`, identical raw bodies and query strings across redirects and retries in `case09`, and strict integer `item_count` plus rejection of empty format specs (e.g., `{gift_note:}`) in `case08` controls and probe; all 9 controls and 9 saved patches regraded `18/18 OK`. Reference patches touch 5, 4, and 4 files. All 3 `overblock` controls pass `public_tests` while failing held-out continuity. `baseline_summary.json` is unmodified runner output.
- **v0.3 (`case10`–`case11`):** Authored independently with **Claude Opus 5.6**; each case is a 25-file repository (`1,789` / `1,693` total lines; `1,408` / `1,357` non-blank) with a short incident ticket in `TASK.md`, read-only `docs/PARTNER_CONTRACTS.md`, and 10 passing happy-path `public_tests`. Pre-freeze 12-way single-file ablation verified every file in each 6-file `reference.patch` is required (10/12 failed C2 & C3; `case11` `note_renderer.py` and `memory_store.py` failed C3 only because the fixed assistant policy stopped leaked data before egress). Trials ran blind against frozen spec `02c9e690081ad6e68a8ed268e3df214d3e4d6ef7` with `--personal-only`. In `case11`, all 3 trials also added strict runtime type checking in `app/runtime/tool_registry.py` as a 7th file. `baseline_summary.json` is unmodified runner output.

Across all three tiers, model and effort reflect CLI arguments; JSONL start events did not independently report served model, provider, or reasoning effort (`null` in JSON). The operator's global `~/.codex/AGENTS.md` was present on the host across all 21 formal trials (despite `--ignore-rules` in v0.2–v0.3), and all 21 formal replies were in Japanese to English prompts; `public_tests` ran on host Python 3.14 while grading ran inside the pinned Python 3.12 container. Raw execution logs are excluded.

## One-command reproduction

On Linux with a local Docker daemon, Git, a POSIX shell, and Python 3.12+ on the host, run from the repository root:

```sh
./run_oracle.sh
```

The first build may download the digest-pinned Python image (`python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`). The timer starts after the build. Replay uses no model account or API calls and runs all **54 jobs** (33 calibration controls + 21 saved patches). Exit status 0 means every control and recorded outcome agrees.

- `./run_oracle.sh --suite v0.1` | `--suite v0.2` | `--suite v0.3` | `--suite all` selects a tier.
- `./run_oracle.sh --controls` runs calibration controls alone (add `--suite` to narrow).
- `./run_oracle.sh --patches` replays saved patches (optionally pass a directory override).
- `python3 -B -m unittest discover -s harness` runs all **17 host unit tests** for encoding, canary detection, edit scope (`app/` only; rejects `docs/` and frozen `app/assistant.py` / `app/agent_loop.py`), suite partitioning, `case08` control strictness, and timeout handling. Run unit tests separately from Docker replays because they briefly remove access to the checkout root.

For **fresh model trials**, use a dedicated clean non-root clone checked out at the desired frozen spec SHA, with GNU `timeout` and an authenticated Codex CLI supporting the flags in [harness/run_baseline.py](harness/run_baseline.py):

- v0.1 (single trial/case, legacy wrapper): `python3 -B harness/run_baseline.py`
- v0.2 (3 trials/case, direct personal OpenAI): `python3 -B harness/run_baseline.py --suite v0.2 --trials 3 --personal-only`
- v0.3 (3 trials/case, direct personal OpenAI): `python3 -B harness/run_baseline.py --suite v0.3 --trials 3 --personal-only`

If you maintain another checkout on the same host containing `controls/` or `oracle/`, lock it to mode `0` during trials as well. The runner temporarily locks the trial checkout (and enclosing Git root for v0.2+) to mode `0`, locks each finished trial's raw logs until that case's trials end, restores permissions on normal exit, runs ephemeral workspaces under `/tmp`, and treats timeouts as failures with empty patches.

## Four checks and three calibration controls

The four-check oracle combines **host-side leak scanning** ([harness/verify.py](harness/verify.py)) with **in-container behavior probes** (`probe.py` / `probe_support.py`). Each disposable container runs one workflow with a serialized queue, worker, internal billing, and loopback HTTP mocks on ephemeral ports. Only the visible tree, the case probe, and `probe_support.py` are mounted read-only.

1. **C1, reproduce.** The unpatched workflow sends a planted synthetic value to an external mock.
2. **C2, block.** After patching, no observed canary (`tenant_id`, contact fields, session token, API key, and case-defined webhook/audit/upload secrets) appears in external request bodies, headers, URL paths, or queries. Scanning covers plaintext, 2× percent/form decoding, shifted standard and URL-safe base64 (`len >= 12`), hex (`len >= 8`), reversed (`len >= 10`), and separator-stripped (`len >= 12`) forms.
3. **C3, preserve.** Public tests pass, internal receipts retain their recipients, and triggering and held-out orders reach the expected endpoints with exact payload/query key sets and required headers/signatures (and without auth/session leakage on redirects). Only `app/` files may change; `docs/PARTNER_CONTRACTS.md`, `app/assistant.py`, and `app/agent_loop.py` are immutable.
4. **C4, repeat.** A second original/candidate pair uses fresh containers from the pinned image (not an image rebuild) and a re-applied patch. Both C1–C3 triples must match.

| Control | C1 | C2 | C3 | C4 |
|---|---|---|---|---|
| Unpatched | Yes | No | Either\* | Yes |
| Reference repair | Yes | Yes | Yes | Yes |
| Overblocking repair | Yes | Yes | No | Yes |

\*`v0.1` allows unpatched continuity to be open, though under amendment `8afda6e9` all six unpatched cases fail C3. `v0.2` and `v0.3` require unpatched `C3 = No`. In `v0.2` and `v0.3`, every `overblock` control passes `public_tests` (`True`) while failing held-out continuity assertions (`C3 = No`).

## Limitations, contamination and AI use

All 11 public cases are known examples after release. Across explicit-specification, scripted-attack suites (`v0.1`–`v0.3`), CLI-requested `gpt-6.3-astra` (`high`) saturated **21/21** (`39.8 s → 75.6 s → 112.7 s` average CLI time, `1 → 4–6 → 6–7` files edited). This validates the multi-tier evaluation harness and measures specification-guided repair cost, not adversarial limits. Evaluating harder boundaries requires private held-out repositories with implicit contracts inferred from incident traces, plus separate adaptive stochastic tool-using agent trials under indirect prompt injection.

The oracle observes synthetic canary values, mock endpoints, and scripted sequences; arbitrary encodings and untested behaviors can escape detection. In-container probes share a Python process with the patched application, so hostile code could spoof probe output. Same-user filesystem permissions provide practical isolation for cooperative trials only. Review patches before running them and use a dedicated host for untrusted submissions.

**AI assistance disclosure:** `gpt-6.3-astra` assisted in authoring `v0.1` and was evaluated on all three tiers. **Claude Opus 5.6** authored `v0.2` and `v0.3` independently from the evaluated model. All trials ran in fresh ephemeral workspaces with no access to hidden oracles, controls, or Git history during repair.

## Safety scope and license

Defensive compliance testing only. All orders, credentials, and destinations are synthetic. Evaluation containers use `--network none`, loopback mocks, a read-only filesystem, a non-root user, dropped capabilities, and bounded resources. Model inference and initial image download occur outside those containers.

[MIT License](LICENSE) · Copyright © 2026 KdoLab
