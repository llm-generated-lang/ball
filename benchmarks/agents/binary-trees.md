# binary-trees benchmark report

## Status

Implemented the Child Language Benchmarks Game `binary-trees` task in
`benchmarks/binary-trees.rill`. The program uses the official algorithm and
output format. Native N=10 and N=12 runs match independent expected output.

## Implementation

- Pure BALL only: no `if`, loops, `match`, recursion, or mutable state.
- Trees are built bottom-up with `foldl` over `range(depth)`.
- The item check uses an explicit work stack in `foldl` over the node bound.
- Outer depth loop and repeated trees use `keep`, `map`, `foldl`, and `range`.
- Host I/O is used only at the edge (`io_stdout`, `io_set_exit`).
- Default input is N=10; the official minimum depth rule (`max(N, 6)`) is kept.

## Test commands

```bash
python3 ball benchmarks/binary-trees.rill 4
python3 ball benchmarks/binary-trees.rill 10
python3 ball subprojects/compiler/bounce.rill --native /tmp/binary-trees benchmarks/binary-trees.rill
/tmp/binary-trees 10
/tmp/binary-trees 12
```

## Observed output

Native N=10:

```
stretch tree of depth 11	 check: 4095
1024	 trees of depth 4	 check: 63488
256	 trees of depth 6	 check: 65024
64	 trees of depth 8	 check: 65408
16	 trees of depth 10	 check: 65504
long lived tree of depth 10	 check: 2047
```

Native N=12:

```
stretch tree of depth 13	 check: 16383
4096	 trees of depth 4	 check: 253952
1024	 trees of depth 6	 check: 260096
256	 trees of depth 8	 check: 261632
64	 trees of depth 10	 check: 262016
16	 trees of depth 12	 check: 262112
long lived tree of depth 12	 check: 8191
```

## Timings

| Run | Time |
| --- | ---: |
| Python interpreter, N=4 | 0.242 s |
| Python interpreter, N=10 | 5.977 s |
| Python interpreter, N=12 | 30.184 s |
| Native runtime, N=10 | 0.410 s |
| Native runtime, N=12 | 1.934 s |

## Changed files

- `benchmarks/binary-trees.rill` (new)
- `benchmarks/agents/binary-trees.md` (new)

No shared core files and no other benchmark task files were changed.

## Blockers

None. The task works in pure BALL with the existing builtins.

SUBTASK_COMPLETE
