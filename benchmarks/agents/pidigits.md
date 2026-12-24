# pidigits

## Status

Implemented `benchmarks/pidigits.rill` in pure BALL with the official
Benchmarks Game spigot algorithm and output format.

Big integers are stored as signed magnitudes with little-endian base-10^9
limbs. The pure core uses `foldl`, `range`, `choose`, `at`, `map`, `take`,
`drop`, and `reverse`; host I/O is used only at the edge for output. The
spigot state is `q, r, t, k, m, x`, with `r` handled as a signed big integer.
Digits are printed 10 to a line, followed by a tab and the running count;
the final short line is padded with spaces.

No shared core files were changed.

## Test commands

```sh
# Python reference
python3 ball benchmarks/pidigits.rill 27

# Native compile
python3 ball subprojects/compiler/bounce.rill --native /tmp/pidigits_native benchmarks/pidigits.rill

# Official N=30 format check, plus N=27, N=100, and N=300 runs
/tmp/pidigits_native 30
/tmp/pidigits_native 27
/tmp/pidigits_native 100
/tmp/pidigits_native 300
```

The N=27 and N=100 outputs were also generated independently with Python
big integers and compared with `cmp`; both matched the BALL native output.
The N=30 output matched the official Benchmarks Game
`pidigits-output.txt` content:

```text
3141592653	:10
5897932384	:20
6264338327	:30
```

N=27 native output:

```text
3141592653	:10
5897932384	:20
6264338   	:27
```

## Timings observed

- Native compile: 3.77 s
- Native N=27: 0.155 s
- Native N=30: 0.186 s
- Native N=100: 1.925 s
- Native N=300: 22.723 s
- Python CLI N=27: 1.994 s

## Blockers

No language or runtime blocker for the official N=27/N=30 correctness input.
N=1000 was not run because the pure-BALL limb operations grow steeply with
digit count; N=300 already takes about 22.7 s on the native runtime, and
N=1000 would be much slower.

SUBTASK_COMPLETE
