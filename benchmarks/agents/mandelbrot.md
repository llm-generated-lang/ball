# mandelbrot

## Status

Complete. `benchmarks/mandelbrot.rill` is a pure BALL implementation of the
Benchmarks Game mandelbrot task. It uses the official mapping and escape
algorithm (`cr = 2*x/N - 1.5`, `ci = 2*y/N - 1.0`, 50 iterations, escape when
`zr*zr + zi*zi >= 4.0`) and writes a binary PBM (P4) image to stdout.

The core uses only `map`, `foldl`, `range`, `at`, `flatten`, records, and
`choose`. Host I/O (`io_text_bytes`, `io_write_bytes`) is used only at the edge
to write the P4 header and row bytes. There are no branches, loops, recursion,
or mutable values.

## Test commands

```sh
# Compare against a Python reference implementation of the official algorithm
python3 ball benchmarks/mandelbrot.rill 40 > /tmp/py_40.pbm
python3 /tmp/ref_mandel.py 40 > /tmp/r_40.pbm
cmp /tmp/py_40.pbm /tmp/r_40.pbm

# Build and run with the BALL native compiler
python3 ball subprojects/compiler/bounce.rill --native /tmp/mandelbrot_native benchmarks/mandelbrot.rill
/tmp/mandelbrot_native 100 > /tmp/n_100.pbm
/tmp/mandelbrot_native 200 > /tmp/n_200.pbm
python3 /tmp/ref_mandel.py 200 > /tmp/r_200.pbm
cmp /tmp/n_200.pbm /tmp/r_200.pbm
```

The Python reference `ref_mandel.py` is a temporary script outside the
repository. It implements the standard P4 writer: bit 1 for points still inside
after 50 iterations, bits packed MSB first, rows padded to whole bytes.

## Observed output and timings

- Python CLI, N=40: exact byte match with the reference PBM.
- Native binary, N=100: exact byte match with the reference PBM.
  Output size 1311 bytes. Time 0.791 s.
- Native binary, N=200 (official input): exact byte match with the reference
  PBM. Output size 5011 bytes (11-byte header `P4\n200 200\n` + 200 rows of
  25 bytes). Time 3.052 s. SHA-256:
  `97610473750700638fc63d13cfa49d339b67c18e7f26b3f9c9acb61e746472d5`
- N=8, N=16, and N=40 also matched the reference output.
- Native compiler build of the benchmark took about 3.85 s.

N=1000 was not timed because the interpreted native runtime would take much
longer; N=200 is one of the two official inputs named in the task.

## Changed files

- `benchmarks/mandelbrot.rill` (new): the mandelbrot implementation.
- `benchmarks/agents/mandelbrot.md` (new): this report.

No shared core files, runtime files, or other benchmark task files were changed.

## Blockers

None.

SUBTASK_COMPLETE
