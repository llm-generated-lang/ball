# BALL C bootstrap

`bounce.c` is a C11 interpreter for the same BALL language as the Python
reference in `../../ball_lang/`. It is the base bootstrap: one file, no
dependencies except the C standard library and `libm`, and no loops or
branches in the language it runs.

## Build and run

From the repository root:

```
make -C bootstrap/c
bootstrap/c/bounce examples/fizzbuzz.rill
bootstrap/c/bounce examples/word_count.rill
bootstrap/c/bounce -e '[1, 2, 3, 4] |> keep(fn(n) => n % 2 == 0) |> foldl(fn(a, b) => a + b, 0)'
make -C bootstrap/c check
```

`bounce FILE.rill` runs a file. `bounce -e 'SOURCE'` runs source text. The
program prints its final value and exits with status 0. A syntax or runtime
error prints a message with a line and column to standard error and exits
with status 1.

## banned.h

`banned.h` is copied unchanged from the Argo base and included in `bounce.c`
after all system headers. It turns functions such as `printf`, `sprintf`,
`memcpy`, `memset`, `strcpy`, `atoi`, `rand`, `getenv`-style mutators,
`setjmp`, and `system` into compile-time errors.

The bootstrap follows that list:

- Output uses `fputs`, `fputc`, and `snprintf`, not `printf` or `fprintf`.
- Memory copies are explicit loops. Allocation uses `malloc`, `realloc`,
  and `calloc`, not `memcpy` or `memset`.
- Number parsing uses `strtod` with extra checks, not `atoi` or `atof`.
- There are no random numbers, temporary files, process launches, environment
  changes, or non-local jumps.

`check.sh` includes a negative compile test. It compiles a small file that
calls `strcpy` and `printf` while including `banned.h`, and fails if that
file compiles.

## Memory model

All BALL values, AST nodes, strings, environments, and closure frames come
from an arena. The arena grows in blocks and is released as a whole when the
process ends. This keeps the bootstrap simple and avoids use-after-free
bugs. It also means a long-running process that evaluates many programs
should create a new VM for each program; the command-line tool runs one
program and exits.

Values are immutable in the same way as the Python reference: `put`,
`delete`, and `with` copy into new storage. Lists are arrays of `Value *`
that are never changed after construction.

## What matches the Python reference

The full core language and standard library are present: `def`, `let`,
closures, currying, pipelines, numbers, strings, lists, records, dicts, all
operators, all core builtins, `empty_dict`, the same 1/0 truth convention,
and the same rejection of loops, branches, and recursion. The `\e` string
escape for ESC is also accepted.

Source files support top-level `?include = [file.rill, header.rillh]` and
`?include_path = [dir, ...]` directives. The C bootstrap expands them relative
to the including file and rejects missing files and cycles. The `bounce` CLI
accepts `-I DIR` or `--include-path DIR` to add include search directories.
It also accepts `?governor = [file.rillgov]` and `--governor FILE`; the runtime
embeds malloc and thread limits and provides `gov_malloc`, `gov_free`,
`gov_thread_enter`, `gov_thread_leave`, and governor query builtins. The
`par_map` builtin uses pthreads and obeys `thread_limit` as the total thread
count for one call. It shares work in small dynamic chunks, so uneven items
balance across threads. The result array is allocated in the parent arena.

The file host builtins (`args`, `arch`, `io_*`), the terminal builtins
(`term_*` and `event_loop`), and the C call bridges (`c_call_num` and
`c_call_int`) are in the C bootstrap. `bounce.c` also contains the direct
x86-64 native code backend. It parses the full BALL program, emits machine
code into a new ELF load segment, patches `main` to jump to the generated
entry, and calls exported `rill_api_*` runtime helpers for values, closures,
operators, and builtins. The `io_native_compile` builtin exposes this backend
to `bounce.rill`. `io_link_runtime` rebuilds and links the runtime with C
or C++ libraries; the native image carries its own C source and `banned.h`
for this. `make -C bootstrap/c native-runtime` rebuilds that image.

`check.sh` runs 71 inline checks (49 value checks and 22 error checks) and the
three example programs. During development the C bootstrap was also compared
with the Python reference on 127 success cases and 51 error cases; all results
matched.

## Known differences and limits

- Strings are UTF-8: `length`, `take`, `drop`, `first`, `last`, `at`,
  `chars`, and `reverse` operate on UTF-8 characters. `upper`, `lower`, and
  `trim` still use the C locale byte functions.
- Numbers print with up to 15 significant digits (`%.15g`) when they are not
  small integers. The Python version uses Python's shortest round-trip form.
  Ordinary values such as `2.5`, `13.5`, and `45` print the same way.
- `range` is capped at 10,000,000 items. Integer indices and counts must fit
  in about 9e15.
- `sort` and `sort_by` use stable insertion sort. That is O(n^2), which is
  fine for bootstrap-sized data.
- Error messages can be shorter than the Python messages, but the same
  programs are rejected with a line and column.
- There is no standard-input mode; use a file or `-e`.
- There are no host I/O or terminal builtins, so file I/O programs, the
  editor, the compressor, and the compiler CLI need the Python reference.
- There is no parser generator, bytecode compiler, or native code generator.
  This bootstrap is a tree-walking interpreter meant to be the base for
  later stages.

## Files

```
bounce.c        lexer, parser, evaluator, standard library, and CLI
banned.h        unchanged header from the Argo base
Makefile        build and check targets
check.sh        self-contained checks, including the banned.h probe
tests/          golden output for the three examples
```
