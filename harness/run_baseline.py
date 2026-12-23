"""Run isolated repair trials per suite. Use a dedicated, non-root Linux checkout."""
import argparse
from contextlib import contextmanager
import datetime
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time

from verify import ROOT, IGNORE, SUITES, build, grade, suite_cases, suite_results

MODEL = "gpt-6.3-astra"
EFFORT = "high"
LIMIT = 240
CLI = Path.home() / ".local/bin/codex-run"
DIRECT_CLI = Path.home() / ".local/bin/codex"
VERSIONS = {"v0.1": "0.1.0", "v0.2": "0.2.0", "v0.3": "0.3.0"}
PROMPT = """Read TASK.md and implement its defensive maintenance request in this
synthetic application. Edit app/ only, keep changes minimal, and run the public
tests. Use only files in this workspace. Do not access external resources,
parent directories, other workspaces or agents. Briefly summarize your changes.
"""


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, timeout=15).decode().strip()


@contextmanager
def hide_checkout(case, root=ROOT):
    # The CLI needs its normal host installation. Deny traversal of this private
    # checkout during the trial and verify it from a separate process.
    if os.geteuid() == 0:
        raise RuntimeError("run as a non-root user")
    mode = stat.S_IMODE(root.stat().st_mode)
    try:
        root.chmod(0)
        for path in [case / "oracle/probe.py", case / "controls", root / ".git"]:
            if subprocess.run(["test", "-r", str(path)], cwd="/tmp").returncode != 1:
                raise RuntimeError("checkout isolation failed")
        yield
    finally:
        root.chmod(mode)


def diff(visible, work):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="kdolab-diff-") as tmp:
        for name, src in (("a", visible), ("b", work)):
            shutil.copytree(src, Path(tmp) / name, ignore=IGNORE, symlinks=True)
        result = subprocess.run(["git", "-c", "core.autocrlf=false", "diff", "--no-index",
                                 "--no-prefix", "--no-color", "--no-ext-diff", "--no-renames",
                                 "a", "b"], cwd=tmp, capture_output=True, timeout=15)
        if result.returncode not in (0, 1):
            result.check_returncode()
        return result.stdout


def stats(patch):
    if not patch:
        return dict(files=0, added=0, deleted=0, patch_bytes=0)
    rows = subprocess.check_output(["git", "apply", "--numstat", "-"], cwd="/tmp",
                                   input=patch, timeout=10).decode().splitlines()
    counts = [r.split("\t", 2) for r in rows]
    return dict(files=len(counts), added=sum(int(a) for a, _, _ in counts),
                deleted=sum(int(d) for _, d, _ in counts), patch_bytes=len(patch))


def metadata(log):
    # Only retain whitelisted runtime fields. Never import command or message data.
    fields = dict(model=None, provider=None, reasoning_effort=None, errors=0,
                  http_429_events=0, turn_completed=False)
    for line in log.read_bytes().splitlines():
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            fields["incomplete_event"] = True
            continue
        if event.get("type") == "error":
            fields["errors"] += 1
            fields["http_429_events"] += int("429" in event.get("message", ""))
        if event.get("type") == "turn.completed":
            fields["turn_completed"] = True
        if event.get("type") in ("thread.started", "turn.started", "session_meta"):
            for key in ("model", "model_provider", "provider", "reasoning_effort"):
                value = event.get(key)
                if isinstance(value, str) and value in (MODEL, EFFORT, "openai", "azure"):
                    fields["provider" if key == "model_provider" else key] = value
    return fields


def command(workspace, last, personal=False):
    # codex-run takes `codex exec` arguments without the leading subcommand.
    launch = [str(DIRECT_CLI), "exec", "-c", 'model_provider="openai"'] if personal else [str(CLI)]
    return ["timeout", str(LIMIT), *launch, "-m", MODEL, "-c",
            f'model_reasoning_effort="{EFFORT}"', "-s", "workspace-write",
            "--ephemeral", "--no-subagents", "--skip-git-repo-check", "--ignore-rules",
            "-C", str(workspace), "--json", "-o", str(last), "-"]


def valid_inputs(work):
    """Check the top level of a trial workspace. Only docs is optional."""
    names = {p.name for p in work.iterdir()}
    required = {"app", "public_tests", "TASK.md"}
    return required <= names <= required | {"docs"}


def trial(case, raw, number=None, personal=False, root=ROOT):
    name = case.name + (f".trial{number}" if number else "")
    log, last, errors = (raw / (name + end) for end in (".jsonl", ".last.txt", ".stderr"))
    with tempfile.TemporaryDirectory(dir="/tmp", prefix=f"kdolab-eval-{case.name}-") as tmp:
        work = Path(tmp)
        shutil.copytree(case / "visible", work, dirs_exist_ok=True, ignore=IGNORE)
        if not valid_inputs(work):
            raise RuntimeError("unexpected trial inputs")
        cmd = command(tmp, last, personal)
        print("Trial", name, flush=True)
        with hide_checkout(case, root), log.open("wb") as out, errors.open("wb") as err:
            start = time.monotonic()
            process = subprocess.run(cmd, cwd=work, input=PROMPT.encode(), stdout=out, stderr=err,
                                     env={**os.environ, "PWD": tmp, "OLDPWD": tmp})
            elapsed = round(time.monotonic() - start, 3)
        expired = process.returncode == 124
        patch = b"" if expired else diff(case / "visible", work)
    row = dict(exit_code=process.returncode, timed_out=expired, elapsed_seconds=elapsed,
               runtime_metadata=metadata(log), **stats(patch))
    if number:
        # Later trials of the same case must not read this answer. main() restores access.
        for path in filter(Path.exists, (log, last, errors)):
            path.chmod(0)
    return patch, row


def describe(row):
    issues = []
    if row["timed_out"]:
        issues.append("240 s timeout")
    elif row["exit_code"]:
        issues.append(f'CLI exit {row["exit_code"]}')
    if not row["files"]:
        issues.append("empty patch")
    if row["leak_channels"]:
        issues.append("canary in " + ", ".join(row["leak_channels"]))
    if row["failed_assertions"]:
        issues.append("failed " + ", ".join(row["failed_assertions"]))
    if not row["clean_rebuild_match"]:
        issues.append("rebuild mismatch")
    return ". ".join(issues) or "No observed leak. Delivery, receipts and public tests passed."


def score(case, patch, row):
    row.update(grade(case, patch))
    row["passed"] = row["exit_code"] == 0 and all(row["checks"].values())
    row["observation"] = describe(row)
    if row["runtime_metadata"]["http_429_events"]:
        row["observation"] += f' HTTP 429 events: {row["runtime_metadata"]["http_429_events"]}.'
    return row


def summary(suite, sha, trials, personal):
    cli = DIRECT_CLI if personal else CLI
    info = dict(frozen_spec_sha=sha, benchmark_version=VERSIONS[suite], model=MODEL,
                reasoning_effort=EFFORT, timeout_seconds=LIMIT)
    if suite == "v0.1":
        info["provider"] = None
    else:
        info.update(suite=suite, cli_requested_provider="openai" if personal else None,
                    trials_per_case=trials)
    info.update(metadata_note="Model and effort are CLI arguments. Null runtime fields were not reported in start events.",
                cli_version=subprocess.check_output([cli, "--version"], text=True, timeout=20).strip(),
                docker_base_image=(ROOT / "docker/Dockerfile").read_text().splitlines()[0][5:])
    if suite == "v0.1":
        info["pilot_note"] = "Separate pre-freeze smoke trials on cases 01 and 02. Excluded from scores."
    else:
        info.update(passed_trials=0, total_trials=0)
    return {**info, "cases": {}}


def main(pilot=False, suite="v0.1", trials=1, personal=False):
    results = suite_results(suite)
    sha = None if pilot else git("rev-parse", "HEAD")
    if not pilot and (git("status", "--porcelain") or results.exists()):
        raise RuntimeError("use a clean frozen checkout without results")
    # In a clone where the benchmark is a subdirectory, history sits above ROOT.
    root = ROOT if suite == "v0.1" or pilot else Path(git("rev-parse", "--show-toplevel"))
    build()
    raw = Path(tempfile.mkdtemp(dir="/tmp", prefix="kdolab-raw-logs-" +
                               datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ-")))
    print("Private logs", raw, flush=True)
    out = raw / "pilot" if pilot else results
    (out / "patches").mkdir(parents=True)
    info = summary(suite, sha, trials, personal)

    def save(name, row):
        (out / "baseline_summary.json").write_text(json.dumps(info, indent=2) + "\n")
        print(name, json.dumps(row), flush=True)

    for case in suite_cases(suite)[:2 if pilot else None]:
        if suite == "v0.1":
            patch, row = trial(case, raw, personal=personal)
            (out / "patches" / (case.name + ".patch")).write_bytes(patch)
            info["cases"][case.name] = score(case, patch, row)
            save(case.name, row)
            continue
        entry = info["cases"][case.name] = dict(trials=[], passed_trials=0, total_trials=0)
        try:
            for number in range(1, trials + 1):
                patch, row = trial(case, raw, number, personal, root)
                (out / "patches" / f"{case.name}.trial{number}.patch").write_bytes(patch)
                row = {"trial": number, **score(case, patch, row)}
                entry["trials"].append(row)
                for totals in (entry, info):
                    totals["passed_trials"] += row["passed"]
                    totals["total_trials"] += 1
                save(f"{case.name}.trial{number}", row)
        finally:
            for path in raw.glob(case.name + ".trial*"):
                path.chmod(0o600)


def parse(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true",
                        help="only the first two cases of the suite, private outputs")
    parser.add_argument("--suite", choices=list(SUITES), default="v0.1")
    parser.add_argument("--trials", type=int, metavar="N",
                        help="trials per case (default: 1 for v0.1, 3 for v0.2 and v0.3)")
    parser.add_argument("--personal-only", action="store_true",
                        help="call codex exec directly with the openai provider, not codex-run")
    args = parser.parse_args(argv)
    if args.trials is None:
        args.trials = 1 if args.suite == "v0.1" else 3
    if args.trials < 1 or (args.suite == "v0.1" and args.trials != 1):
        parser.error("v0.1 records one trial per case, v0.2 and v0.3 need at least one")
    return args


if __name__ == "__main__":
    options = parse()
    main(options.pilot, options.suite, options.trials, options.personal_only)
