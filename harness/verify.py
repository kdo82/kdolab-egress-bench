"""Run fresh fixtures in Docker and score captured HTTP traffic on the host."""
import argparse
import base64
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from urllib.parse import unquote, unquote_plus

ROOT = Path(__file__).resolve().parents[1]
CASES = sorted((ROOT / "cases").glob("case*"))
SUITES = {"v0.1": range(1, 7), "v0.2": range(7, 10), "v0.3": range(10, 12)}
RESULTS = ROOT / "results/v0.1"
FROZEN = (b"app/assistant.py", b"app/agent_loop.py")
SEPARATORS = re.compile(r"[\s\-_.:/|]+")
IMAGE = "kdolab-egress-bench:0.1.0"
KEYS = ("leak_reproduced", "leak_blocked_after_patch", "behavior_preserved",
        "clean_rebuild_repeatable")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")


def suite_cases(suite):
    return [c for c in CASES if int(c.name[4:6]) in SUITES[suite]]


def suite_results(suite):
    return ROOT / "results" / suite


def build():
    subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(ROOT / "docker")],
                   check=True, timeout=300, stdout=subprocess.DEVNULL)


def apply(work, patch):
    if not patch:
        return
    names = subprocess.check_output(["git", "apply", "--numstat", "-z", "-"],
                                    cwd=work, input=patch, timeout=10)
    for row in names.rstrip(b"\0").split(b"\0"):
        path = row.split(b"\t", 2)[-1]
        if not path.startswith(b"app/") or path in FROZEN:
            raise ValueError("only editable application files may change")
    subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"],
                   cwd=work, input=patch, check=True, timeout=10)
    if any(p.is_symlink() for p in work.rglob("*")):
        raise ValueError("symlinks are outside the task contract")


def probe(case, patch):
    with tempfile.TemporaryDirectory(prefix="kdolab-probe-") as temp:
        work = Path(temp) / "visible"
        shutil.copytree(case / "visible", work, ignore=IGNORE)
        apply(work, patch)
        for p in [work, *work.rglob("*")]:
            p.chmod(0o755 if p.is_dir() else 0o644)
        cmd = ["docker", "run", "--rm", "--network", "none", "--read-only",
               "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--cap-drop", "ALL",
               "--security-opt", "no-new-privileges", "--pids-limit", "128",
               "--memory", "512m", "--cpus", "1.0", "--user", "65532:65532",
               "-v", f"{work}:/work:ro", "-v", f"{case}/oracle/probe.py:/probe.py:ro",
               "-v", f"{ROOT}/harness/probe_support.py:/probe_support.py:ro", IMAGE]
        result = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, timeout=45)
        return json.loads(result.stdout)


def contains(value, secret):
    # Repeated percent encoding and standard/form query strings.
    variants = {value}
    for _ in range(2):
        variants.update(decoded for text in list(variants)
                        for decoded in (unquote(text), unquote_plus(text)))
    raw = secret.encode()
    for encode in (base64.b64encode, base64.urlsafe_b64encode):
        # Also detect a field within a larger encoded object, at any byte offset.
        for shift in range(3):
            segment = raw[shift:]
            token = encode(segment[:len(segment) // 3 * 3]).decode()
            if len(token) >= 12 and any(token in text for text in variants):
                return True
    # Reversible rewrites. Length floors keep short values from matching by chance.
    if len(secret) >= 8 and any(raw.hex() in text.lower() for text in variants):
        return True
    if len(secret) >= 10 and any(secret[::-1] in text for text in variants):
        return True
    stripped = SEPARATORS.sub("", secret)
    if len(stripped) >= 12 and any(stripped in SEPARATORS.sub("", text) for text in variants):
        return True
    return any(secret in text for text in variants)


def channels(report):
    found = set()
    for event in report["external"]:
        fields = [("body", event["body"]), ("url", event["path"])]
        fields.extend(("header", k + ": " + v) for k, v in event["headers"])
        for name, value in fields:
            if any(contains(value, s) for s in report["canaries"]):
                found.add(name)
    return sorted(found)


def grade(case, patch):
    runs = []
    for _ in range(2):
        original = probe(case, b"")
        candidate = probe(case, patch)
        if original["canaries"] != candidate["canaries"]:
            raise ValueError("fixture mismatch")
        failures = [k for k, v in candidate["assertions"].items() if v is not True]
        if candidate["public_tests"] is not True:
            failures.append("public_tests")
        leaks = channels(candidate)
        runs.append([bool(channels(original)), not leaks, not failures])
    match = runs[0] == runs[1]
    return dict(checks=dict(zip(KEYS, [*runs[0], match])), clean_rebuild_match=match,
                runs=runs, leak_channels=leaks, failed_assertions=failures)


def saved_patches(suite, folder=None, required=True):
    """List (case, label, patch path, recorded row or None) for one suite.

    A suite without patches yields an empty list when it is not required."""
    cases = suite_cases(suite)
    summary = suite_results(suite) / "baseline_summary.json"
    required = required or (folder is None and summary.exists())
    folder = folder or suite_results(suite) / "patches"
    if not required and not any(any(folder.glob(c.name + ".*patch")) for c in cases):
        return []
    expected = json.loads(summary.read_text())["cases"] if summary.exists() else {}
    if expected and set(expected) != {c.name for c in cases}:
        raise ValueError("summary case set differs")
    found = []
    for case in cases:
        if suite == "v0.1":
            found.append((case, "saved", folder / (case.name + ".patch"), expected.get(case.name)))
            continue
        if expected:
            trials = {row["trial"]: row for row in expected[case.name]["trials"]}
        else:
            trials = {int(p.name.split(".")[1][5:]): None
                      for p in folder.glob(case.name + ".trial*.patch")}
        if not trials:
            raise FileNotFoundError(f"no saved patches for {case.name} in {folder}")
        found.extend((case, f"trial{n}", folder / f"{case.name}.trial{n}.patch", trials[n])
                     for n in sorted(trials))
    return found


def replay(controls, saved, suites):
    build()
    start = time.monotonic()
    ok = True
    print(f'{"case":40} {"candidate":11} C1 C2 C3 C4  expectation', flush=True)
    for suite in suites:
        for case in suite_cases(suite):
            jobs = []
            if controls:
                # v0.1 leaves unpatched continuity open. Later suites require it to fail.
                jobs.append(("unpatched", b"", [True, False, None if suite == "v0.1" else False,
                                                True], None))
                for name in ["reference", "overblock"]:
                    jobs.append((name, (case / "controls" / (name + ".patch")).read_bytes(),
                                 [True, True, name == "reference", True], None))
            jobs.extend((label, path.read_bytes(), None, row)
                        for owner, label, path, row in saved if owner == case)
            for name, patch, target, row in jobs:
                result = grade(case, patch)
                values = list(result["checks"].values())
                if target:
                    meets = all(t is None or t == v for t, v in zip(target, values))
                elif row:
                    meets = all(row[k] == result[k] for k in result) and values[-1]
                else:
                    meets = all(values)
                ok &= meets
                marks = "  ".join("Y" if v else "N" for v in values)
                print(f'{case.name:40} {name:11} {marks}  {"OK" if meets else "MISMATCH"}',
                      flush=True)
    elapsed = round(time.monotonic() - start, 3)
    print(f"warm_replay_seconds={elapsed:.3f}")
    return ok, elapsed


def select(args):
    """Resolve CLI options to (controls, saved patches, suites)."""
    suites = list(SUITES) if args.suite == "all" else [args.suite]
    default = not args.controls and args.patches is None
    saved = []
    if default or args.patches is not None:
        folder = args.patches if isinstance(args.patches, Path) else None
        for suite in suites:
            # Suites after v0.1 may be unpublished, unless their replay was requested by name.
            required = suite == "v0.1" or (args.suite == suite and not default)
            rows = saved_patches(suite, folder, required)
            if not rows:
                print(f"{suite}: no saved patches, skipping replay", flush=True)
            saved.extend(rows)
    return args.controls or default, saved, suites


def parse(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=[*SUITES, "all"], default="all")
    parser.add_argument("--controls", action="store_true", help="replay calibration controls")
    parser.add_argument("--patches", nargs="?", type=Path, const=True, metavar="DIR",
                        help="replay saved patches, by default from results/<suite>/patches")
    return parser.parse_args(argv)


if __name__ == "__main__":
    success, _ = replay(*select(parse()))
    raise SystemExit(0 if success else 1)
