# BALL Benchmarks Game entries

These BALL programs follow 10 tasks from The Computer Language Benchmarks
Game: spectral-norm, n-body, fannkuch-redux, fasta, binary-trees,
k-nucleotide, mandelbrot, pidigits, regex-redux, and reverse-complement.
Each uses the official output format and passes its official correctness
check.

Run the correctness checks in parallel with:

```
python3 benchmarks/run_benchmarks.py
```

Run the performance inputs in parallel with:

```
python3 benchmarks/run_perf.py
```

Both runners compile each task to x86-64 machine code with the BALL native
compiler and `threads.rillgov` (`?thread_limit = 0`). They start all 10
benchmark processes at the same time. Each benchmark process can use all
online CPU threads. The performance runner uses larger reduced inputs because
the official performance inputs are too large.

See `PERF-COMPARISON.md` for a comparison with official C/C++ and CPython
versions of these programs.

`par_map` uses pthreads for independent list items. The tasks that use it
are spectral-norm (matrix rows), mandelbrot (image rows), binary-trees
(depth lines), and regex-redux (pattern counts). The Python reference runs
`par_map` serially.

Latest parallel check on this host:

| Task | Check input | Time |
| --- | --- | ---: |
| spectral-norm | N=100 | 0.170 s |
| n-body | N=1000 | 0.113 s |
| fannkuch-redux | N=7 | 1.163 s |
| fasta | N=1000 | 0.063 s |
| binary-trees | N=10 | 0.235 s |
| k-nucleotide | official input | 0.256 s |
| mandelbrot | N=200 | 0.517 s |
| pidigits | N=30 | 0.317 s |
| regex-redux | official input | 0.160 s |
| reverse-complement | official input | 0.009 s |

All 10 entries passed in 1.164 s wall time.

Latest parallel performance run:

| Task | Performance input | Time |
| --- | --- | ---: |
| spectral-norm | N=300 | 0.884 s |
| n-body | N=100000 | 6.473 s |
| fannkuch-redux | N=8 | 12.450 s |
| fasta | N=100000 | 16.616 s |
| binary-trees | N=14 | 3.331 s |
| k-nucleotide | 100000 bases | 4.023 s |
| mandelbrot | N=400 | 3.369 s |
| pidigits | N=100 | 3.286 s |
| regex-redux | 100000 bases | 1.276 s |
| reverse-complement | 100000 bases | 0.606 s |

All 10 performance runs completed in 16.618 s wall time.

When all 10 processes run together with full threading, the host is
oversubscribed. Each task gets a smaller share of CPU time than in an
isolated run.
