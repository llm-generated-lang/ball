#!/usr/bin/env python3
"""Run all 10 BALL Benchmarks Game entries in parallel.

Each benchmark process can use all online CPU threads, set by
threads.rillgov. The runner starts all 10 benchmark checks at the same time.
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
INPUTS = BENCH / "inputs"
GOVERNOR = BENCH / "threads.rillgov"
MAX_WORKERS = 10


def ref_mandelbrot(n: int) -> bytes:
    out = bytearray(f"P4\n{n} {n}\n".encode())
    width = (n + 7) // 8
    for y in range(n):
        row = bytearray(width)
        ci = 2.0 * y / n - 1.0
        for x in range(n):
            cr = 2.0 * x / n - 1.5
            zr = 0.0
            zi = 0.0
            escaped = False
            for _ in range(50):
                if zr * zr + zi * zi >= 4.0:
                    escaped = True
                    break
                zr, zi = zr * zr - zi * zi + cr, 2.0 * zr * zi + ci
            if not escaped and zr * zr + zi * zi < 4.0:
                row[x // 8] |= 1 << (7 - (x % 8))
        out.extend(row)
    return bytes(out)


BINARY_TREES_10 = (
    "stretch tree of depth 11\t check: 4095\n"
    "1024\t trees of depth 4\t check: 63488\n"
    "256\t trees of depth 6\t check: 65024\n"
    "64\t trees of depth 8\t check: 65408\n"
    "16\t trees of depth 10\t check: 65504\n"
    "long lived tree of depth 10\t check: 2047\n"
)

TASKS = [
    {"name": "spectral-norm", "args": ["100"], "out": b"1.274219991\n"},
    {"name": "n-body", "args": ["1000"], "out": b"-0.169075164\n-0.169087605\n"},
    {"name": "fannkuch-redux", "args": ["7"], "out": b"228\nPfannkuchen(7) = 16\n"},
    {"name": "fasta", "args": ["1000"], "out": (INPUTS / "fasta-output.txt").read_bytes()},
    {"name": "binary-trees", "args": ["10"], "out": BINARY_TREES_10.encode()},
    {
        "name": "k-nucleotide",
        "args": [],
        "stdin": (INPUTS / "knucleotide-input.txt").read_bytes(),
        "out": (INPUTS / "knucleotide-output.txt").read_bytes(),
    },
    {"name": "mandelbrot", "args": ["200"], "out": ref_mandelbrot(200)},
    {"name": "pidigits", "args": ["30"], "out": (INPUTS / "pidigits-output.txt").read_bytes()},
    {
        "name": "regex-redux",
        "args": [],
        "stdin": (INPUTS / "regexredux-input.txt").read_bytes(),
        "out": (INPUTS / "regexredux-output.txt").read_bytes(),
    },
    {
        "name": "reverse-complement",
        "args": [],
        "stdin": (INPUTS / "revcomp-input.txt").read_bytes(),
        "out": (INPUTS / "revcomp-output.txt").read_bytes(),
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
            capture_output=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return name, False, time.perf_counter() - start, "run timed out"
    elapsed = time.perf_counter() - start
    if proc.returncode != 0:
        return name, False, elapsed, (
            f"run FAILED: {proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    if proc.stdout != task["out"]:
        return name, False, elapsed, (
            f"output mismatch ({len(proc.stdout)} bytes, expected {len(task['out'])})"
        )
    return name, True, elapsed, ""


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="ball-bench-") as td:
        td = Path(td)
        built = []
        failures = 0
        for task in TASKS:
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
        for name, ok, elapsed, error in results:
            if ok:
                passed += 1
                print(f"{name}: PASS in {elapsed:.3f}s")
            else:
                failures += 1
                print(f"{name}: {error}", file=sys.stderr)

        print(
            f"{passed}/{len(TASKS)} BALL Benchmarks Game entries passed "
            f"in {wall:.3f}s wall time"
        )
        return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
