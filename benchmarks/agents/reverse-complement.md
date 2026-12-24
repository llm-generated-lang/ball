# reverse-complement subtask report

## Status

Complete. Added `benchmarks/reverse-complement.rill`. The program reads FASTA
text from stdin, preserves header lines and record order, uppercases and
reverse-complements each sequence with the official IUPAC complement table,
wraps sequence lines at 60 characters, and writes the result to stdout. The
core transformation uses only pure BALL (`foldl`, `map`, `range`, `choose`,
`at`, `get`, string/list builtins). Host I/O is only at the edge
(`io_read_stdin_text` and `io_stdout`).

## Test commands

Official correctness input and output downloaded into scratch space:

```
mkdir -p benchmarks/.agent-work/reverse-complement
curl -fsSL -o benchmarks/.agent-work/reverse-complement/revcomp-input.txt \
  https://benchmarksgame-team.pages.debian.net/benchmarksgame/download/revcomp-input.txt
curl -fsSL -o benchmarks/.agent-work/reverse-complement/revcomp-output.txt \
  https://benchmarksgame-team.pages.debian.net/benchmarksgame/download/revcomp-output.txt
```

Python reference check:

```
python3 ball benchmarks/reverse-complement.rill \
  < benchmarks/.agent-work/reverse-complement/revcomp-input.txt \
  > benchmarks/.agent-work/reverse-complement/got-py.txt
diff -u benchmarks/.agent-work/reverse-complement/revcomp-output.txt \
  benchmarks/.agent-work/reverse-complement/got-py.txt
```

Native compiler check and timing:

```
python3 ball subprojects/compiler/bounce.rill --native \
  benchmarks/.agent-work/reverse-complement/revcomp-native \
  benchmarks/reverse-complement.rill
benchmarks/.agent-work/reverse-complement/revcomp-native \
  < benchmarks/.agent-work/reverse-complement/revcomp-input.txt \
  > benchmarks/.agent-work/reverse-complement/got-native.txt
diff -u benchmarks/.agent-work/reverse-complement/revcomp-output.txt \
  benchmarks/.agent-work/reverse-complement/got-native.txt
```

## Observed output and timings

- Official input size: 10,245 bytes (headers `ONE`, `TWO`, `THREE`; mixed
  uppercase and lowercase DNA/IUPAC characters).
- Python reference: exit 0, elapsed 0.081 s, diff MATCH.
- Native compile: exit 0, elapsed 3.772 s.
- Native run: exit 0, elapsed 0.008 s, diff MATCH.
- Output is byte-for-byte identical to the official `revcomp-output.txt`.
  Lowercase input letters are output as uppercase complements, matching the
  official expected output.

## Changed files

- Added `benchmarks/reverse-complement.rill` (the benchmark entry).
- Added `benchmarks/agents/reverse-complement.md` (this report).

No shared core files (`ball_lang/*`, C bootstrap, compiler, other benchmark
task files) were changed.

## Notes / blockers

No blockers. One language limit: BALL has no streaming line-reader builtin, so
the program reads all of stdin with `io_read_stdin_text(1)` and parses lines
with `split("\n", text)`. The pure parsing and reverse-complement logic still
follows the task algorithm and output format.

SUBTASK_COMPLETE
