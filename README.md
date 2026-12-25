# BALL

BALL is a small functional programming language with **no loops** and **no
branches**. A program is a list of immutable `def`s followed by one
expression. There is no `if`, no `for`, no `while`, no `match`, no `return`,
and no mutable variable.

```
def copies = fn(text, count) =>
  join("", map(fn(ignored) => text, range(count)))

def word = fn(n) =>
  let fizz = n % 3 == 0 in
  let buzz = n % 5 == 0 in
  let plain = 1 - min(1, fizz + buzz) in
  copies("Fizz", fizz) ++ copies("Buzz", buzz) ++ copies(str(n), plain)

range(100) |> map(fn(i) => word(i + 1)) |> join("\n")
```

That is `examples/fizzbuzz.rill`. It prints FizzBuzz for 1 to 100 with no
conditional and no loop.

## Motivation

BALL is a test bed for assessing large language models (LLMs) in constrained
environments. It has no loops and no branches on purpose. A model cannot copy
the usual control-flow patterns. It must use new skills: bulk list
operations, 1/0 indicators, and gated host effects. The small core makes
those choices easy to inspect and compare.

This experiment is part of the [llm-generated-lang research
record](https://github.com/llm-generated-lang): methodology, per-model
results, and how to participate.

## Run it

BALL needs Python 3.10 or newer and no extra packages.

```
python3 ball examples/hello_world.rill
python3 ball examples/fizzbuzz.rill
python3 ball examples/word_count.rill
python3 ball examples/sales.rill
python3 ball -e '[1, 2, 3, 4] |> keep(fn(n) => n % 2 == 0) |> foldl(fn(a, b) => a + b, 0)'
echo '6 * 7' | python3 ball
python3 -m unittest discover -s tests -v
```

`./ball` also works on Unix-like systems because the script is executable.

### Subprojects

Three subgoals have first working slices, and all are written in BALL. The
compiler is called **bounce**, the editor is called **Rill**, and the
compressor is called **Packer**. The build tool **ball-build** is also a BALL
subproject. Each is a separate repository under the
[`llm-generated-lang`](https://github.com/orgs/llm-generated-lang) org and is
linked here as a git submodule at the same path:

- [bounce](https://github.com/llm-generated-lang/bounce): compiler at `subprojects/compiler`
- [Rill](https://github.com/llm-generated-lang/rill): editor at `subprojects/editor`
- [Packer](https://github.com/llm-generated-lang/packer): compressor at `subprojects/compressor`
- [ball-build](https://github.com/llm-generated-lang/ball-build): build tool at `subprojects/build`

Clone with submodules to get them:

```
git clone --recurse-submodules https://github.com/llm-generated-lang/ball
```

If you already cloned without submodules, run
`git submodule update --init --recursive`. Source files keep the `.rill`
extension because Rill edits them. See `SUBGOALS.md` for what each slice
covers and what comes next. They run through the BALL CLI and use the host
builtins for arguments, files, bytes, and the terminal.

```
# In-language compiler: compile and run arithmetic BALL expressions in BALL
python3 ball subprojects/compiler/bounce.rill '1 + 2 * (3 - 5)'
python3 ball subprojects/compiler/bounce.rill --native prog '1 + 2 * (3 - 5)'

# Link a native program with a C library through a BALL header
python3 ball subprojects/compiler/bounce.rill --native prog \
  --header subprojects/compiler/headers/math.rillh prog.rill

# Translate a simple C header to a BALL header
python3 ball subprojects/compiler/rillh.rill --link m math.h math.rillh

# Full-screen terminal editor for code, config, and notes
python3 ball subprojects/editor/rill.rill notes.rill

# Simple byte run-length compressor and decompressor
python3 ball subprojects/compressor/packer.rill compress notes.txt
python3 ball subprojects/compressor/packer.rill decompress notes.txt.rlp notes.restored.txt
```

The compiler, editor, compressor, and build tool sources live under `subprojects/`.
The Python code in `ball_lang/host.py` only supplies the terminal and host
I/O; it does not contain any editor, compiler, or codec logic.

### Build BALL programs

`ball-build` compiles native targets listed in `ball.build`. The tool is
written in BALL at `subprojects/build/build.rill`. The root `ball-build`
command starts that program with the BALL CLI:

```
python3 ball-build
python3 ball-build build/fizzbuzz
python3 ball-build --list
python3 ball-build --file path/to/ball.build TARGET
python3 ball subprojects/build/build.rill --list
```

Each line in a `ball.build` file has the form
`TARGET = SOURCE [bounce options...]`. Paths are relative to the manifest
directory. Targets are written under `build/` by default in the project
manifest. Options after the source are passed to `bounce`, for example
`--governor`, `--header`, `--link`, `--cxx`, or `-I`.

The compiler can emit machine code with `--native OUTPUT EXPR`. For an
arithmetic expression it folds the constant expression and writes a small
static x86-64 Linux ELF64 executable that prints the value with direct `write`
and `exit` system calls.

For a BALL source file, `--native OUTPUT FILE.rill` parses the full program
and emits x86-64 machine code directly into a new ELF load segment. The
binary contains no BALL bytecode or source. Generated code calls exported
runtime helpers for values, operators, closures, and builtins. The backend is
in `subprojects/compiler/ballc/ballc.c` and is exposed to the BALL compiler through the
`io_native_compile` host builtin. Linked-library programs also use this native
path. The compiler can compile its own `bounce.rill` source this way. The
result is a fixed point: stage 1 compiles itself to an identical stage 2, and
stage 2 compiles to the same stage 3.

```
python3 ball subprojects/compiler/bounce.rill --native stage1 subprojects/compiler/bounce.rill
./stage1 '1 + 2 * 3'
./stage1 --native stage2 subprojects/compiler/bounce.rill
cmp stage1 stage2
```

### Linker and BALL headers

The native compiler has a link step for existing C and C++ libraries. Add
`--link LIB` to pass `-lLIB` or a library path to the linker. Add `--cxx` to
use the C++ driver and link the C++ runtime. The output is a dynamic x86-64
ELF linked against those libraries.

A `.rillh` file is a BALL header. It contains BALL `def`s that call the
numeric C bridge `c_call_num(name, args)` and optional directives:

```
# rillh-link: m
# rillh-cxx
def sin = fn(x) => c_call_num("sin", [x])
```

`--header FILE.rillh` reads the header, adds its link directives, and puts its
definitions before the program. A BALL source file can also use
`?include = [headers/math.rillh]`; native builds expand includes and apply the
link directives that were included. Native headers for libm and ncurses are in
`subprojects/compiler/headers/math.rillh` and
`subprojects/compiler/headers/curses.rillh`. The subprojects also use `.rillh` headers for shared helpers and library
code: `compiler/headers/std.rillh`, `editor/headers/display.rillh`,
`compressor/headers/rlp1.rillh`, and `build/headers/std.rillh`. `rillh.rill` translates simple C
prototypes of the form `double name(double a, ...);` into a `.rillh` file;
for macros and includes, preprocess the C header first with `cc -E -P`, or
write a native `.rillh` header. The numeric bridge takes up to 8 numeric
arguments; the integer bridge takes up to 6 numbers, strings, or opaque
pointer numbers. The self-hosted compiler also carries its C runtime source,
so it can run the same link step.

### BALL governors and hardened malloc/thread limits

A `.rillgov` file is a BALL governor. It holds limit directives:

```
# hardened.rillgov
?malloc_limit = 65536   # bytes allowed in use; 0 means unlimited
?thread_limit = 4       # active thread slots; 0 means unlimited
?hardened = 1           # 1 or 0; default 1
```

Attach it with a top-level directive, or pass it on the command line:

```
?governor = [governors/hardened.rillgov]

python3 ball subprojects/compiler/bounce.rill --native prog \
  --governor subprojects/compiler/governors/hardened.rillgov prog.rill
```

`?governor` resolves paths like `?include`: next to the source file first, then
in `?include_path` or `-I` directories. `--governor FILE` works in `ball`, in
`bounce`, and in native compiler builds. The compiler turns the governor into
`# rillgov:` markers in the embedded program source, so the limits are carried
inside the native executable. The same limits apply when Python runs the file.
Multiple governors combine by taking the smallest non-zero limit.

The compiled-in governor exposes these builtins (the zero-argument forms take
one ignored value, in the same style as `term_size(1)`):

- `gov_malloc(n)` charges `n` bytes and returns 1, or returns 0 when the next
  charge would pass `malloc_limit`. A zero-size request is charged as 1 byte.
  Requests must be non-negative integers, and the limit check avoids overflow.
- `gov_free(n)` releases up to `n` charged bytes and returns 1.
  `gov_alloc` and `gov_release` are aliases.
- `gov_thread_enter(1)` takes a thread slot and returns 1, or returns 0 at
  `thread_limit`; `gov_thread_leave(1)` releases a slot. `gov_thread_acquire`
  and `gov_thread_release` are aliases.
- `gov_malloc_limit(1)`, `gov_malloc_used(1)`, `gov_thread_limit(1)`,
  `gov_thread_active(1)`, and `gov_hardened(1)` report governor state.

The hardened checks are inspired by GrapheneOS hardened_malloc: sizes are
validated, zero-size allocation is normalized, and budget arithmetic is checked
before charging. A `.rillgov` is a small accounting governor built into the
program; it is not a full allocator replacement. See
`subprojects/compiler/governors/hardened.rillgov` for an example. Each subproject carries its own governor file
(`bounce.rillgov`, `rill.rillgov`, `packer.rillgov`, `build.rillgov`)
attached with `?governor` in its source.

The C runtime has the terminal host builtins `term_enter`, `term_leave`,
`term_size`, `term_key`, and `event_loop`, so the editor also builds and runs
as a native binary. The curses header is a direct BALL binding for programs
that want ncurses calls such as `initscr`, `mvaddstr`, `getch`, and `endwin`.
Curses functions with no arguments take one ignored argument in BALL:
`initscr(1)`, `refresh(1)`, and `endwin(1)`.

### C bootstrap (ballc)

The C11 bootstrap interpreter lives in the `bounce` submodule at
`subprojects/compiler/ballc/`. It runs the same core language and examples,
and it includes `banned.h` after all system headers. It includes the file,
host I/O, and terminal builtins. A `-DRILL_NATIVE_RUNTIME` build of the same
file is the static runtime that `bounce.rill` uses for native source-file
output; the prebuilt copy lives at `subprojects/compiler/native_runtime`.

`ballc` can bootstrap `bounce` and Rill without Python:

```
make -C subprojects/compiler/ballc
subprojects/compiler/ballc/ballc examples/fizzbuzz.rill
subprojects/compiler/ballc/ballc subprojects/compiler/bounce.rill \
  --native /tmp/bounce-stage1 subprojects/compiler/bounce.rill
/tmp/bounce-stage1 --native /tmp/bounce-stage2 subprojects/compiler/bounce.rill
subprojects/compiler/ballc/ballc subprojects/compiler/bounce.rill \
  --native /tmp/rill subprojects/editor/rill.rill
make -C subprojects/compiler/ballc check
```

See `subprojects/compiler/ballc/README.md` for build details and the small
differences from the Python reference.

## The rules

### Loopless

The grammar has no loop form. `for`, `while`, and `loop` are reserved words, and
the parser rejects them with an error that explains what to use instead.

Repetition comes only from standard-library operations over a finite list:
`map`, `par_map`, `keep`, `foldl`, `foldr`, `any`, `all`, `sort_by`, and `range`.

There is also no recursion. A `def` cannot see itself, and a `let` binding
cannot see itself:

```
def f = fn(x) => f(x)    # f is not in scope here
```

Each `def` sees only the `def`s above it. A closure captures the names that
exist when it is made. So the set of calls in a program is fixed and finite
(apart from resource limits and the safety cap on `range`), and a BALL
program cannot loop forever by calling itself.

### Branchless

The grammar has no conditional form. `if`, `then`, `else`, `match`, `switch`,
`true`, `false`, `and`, and `or` are reserved words, and the parser rejects
them with an error that explains what to use instead.

BALL has no boolean type. A comparison or predicate returns a **number**:
`1` for yes and `0` for no. Combine these numbers with arithmetic:

```
def is_even = fn(n) => n % 2 == 0
def is_big  = fn(n) => n > 100

is_even(4) * is_big(200)     # 1: both are true
max(is_even(3), is_big(200)) # 1: at least one is true
1 - is_even(3)               # 1: not is_even(3)
```

`keep`, `any`, and `all` take a predicate that returns a number. Zero means no;
any other number means yes. They are bulk library operations, not syntax, and
`any` and `all` always visit every item.

Division and modulo by zero return `0`, so arithmetic never needs a guard.

### Functional

- Functions are first-class values. They close over the names in scope where
  they are written.
- Every function takes one argument. `fn(a, b) => e` is sugar for
  `fn(a) => fn(b) => e`, and `f(a, b)` is sugar for `f(a)(b)`. Any function
  can be partially applied: `def inc = add(1)`.
- `x |> f(a)` passes `x` as the last argument of `f`, so it means `f(a, x)`.
  Pipelines chain left to right.
- All data is immutable. `put` returns a new dict. `with` returns a new record.
  `++` returns a new list or string. No operation changes an existing value.
- There are no statements. `let x = e in body` and `fn(...) => body` are
  expressions. `def` only names a top-level expression.
- Evaluation of the pure core has no side effects. Running the same pure
  program gives the same value, except for resource limits. Host builtins are
  the only way a program can read input, write output, or use the terminal.

## Syntax

```
# comment

?include = [lib.rillh, more.rill]
                               # top-level include, expands in place
?include_path = [headers, ../lib]
                               # top-level search directories

def name = expression          # top-level binding, before the final expression

let name = expression in body  # local binding, shadows outer names

fn(x) => expression            # one-parameter function
fn(x, y) => expression         # sugar for fn(x) => fn(y) => expression

42       3.5                  # numbers (IEEE-754 doubles)
"text\n"                      # strings; escapes: \n \t \r \e \" \\
[1, 2, 3]                     # lists
{name: "tea", price: 4}       # records; field names are plain names
value.field                   # field access
f(a, b)                       # call; also f(a)(b)
xs |> map(f)                  # pipeline; same as map(f, xs)
```

Operators, from lowest to highest precedence:

| Operators | Meaning |
| --- | --- |
| `\|>` | pipeline, left-associative |
| `== != < <= > >=` | comparisons, return `1` or `0`; do not chain |
| `++` | join two strings or two lists |
| `+ -` | add or subtract numbers |
| `* / %` | multiply, divide, remainder; divisor `0` gives `0` |
| unary `-` | negate a number |
| `f(...)`, `x.field` | call and field access |

A program is zero or more top-level `?include` and `?include_path` directives
and `def`s, and then one final expression. `?include = [a.rill, b.rillh]`
reads each file and inserts its text at that point. Paths are relative to the
file that has the directive. A quoted path is also accepted. A missing file or
an include cycle is a syntax error. Includes work in the Python CLI, the C
bootstrap, and native builds. The value of the final expression is printed.

`?include_path = [dir, ...]` adds search directories for includes. A path in
an include directive is looked up next to the including file first, then in
the search directories. Entries in `?include_path` are relative to the file
that declares them. The CLI options `-I DIR` and `--include-path DIR` add
search directories before source expansion; they apply to `ball`, `bounce`,
and native compiler builds. Use `-I DIR` multiple times for more
directories. A top-level string is printed raw; other values
print in BALL syntax, so `["a", "b"]` keeps its quotes. A later `def` or `let`
may shadow an earlier name.

Invalid operations are runtime errors with a line and column: adding a string
to a number, calling a number, reading a missing record field, and so on.
BALL has no `try` or error value, because that would need a branch to inspect.

## Standard library

Every builtin is curried and takes its data as the last argument. Signatures
below use `->` informally. `f` is a function, `pred` is a function that returns
a number (zero means no), and `d` is a dict.

### Mapping and folding

| Call | Result |
| --- | --- |
| `map(f, xs)` | list of `f(x)` for each `x` in `xs` |
| `par_map(f, xs)` | like `map`; the C runtime uses threads up to `gov_thread_limit` with dynamic work chunks, the Python reference runs serially; use a pure `f` |
| `keep(pred, xs)` | items of `xs` where `pred(x)` is not zero |
| `any(pred, xs)` | `1` if some item gives a non-zero result, else `0` |
| `all(pred, xs)` | `1` if every item gives a non-zero result, else `0` (`[]` gives `1`) |
| `foldl(f, init, xs)` | fold from the left; `f(acc, x)` |
| `foldr(f, init, xs)` | fold from the right; `f(x, acc)` |
| `flatten(xss)` | join a list of lists into one list |
| `range(n)` | `[0, 1, ..., n-1]`; `n <= 0` gives `[]`; at most 10,000,000 items |

### Lists and strings

| Call | Result |
| --- | --- |
| `length(xs)` | number of items in a list or string, or entries in a dict |
| `reverse(xs)` | reversed list or string |
| `sort(xs)` | ascending sort of a list of only numbers or only strings |
| `sort_by(f, xs)` | stable ascending sort using numeric key `f(x)` |
| `take(n, xs)` | first `n` items (or characters) |
| `drop(n, xs)` | list or string without its first `n` items (or characters) |
| `first(default, xs)` | first item, or `default` when empty |
| `last(default, xs)` | last item, or `default` when empty |
| `at(i, default, xs)` | item at zero-based index `i`, or `default` when out of range |
| `str(x)` | text form of a value; top-level strings are not quoted |
| `num(s)` | number in `s`, or `0` when `s` is not a finite number |
| `chars(s)` | list of one-character strings |
| `ord(s)` | Unicode code point of the first character of non-empty string `s` |
| `split(sep, s)` | list of parts; an empty `sep` splits into characters |
| `join(sep, xs)` | join a list of strings with `sep` |
| `upper(s)`, `lower(s)`, `trim(s)` | change case or remove outer whitespace |

`take`, `drop`, `first`, `last`, and `at` treat list and string indices alike.
A fractional index is truncated toward zero. A negative index for `at` gives
`default`.

### Records and dicts

| Call | Result |
| --- | --- |
| `with(patch, record)` | new record with the fields of `record` updated by `patch` |
| `empty_dict` | an empty dict (a value, not a function) |
| `put(key, value, d)` | new dict with `key` set to `value` |
| `get(key, default, d)` | value for `key`, or `default` when absent |
| `has(key, d)` | `1` when `key` is present, else `0` |
| `delete(key, d)` | new dict without `key` |
| `items(d)` | list of `{key: ..., value: ...}` records in insertion order |

Dict keys must be strings or numbers. Use a record when the field names are
fixed and known; use a dict when the keys come from data.

### Numbers

`abs(x)`, `min(a, b)`, `max(a, b)`, and `not(x)` (`1` when `x` is `0`, else
`0`). `choose(flag, yes, no)` returns `yes` when `flag` is a finite number that
truncates toward zero to `1`; otherwise it returns `no`. So any flag from `1`
up to but not including `2` selects `yes` (for example `1` and `1.9`), while
`0`, `-1`, and `2` select `no`. A non-number or non-finite flag is a runtime
error. `yes` and `no` can be any values and can have different types. Both
are evaluated before selection, so `choose` is eager. In logic terms, `choose`
is a conditional selector: with a 0/1 flag and 0/1 values, it is if-then-else
and equals `(flag AND yes) OR (NOT flag AND no)`; in hardware, it acts like a
switch between two inputs (a multiplexer). "Branchless" means the source has
no branch control flow, not that selection has no condition. See the writing
guide for flag rules, the logical view, nesting, and effect gating.

### Host interface

A program runs with a host object. `ball FILE [ARGS...]` passes the arguments
after `FILE` to the program. These builtins are effectful and live at the
edge of the pure language:

| Call | Result |
| --- | --- |
| `args` | list of program argument strings (a value, not a function) |
| `arch` | the host CPU name, such as `"x86_64"` (a value, not a function) |
| `io_read_text(flag, path, default)` | file text, or `default` when unreadable; only reads when `flag` is not `0` |
| `io_write_text(flag, path, text)` | `1` on success, `0` on failure; only writes when `flag` is not `0` |
| `io_exists(path)` | `1` if the path exists, else `0` |
| `io_chmod(flag, path, mode)` | `1` on success, `0` on failure; changes file permission bits when `flag` is not `0` |
| `io_mkdir(flag, path)` | `1` on success, `0` on failure; creates a directory when `flag` is not `0` |
| `io_read_stdin_text(flag)` | all of standard input as text, or `""` when `flag` is `0` |
| `io_stdout(flag, text)` | write text to standard output when `flag` is not `0` |
| `io_stderr(flag, text)` | write text to standard error when `flag` is not `0` |
| `io_read_bytes(flag, source)` | list of byte numbers from a file, or from `-` (standard input) |
| `io_write_bytes(flag, target, bytes)` | write byte numbers to a file, or to `-` (standard output) |
| `io_text_bytes(flag, text)` | UTF-8 byte numbers of `text` when `flag` is not `0` |
| `io_native_runtime(flag)` | byte numbers of the local native runtime when `flag` is not `0` |
| `io_link_runtime(flag, libs, cxx)` | link a native runtime against C/C++ libraries when `flag` is not `0` |
| `io_native_compile(flag, source)` | compile BALL source to a native executable and return its bytes when `flag` is not `0` |
| `io_native_compile_linked(flag, source, libs, cxx)` | compile BALL source to a native executable with linked libraries |
| `c_call_num(name, args)` | call a C function with up to 8 numbers and return a number |
| `c_call_int(name, args)` | call a C function with up to 6 numbers, strings, or pointer numbers and return a number |
| `io_set_exit(code)` | set the process exit status and suppress the final value |
| `term_enter(flag)` / `term_leave(flag)` | enter/leave raw mode and the alternate screen |
| `term_size(ignored)` | `[rows, cols]` for the terminal |
| `term_key(flag)` | wait for and return the next key name (or `resize`) |
| `event_loop(step, state)` | call `step(state)` until its record has `done != 0`, then return `state` |

`choose` evaluates both arguments, so side-effecting calls in a subproject are
gated with a 0/1 flag. For example, the editor computes a save flag and calls
`io_write_text(flag, path, text)` once; when the flag is `0` the host does
nothing.

`term_*` and `event_loop` use a POSIX terminal in both the Python reference
and the C runtime. The C bootstrap implements `args`, `arch`, the file and
byte builtins, and the terminal builtins. `event_loop` is the one unbounded
host iteration: it lets an interactive program run until its state says
`done`, while each BALL `step` stays a pure state update.

## Typing

BALL is dynamically typed. Builtins and operators check their arguments and
raise a runtime error with a line and column when a value has the wrong shape.

## Project layout

```
ball                  command-line entry point
ball-build            launcher for the BALL build subproject; reads ball.build
ball_lang/lexer.py    tokens; reserves loop and branch words
ball_lang/parser.py   AST and recursive-descent parser
ball_lang/values.py   runtime values, display, equality
ball_lang/builtins.py core and host builtins
ball_lang/host.py     Python host for arguments, I/O, and terminal
ball_lang/includes.py top-level ?include expansion for source files
ball_lang/runtime.py  evaluator and operators
ball_lang/cli.py      argument handling and host lifecycle
examples/             Hello world, FizzBuzz, word count, and sales receipt
subprojects/build/    ball-build submodule: manifest build tool written in BALL
subprojects/compiler/ bounce submodule: compiler, ballc C bootstrap, stack VM, x86-64 ELF backend, linker, and rillh headers in BALL
subprojects/editor/   Rill submodule: full-screen terminal editor written in BALL
subprojects/compressor/ Packer submodule: RLP1 compressor and decompressor written in BALL
docs/                 program writing guide and language documentation
tests/                unit tests for the language, examples, build tool, and subprojects
ball.build            native build targets for BALL programs
SUBGOALS.md           status and next steps for the three subgoals
```

## License

MIT. See `LICENSE`.

## Design limits

- BALL is not a general-purpose systems language. It is a small language for
  expressing computations as data flow: transformations, filters, folds, and
  lookups.
- "Branchless" applies to the language. The interpreter and library are
  ordinary Python and use Python conditionals to implement builtins such as
  `keep`.
- There is no module system and no user-defined loops. Pure programs have
  no input/output; only the host builtins touch the outside world. By default
  the CLI prints the final value of the program.
- `range` is capped at 10,000,000 items as a practical safety limit.
- Deep pipelines use the Python call stack and can hit Python's recursion
  limit on very large inputs.
- The C bootstrap (`ballc`) can run BALL programs and bootstrap `bounce` and
  Rill, but linked-library builds use a native `bounce` stage or the Python
  reference.
- Native machine-code output for an arithmetic expression is for x86-64 Linux
  only. Native source-file output needs the x86-64 Linux runtime file
  `subprojects/compiler/native_runtime`; generated machine code calls runtime
  helpers in that file for values and builtins.
