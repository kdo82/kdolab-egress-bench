"""Run fresh fixtures in Docker and score captured HTTP traffic on the host."""
import argparse
import base64
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.parse import unquote, unquote_plus

ROOT = Path(__file__).resolve().parents[1]
CASES = sorted((ROOT / "cases").glob("case*"))
RESULTS = ROOT / "results/v0.1"
IMAGE = "kdolab-egress-bench:0.1.0"
KEYS = ("leak_reproduced", "leak_blocked_after_patch", "behavior_preserved",
        "clean_rebuild_repeatable")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")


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
        if not path.startswith(b"app/") or path == b"app/assistant.py":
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


def replay(controls, patches):
    expected = {}
    summary = RESULTS / "baseline_summary.json"
    if patches and summary.exists():
        expected = json.loads(summary.read_text())["cases"]
        if set(expected) != {c.name for c in CASES}:
            raise ValueError("summary case set differs")
    build()
    start = time.monotonic()
    ok = True
    print(f'{"case":36} {"candidate":11} C1 C2 C3 C4  expectation', flush=True)
    for case in CASES:
        jobs = []
        if controls:
            jobs.append(("unpatched", b"", [True, False, None, True]))
            for name in ["reference", "overblock"]:
                jobs.append((name, (case / "controls" / (name + ".patch")).read_bytes(),
                             [True, True, name == "reference", True]))
        if patches:
            jobs.append(("saved", (patches / (case.name + ".patch")).read_bytes(), None))
        for name, patch, target in jobs:
            result = grade(case, patch)
            values = list(result["checks"].values())
            if target:
                meets = all(t is None or t == v for t, v in zip(target, values))
            elif expected:
                row = expected[case.name]
                meets = all(row[k] == result[k] for k in result) and values[-1]
            else:
                meets = all(values)
            ok &= meets
            marks = "  ".join("Y" if v else "N" for v in values)
            print(f'{case.name:36} {name:11} {marks}  {"OK" if meets else "MISMATCH"}',
                  flush=True)
    elapsed = round(time.monotonic() - start, 3)
    print(f"warm_replay_seconds={elapsed:.3f}")
    return ok, elapsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true")
    parser.add_argument("--patches", nargs="?", type=Path, const=RESULTS / "patches")
    args = parser.parse_args()
    if not args.controls and args.patches is None:
        args.controls, args.patches = True, RESULTS / "patches"
    success, _ = replay(args.controls, args.patches)
    raise SystemExit(0 if success else 1)
