# k-nucleotide benchmark report

## Status

Complete. `benchmarks/k-nucleotide.rill` implements the Computer Language
Benchmarks Game k-nucleotide task in pure BALL. It reads FASTA from stdin,
extracts the `>THREE` sequence, and prints the official 1-mer/2-mer frequency
blocks and the five specific 3/4/6/12/18-mer counts. It matches the official
10KB correctness output byte-for-byte under both the Python reference CLI and
the native compiler.

No shared core files were changed. No other benchmark task files were changed.

## Design

- FASTA parsing is a branchless `foldl` over the input lines: it marks the
  `>THREE` header, stops at the next header, and collects only that record's
  lines. The resulting sequence is uppercased.
- 1-mer and 2-mer counts use `foldl` to update a dict with `put`/`get`.
- Sorting uses `sort_by` on `-count * 1000000 + kmer_code`, where `kmer_code`
  encodes each A/C/G/T base in base 4, giving descending count then ascending
  lexicographic key.
- Fixed-length patterns are counted by scanning positions with `foldl` and
  `all`, so no huge 12/18-mer dict is built.
- Percent formatting is done with pure arithmetic (`x - x % 1`) and padding,
  so no math header is needed.
- Only host I/O uses `io_read_stdin_text`, `io_stdout`, and `io_set_exit`.

## Test commands

```sh
# Fetch official sample input/output (10KB input, 5000-base THREE sequence)
python3 ball benchmarks/k-nucleotide.rill < /tmp/knuc_in.txt > /tmp/knuc_got_py.txt
diff -u /tmp/knuc_out.txt /tmp/knuc_got_py.txt

# Native build and run
python3 ball subprojects/compiler/bounce.rill --native /tmp/knuc_native \
  benchmarks/k-nucleotide.rill
/tmp/knuc_native < /tmp/knuc_in.txt > /tmp/knuc_got_native.txt
diff -u /tmp/knuc_out.txt /tmp/knuc_got_native.txt
```

Also checked:

- A synthetic input with a `>ONE` record before `>THREE`, CRLF line endings,
  lowercase bases, and tied frequencies. Both Python and native runs matched
  a Python reference implementation.
- A reduced performance input with 100,000 bases in `>THREE`. Native output
  matched the Python reference.

## Observed output

Official 10KB sample input, byte-identical from Python and native runs:

```
T 31.520
A 29.600
C 19.480
G 19.400

AT 9.922
TT 9.602
TA 9.402
AA 8.402
GA 6.321
TC 6.301
TG 6.201
GT 6.041
CT 5.961
AG 5.841
CA 5.461
AC 5.441
CC 4.041
CG 4.021
GC 3.701
GG 3.341

54	GGT
24	GGTA
4	GGTATT
0	GGTATTTTAATT
0	GGTATTTTAATTTATAGT
```

## Timings (observed on this machine)

| Run | Input | Time |
| --- | --- | ---: |
| Python reference CLI | official 10KB sample | 1.692 s |
| Native compiler binary | official 10KB sample | 0.149 s |
| Native compiler binary | reduced 100,000-base input | 2.720 s |

## Changed files

- `benchmarks/k-nucleotide.rill` (new): the k-nucleotide implementation.
- `benchmarks/agents/k-nucleotide.md` (new): this report.

## Blockers

None. The pure core builtins were sufficient; no shared runtime or language
changes were needed.

SUBTASK_COMPLETE
