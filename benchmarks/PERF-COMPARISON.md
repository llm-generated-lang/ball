# Performance comparison with similar programs

This comparison uses the same reduced performance inputs as
`benchmarks/run_perf.py`. Each task ran alone and was pinned to 2 CPUs.

- BALL: native compiler, measured with `?thread_limit = 2` (the current
  `threads.rillgov` allows all online CPU threads).
- C: official Benchmarks Game GCC programs, compiled with
  `gcc -O3 -march=native`. OpenMP tasks used `OMP_NUM_THREADS=2`.
- CPython: official Benchmarks Game Python 3 programs. Most are
  single-process. `regex-redux-python3-1` uses its own `multiprocessing.Pool`.
- Java, Go, Rust, Node.js, Perl, and Lua: official Benchmarks Game programs
  from `benchmarksgame-master.zip` (2025-03-07). Go, Rust, and OpenMP
  programs were limited to 2 workers. Java used
  `-XX:ActiveProcessorCount=2`.
- The fastest listed variant for each language was tried first. If a variant
  needed a missing library, the next variant was tried. `-` means no variant
  could run because a module or crate was not installed.
- Times include process start. Very small times are noisy.

Host: AMD Ryzen 9 5900X, 24 hardware threads. Date: 2026-12-23.

| Task | BALL 2 threads | C | CPython 3 | Java | Go | Rust | Node.js | Perl | Lua |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| spectral-norm | 0.689 s | 0.004 s | 0.727 s | 0.146 s | 0.013 s | 0.020 s | 0.476 s | 0.391 s | 0.260 s |
| n-body | 4.637 s | 0.007 s | 0.740 s | 0.086 s | 0.016 s | 0.133 s | 0.062 s | 0.679 s | 0.330 s |
| fannkuch-redux | 9.571 s | 0.002 s | 0.115 s | 0.104 s | 0.006 s | 0.005 s | 0.414 s | 0.061 s | 0.024 s |
| fasta | 14.100 s | 0.010 s | 0.677 s | 0.245 s | 0.022 s | 0.014 s | 0.174 s | 0.216 s | 0.088 s |
| binary-trees | 3.925 s | 0.033 s | 0.451 s | 0.141 s | 0.121 s | - | 0.178 s | 1.062 s | 0.501 s |
| k-nucleotide | 2.234 s | 0.004 s | 0.208 s | 0.230 s | 0.011 s | 0.034 s | 0.126 s | 0.173 s | 0.075 s |
| mandelbrot | 4.917 s | 0.002 s | 0.966 s | 0.151 s | 0.012 s | 0.008 s | 0.293 s | 0.516 s | 0.118 s |
| pidigits | 1.505 s | 0.002 s | 0.018 s | 0.097 s | 0.005 s | 0.003 s | 0.042 s | - | - |
| regex-redux | 0.666 s | 0.003 s | 0.206 s | 0.183 s | 0.068 s | - | 0.058 s | 0.049 s | - |
| reverse-complement | 0.222 s | 0.002 s | 0.019 s | 0.033 s | 0.003 s | - | 0.035 s | 0.003 s | 0.003 s |

BALL matches CPython on spectral-norm and is slower on the other tasks.
C is faster than BALL on every task. The fastest time for each task is from C.

## Sources

Selected sources were checked against `benchmarksgame-master.zip`
(2025-03-07): all 20 C and CPython files match it exactly. Other languages
were extracted directly from the same archive.

C pages:

- `spectralnorm-gcc-6`, `nbody-gcc-5`, `fannkuchredux-gcc-5`,
  `fasta-gcc-5`, `binarytrees-gcc-5`, `knucleotide-gcc-1` (with `khash.h`),
  `mandelbrot-gcc-6`, `pidigits-gcc-2` (with GMP), `regexredux-gcc-5`
  (with PCRE2), `revcomp-gcc-7`.

Python 3 pages:

- `spectralnorm-python3-8`, `nbody-python3-8`, `fannkuchredux-python3-8`,
  `fasta-python3-8`, `binarytrees-python3-2`, `knucleotide-python3-8`,
  `mandelbrot-python3-8`, `pidigits-python3-4`, `regexredux-python3-1`,
  `revcomp-python3-4`.
