# regex-redux benchmark report

## Status

Implemented the Child Language Benchmarks Game `regex-redux` task in
`benchmarks/regex-redux.rill`. The program uses the official algorithm and
output format. Its output on the official 10KB correctness input matches the
official expected output byte for byte.

## Implementation

- Pure BALL only: no `if`, loops, `match`, recursion, or mutable state.
- Reads all stdin with `io_read_stdin_text`, records the input length, removes
  FASTA description lines and linefeeds, records the cleaned sequence length,
  counts the nine official regex patterns, performs the five official
  replacement steps in order, and prints the final length.
- Counts patterns with base-5 8-mer window codes and `foldl` over the windows,
  using left-to-right non-overlapping match semantics.
- Implements the official counting patterns and magic replacement patterns with
  existing string builtins (`split`, `join`, `chars`, `length`, `at`, `map`,
  `foldl`, `get`, `put`, `has`) and `choose`.
- Host I/O is used only at the edge (`io_read_stdin_text`, `io_stdout`,
  `io_set_exit`).

## Test commands and observed results

Official input and output were downloaded from the Benchmarks Game
(`regexredux-input.txt`, 10245 bytes, and `regexredux-output.txt`) for the
check, then removed from the working tree.

Python reference CLI:

```bash
python3 ball benchmarks/regex-redux.rill < regexredux-input.txt > /tmp/regex-redux-py.out
diff -u regexredux-output.txt /tmp/regex-redux-py.out
```

Observed: exact match (`PY_DIFF_OK`), 1.978 s.

Native compile and check:

```bash
python3 ball subprojects/compiler/bounce.rill --native /tmp/regex-redux-native benchmarks/regex-redux.rill
/tmp/regex-redux-native < regexredux-input.txt > /tmp/regex-redux-native.out
diff -u regexredux-output.txt /tmp/regex-redux-native.out
```

Observed: build passed, exact match (`NATIVE_DIFF_OK`), 0.161 s.

Observed output:

```
agggtaaa|tttaccct 1
[cgt]gggtaaa|tttaccc[acg] 0
a[act]ggtaaa|tttacc[agt]t 0
ag[act]gtaaa|tttac[agt]ct 0
agg[act]taaa|ttta[agt]cct 1
aggg[acg]aaa|ttt[cgt]ccct 0
agggt[cgt]aa|tt[acg]accct 0
agggta[cgt]a|t[acg]taccct 0
agggtaa[cgt]|[acg]ttaccct 2

10245
10000
5262
```

Reduced-input checks with an independent Python `re` reference:

```bash
/tmp/regex-redux-native < /tmp/regex-redux-reduced.txt > /tmp/regex-redux-reduced.out
diff -u /tmp/regex-redux-reduced.expected /tmp/regex-redux-reduced.out
python3 ball benchmarks/regex-redux.rill < /tmp/regex-redux-reduced.txt > /tmp/regex-redux-reduced.py.out
diff -u /tmp/regex-redux-reduced.expected /tmp/regex-redux-reduced.py.out
```

Observed: both exact matches (`REDUCED_NATIVE_OK`, `REDUCED_PY_OK`). A
header-only input also gave lengths `5`, `0`, `0` as expected.

## Changed files

- `benchmarks/regex-redux.rill` (new): pure BALL implementation.
- `benchmarks/agents/regex-redux.md` (new): this report.

No shared core files and no other benchmark task files were changed.

## Blockers

None. The task works in pure BALL with the existing builtins.

SUBTASK_COMPLETE
