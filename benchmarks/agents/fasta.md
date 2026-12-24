# fasta subtask report

## Status

Complete. `benchmarks/fasta.rill` implements the Benchmarks Game `fasta`
task in pure BALL with the official N=1000 input and official FASTA output
format. Its N=1000 output matches the official `fasta-output.txt` byte for
byte (10245 bytes). No shared core files were changed.

## Implementation

- Uses the official algorithm: the ALU repeat sequence, the IUB and Homo
  sapiens cumulative probability tables, and the linear congruential
  generator (`IM=139968`, `IA=3877`, `IC=29573`, seed `42`) continuing from the
  IUB sequence into the Homo sapiens sequence.
- Uses only functional constructs: `foldl`, `range`, `map`, `at`, `reverse`,
  `join`, `length`, `chars`, `str`, `num`, `first`, `max`, and `choose`
  (defined with `at`). I/O is only at the edge through `io_stdout` and
  `io_set_exit`.
- Builds output line by line with a 60-character line width, including the
  partial final lines for the ONE and THREE sequences.

## Test commands and observed results

Official output check with the Python reference CLI:

```
python3 ball benchmarks/fasta.rill 1000 > .fasta-py-tmp.txt
diff -u .official-fasta-tmp.txt .fasta-py-tmp.txt
```

Observed: byte-for-byte match, 0.594 s.

Native compile and official output check:

```
python3 ball subprojects/compiler/bounce.rill --native .fasta-native-tmp benchmarks/fasta.rill
./.fasta-native-tmp 1000 > .fasta-native-out-tmp.txt
diff -u .official-fasta-tmp.txt .fasta-native-out-tmp.txt
```

Observed: byte-for-byte match (10245 bytes), 0.050 s.

Reduced runs:

- Native N=100: 0.008 s, 1095 bytes.
- Native N=10000: 0.472 s, 101745 bytes.
- Python N=100: 0.109 s.

The official performance input N=25000000 was not run. The task only needed
the official N=1000 correctness input, and the native runtime is slow on very
large inputs.

## Changed files

- `benchmarks/fasta.rill` (new): pure BALL fasta implementation.
- `benchmarks/agents/fasta.md` (new): this report.

Temporary test outputs and downloaded reference output were removed. Other
benchmark task files and `benchmarks/run_benchmarks.py` were not changed.

## Blockers

None.

SUBTASK_COMPLETE
