#!/usr/bin/env python3
"""Run all 10 BALL Benchmarks Game entries on performance inputs.

This is the performance runner.  It uses larger reduced inputs than
run_benchmarks.py, because the official performance inputs are too large for
the interpreted native runtime.  Each benchmark process can use all online
CPU threads, and all 10 processes run in parallel.
"""

import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BALL = [sys.executable, str(ROOT / "ball")]
COMPILER = ROOT / "subprojects" / "compiler" / "bounce.rill"
BENCH = ROOT / "benchmarks"
GOVERNOR = BENCH / "threads.rillgov"
MAX_WORKERS = 10


def wrap_lines(text: str, width: int = 60) -> str:
    lines = [text[i:i + width] for i in range(0, len(text), width)]
    return "\n".join(lines) + "\n"


def dna(length: int, alphabet: str) -> str:
    unit = alphabet * ((length + len(alphabet) - 1) // len(alphabet))
    return unit[:length]


def fasta_perf_input(length: int) -> bytes:
    return wrap_lines(">THREE\n" + dna(length, "ACGT")).encode()


def regex_perf_input(length: int) -> bytes:
    return wrap_lines(dna(length, "agggtaaaacgt")).encode()


def revcomp_perf_input(length: int) -> bytes:
    return wrap_lines(">THREE\n" + dna(length, "ACGT")).encode()


PERF_TASKS = [
    {"name": "spectral-norm", "args": ["300"]},
    {"name": "n-body", "args": ["100000"]},
    {"name": "fannkuch-redux", "args": ["8"]},
    {"name": "fasta", "args": ["100000"]},
    {"name": "binary-trees", "args": ["14"]},
    {
        "name": "k-nucleotide",
        "args": [],
        "stdin": fasta_perf_input(100000),
    },
    {"name": "mandelbrot", "args": ["400"]},
    {"name": "pidigits", "args": ["100"]},
    {
        "name": "regex-redux",
        "args": [],
        "stdin": regex_perf_input(100000),
    },
    {
        "name": "reverse-complement",
        "args": [],
        "stdin": revcomp_perf_input(100000),
    },
]


def build_one(td: Path, task: dict) -> tuple[Path | None, str]:
    name = task["name"]
    script = BENCH / f"{name}.rill"
    exe = td / name
    build = subprocess.run(
        BALL + [str(COMPILER), "--native", str(exe), str(script),
                "--governor", str(GOVERNOR)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if build.returncode != 0:
        return None, f"{name}: build FAILED: {build.stderr.strip()}"
    return exe, ""


def run_one(exe: Path, task: dict) -> tuple[str, bool, float, str]:
    name = task["name"]
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            [str(exe)] + task["args"],
            input=task.get("stdin"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        return name, False, time.perf_counter() - start, "run timed out"
    elapsed = time.perf_counter() - start
    if proc.returncode != 0:
        return name, False, elapsed, (
            f"run FAILED: {proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    return name, True, elapsed, ""


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="ball-perf-") as td:
        td = Path(td)
        built = []
        failures = 0
        for task in PERF_TASKS:
            exe, error = build_one(td, task)
            if error:
                print(error, file=sys.stderr)
                failures += 1
            else:
                built.append((exe, task))

        wall_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = [pool.submit(run_one, exe, task) for exe, task in built]
            results = [future.result() for future in futures]
        wall = time.perf_counter() - wall_start

        passed = 0
        total_task_time = 0.0
        for name, ok, elapsed, error in results:
            if ok:
                passed += 1
                total_task_time += elapsed
                print(f"{name}: {elapsed:.3f}s")
            else:
                failures += 1
                print(f"{name}: {error}", file=sys.stderr)

        print(
            f"{passed}/{len(PERF_TASKS)} performance runs completed "
            f"in {wall:.3f}s wall time "
            f"(sum of task times {total_task_time:.3f}s)"
        )
        return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
