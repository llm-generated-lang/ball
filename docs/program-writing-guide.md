# BALL program writing guide

This guide explains how to write BALL programs. BALL has **no loops**, **no
branches**, and **no recursion**. Programs are written as data flow over
finite lists and records. Side effects are limited to gated host builtins.

The guide covers the language, standard library, side-effect rules, common
patterns, testing, and native builds.

## 1. Program shape

A BALL file is a sequence of top-level forms followed by one final
expression:

```ball
# Comments start with a hash mark.

?include = [lib.rill]          # optional: insert another file here
?include_path = [headers]      # optional: extra include search directories
?governor = [limits.rillgov]   # optional: resource limits

def double = fn(x) => x * 2    # top-level definitions, in order

double(20)                     # final expression; its value is printed
```

Rules:

- A `def` sees only definitions above it.
- A `def` cannot call itself. Recursion is not available.
- `let name = expr in body` introduces a local name.
- There are no statements and no semicolons. `let`, `fn`, and every other form
  is an expression.
- The final expression is evaluated. The CLI prints its value unless
  `io_set_exit` was called to suppress final output.
- A top-level string prints raw. Other values print in BALL syntax.

Reserved words cannot be used as names:

```text
def let in fn include
if then else for while loop
match switch return true false and or
```

The language rejects these words on purpose. Use `choose`, `foldl`, `map`,
and 0/1 numbers instead.

## 2. Values and types

BALL is dynamically typed. Values are numbers, strings, lists, records, dicts,
and functions.

| Kind | Example | Notes |
| --- | --- | --- |
| Number | `42`, `3.5`, `-7` | IEEE-754 double; all numbers are numbers |
| String | `"hello\n"` | Escapes: `\n`, `\t`, `\r`, `\e`, `\"`, `\\` |
| List | `[1, 2, 3]`, `["a", "b"]` | Ordered, immutable |
| Record | `{name: "tea", price: 4}` | Fixed field names; read with `value.field` |
| Dict | `empty_dict`, `put("a", 1, d)` | Dynamic string or number keys |
| Function | `fn(x) => x + 1` | First-class, immutable closure |

There is no boolean type. True is `1`; false is `0`. There is no null value.
Use `0`, `""`, `[]`, or a record field as a default instead.

### Lists and strings

Many operations treat lists and strings alike: `length`, `take`, `drop`,
`first`, `last`, and `at`. String indexing counts Unicode characters.
`chars(s)` turns a string into a list of one-character strings; `ord(s)`
returns the code point of the first character.

```ball
def initials = fn(name) =>
  name
    |> split(" ")
    |> map(fn(part) => take(1, part))
    |> join("")
```

`split("", s)` splits a string into characters. `join(sep, xs)` joins a list
of strings.

### Records and dicts

Use a record when field names are known while writing the program:

```ball
def order = {item: "tea", units: 3, price: 4.5}
def total = order.units * order.price
def tagged = with({total: total}, order)
```

`with(patch, record)` returns a new record. The old record does not change.

Use a dict when keys come from data:

```ball
def counts = ["a", "b", "a"]
  |> foldl(fn(d, word) => put(word, get(word, 0, d) + 1, d), empty_dict)

def count_a = get("a", 0, counts)
def sorted_items = items(counts) |> sort_by(fn(item) => -item.value)
```

Dict keys must be strings or numbers. `delete(key, d)` removes a key and
returns a new dict. `has(key, d)` returns `1` or `0`.

### Immutability

Every value is immutable. `put`, `with`, `++`, and all list and string
operations return new values. A program therefore represents changing state
as a new value passed to the next step.

## 3. Functions and pipelines

Functions take one argument. Multi-argument syntax is sugar for nested
functions and currying:

```ball
def add = fn(a, b) => a + b       # same as fn(a) => fn(b) => a + b

add(2, 3)                          # 5
add(2)(3)                          # 5
def inc = add(1)                   # partial application
inc(10)                            # 11
```

Functions close over the names in scope where they are written.

`x |> f(a)` passes `x` as the last argument of `f`, so it means `f(a, x)`.
Pipelines chain left to right:

```ball
"the quick brown fox"
  |> split(" ")
  |> map(upper)
  |> join("-")
```

Operator precedence, lowest to highest:

| Operators | Meaning |
| --- | --- |
| `\|>` | pipeline, left-associative |
| `== != < <= > >=` | comparisons; return `1` or `0`; cannot chain |
| `++` | join two strings or two lists |
| `+ -` | add or subtract numbers |
| `* / %` | multiply, divide, remainder; divisor `0` gives `0` |
| unary `-` | negate a number |
| `f(...)`, `x.field` | call and field access |

Division and modulo by zero return `0`. Arithmetic never needs a guard.

## 4. Branchless thinking: 1/0 indicators

A comparison is a number:

```ball
1 == 1          # 1
1 == 2          # 0
3 < 2           # 0
```

Combine indicators with arithmetic:

```ball
def is_even = fn(n) => n % 2 == 0
def is_big = fn(n) => n > 100

is_even(4) * is_big(200)       # 1 at least conceptually: AND
max(is_even(3), is_big(200))   # 1: OR
1 - is_even(3)                 # 1: NOT
```

Keep flags as `0` or `1`. `keep`, `any`, and `all` treat any non-zero value
as yes. `choose` is stricter: it selects the first value only when its flag
truncates to `1`.

### Selecting a value with `choose`

`choose(flag, yes, no)` returns `yes` or `no`. It is a normal function, not
a branch. It takes three arguments and returns one value.

In logic terms, `choose` is a conditional selector. With a 0/1 flag and 0/1
values, it is the usual if-then-else operation. It equals
`(flag AND yes) OR (NOT flag AND no)`. With those 0/1 values, the BALL form is
`max(flag * yes, (1 - flag) * no)`. In hardware, it acts like a switch between
two inputs, called a multiplexer.

Branchless does not mean that `choose` contains no conditional logic. BALL
calls itself branchless because the source has no branch control flow. The
host still tests the flag inside `choose` to select one value.

```ball
choose(1, "on", "off")     # "on"
choose(0, "on", "off")     # "off"
```

Rules:

- `flag` must be a finite number. A string, list, record, function, or
  non-finite number gives a runtime error.
- The flag is truncated toward zero. The result selects `yes` only when it
  equals `1`. Thus any flag in the range from `1` up to but not including `2`
  selects `yes`, including `1` and `1.9`. Values such as `0`, `-1`, and `2`
  select `no`.
- `yes` and `no` can be any values. They do not need the same type.
- Both `yes` and `no` are evaluated before selection. `choose` is eager.

Use a comparison as the flag:

```ball
def label = fn(score) =>
  let passed = score >= 60 in
  choose(passed, "pass", "fail")
```

Use nested calls for more than two choices:

```ball
def size_word = fn(n) =>
  choose(n > 10, "large",
    choose(n > 3, "medium", "small"))
```

Because `flag` is truncated, `choose(flag > 0, yes, no)` is not the same as
`choose(flag, yes, no)` when `flag` can be larger than `1`. Use
`choose(flag > 0, yes, no)`, or use `min(1, flag)` to clamp the flag first.

Never put an effectful call only inside one branch of `choose`. Both sides
run. Instead, compute a guard flag and pass the same flag to the effectful
builtin:

```ball
# Wrong: io_write_text runs even when flag is 0 if the call is evaluated.
# Right: the builtin receives the guard flag.
def write_if = fn(flag, path, text) =>
  io_write_text(flag, path, text)
```

`choose` is also useful for safe values when a check controls another value:

```ball
def head_or_zero = fn(xs) =>
  choose(length(xs) > 0, first(0, xs), 0)
```

Use `max(flag_a, flag_b)` for OR and `flag_a * flag_b` for AND on 0/1 values.
`min(1, x)` clamps a positive number to a flag.

## 5. Loopless repetition

Repetition comes from finite list operations:

| Call | Use |
| --- | --- |
| `range(n)` | Build `[0, ..., n-1]`; `n <= 0` gives `[]` |
| `map(f, xs)` | Transform every item |
| `keep(pred, xs)` | Filter items with a non-zero predicate |
| `foldl(f, init, xs)` | Accumulate a state from the left |
| `foldr(f, init, xs)` | Accumulate from the right |
| `any(pred, xs)` | `1` if any item passes |
| `all(pred, xs)` | `1` if every item passes; empty list gives `1` |
| `par_map(f, xs)` | Like `map`; C runtime may use threads; use a pure `f` |
| `flatten(xss)` | Join a list of lists |
| `sort_by(f, xs)` | Stable sort with numeric key `f(x)` |

`range` is capped at 10,000,000 items.

### Building output repeatedly

Use `range`, `map`, and `join` instead of printing in a loop. Compute the
whole output string first, then print it once:

```ball
def numbers = range(5)
  |> map(fn(i) => str(i + 1))
  |> join(", ")

io_stdout(1, numbers ++ "\n")
```

### Early exit without `break`

A fold does not stop early. Keep a flag in the state and gate later effects
with it:

```ball
def scan = fn(items) =>
  items
    |> foldl(fn(state, item) =>
      let active = 1 - state.failed in
      let bad = active * (item < 0) in
      with({
        failed: max(state.failed, bad),
        first_bad: choose(bad * (1 - state.found), item, state.first_bad),
        found: max(state.found, bad)
      }, state), {failed: 0, first_bad: 0, found: 0})
```

## 6. Gated host effects

Host builtins are the only operations that touch the outside world. The
standard library section of the root README lists every builtin. Common ones:

| Call | Result |
| --- | --- |
| `args` | List of program arguments (value, not a function) |
| `arch` | Host CPU name, such as `"x86_64"` |
| `io_exists(path)` | `1` if the path exists, else `0` |
| `io_read_text(flag, path, default)` | File text, or `default`; reads only when `flag` is non-zero |
| `io_write_text(flag, path, text)` | `1` on success, `0` on failure |
| `io_read_bytes(flag, source)` | Byte numbers from a file, or from `-` for stdin |
| `io_write_bytes(flag, target, bytes)` | Write byte numbers to a file, or `-` for stdout |
| `io_text_bytes(flag, text)` | UTF-8 byte numbers of `text` |
| `io_mkdir(flag, path)` | `1` if directory exists or was created, else `0` |
| `io_chmod(flag, path, mode)` | `1` on success, else `0` |
| `io_stdout(flag, text)` | Write text to stdout when `flag` is non-zero |
| `io_stderr(flag, text)` | Write text to stderr when `flag` is non-zero |
| `io_set_exit(code)` | Set exit status; suppress the final printed value |
| `term_*`, `event_loop` | Terminal input and interactive event loop |
| `io_native_compile`, `io_native_compile_linked` | Compile native BALL programs |

Gate every read, write, print, terminal call, or compile with a computed
`0`/`1` flag. This gives the program one fixed call graph while still letting
the host decide whether each effect happens.

### Reading a file safely

```ball
def file_text = fn(path) =>
  let exists = io_exists(path) in
  io_read_text(exists, path, "")
```

`io_read_text` returns the default when unreadable. Check `io_exists` before
reading when a missing file must be distinguished from an empty file.

### Writing a file and reporting errors

```ball
def save = fn(path, text) =>
  let wrote = io_write_text(1, path, text) in
  let message = choose(wrote, "saved " ++ path ++ "\n",
    "cannot write " ++ path ++ "\n") in
  let shown_ok = io_stdout(wrote, message) in
  let shown_err = io_stderr(1 - wrote, message) in
  wrote
```

### Program arguments

`args` is a list of the arguments after the source file:

```ball
# python3 ball tool.rill input.txt output.txt
def input = at(0, "", args)
def output = at(1, "", args)
def have_output = length(args) >= 2
```

`ball FILE ARGS...` and `ballc FILE ARGS...` pass arguments the same way.
`ball -e 'expr' ARGS...` also passes trailing arguments to `args`.

### Interactive programs

An interactive program should not busy-loop. `event_loop(step, state)` is the
host loop: it calls `step(state)` and stops when the returned record has
`done != 0`. Each `step` must be a state update plus gated host calls:

```ball
def step = fn(state) =>
  let key = term_key(1) in
  let quit = (key == "q") + (key == "escape") in
  let next = with({text: state.text ++ choose(quit, "", key)}, state) in
  {done: quit, state: next}

def run_editor = fn(ignored) =>
  let entered = term_enter(1) in
  let final = event_loop(step, {text: ""}) in
  let left = term_leave(1) in
  final.state.text
```

`event_loop(step, state)` returns the final state record. Each step must return
`{done: flag, state: next_state}`. `event_loop` is the one unbounded host
iteration. The BALL code inside it stays branchless and loopless.

## 7. Error handling without exceptions

BALL has no `try` or catch. Runtime errors such as adding a string to a number
or reading a missing field stop the program with a line and column. For errors
you expect, validate inputs with 1/0 flags and return a result record:

```ball
def parse_count = fn(text) =>
  let value = num(text) in
  let ok = (length(trim(text)) > 0) * (value >= 0) in
  {ok: ok, value: choose(ok, value, 0),
   error: choose(ok, "", "count must be a non-negative number")}
```

Use `ok` to gate later work and to select the error message. For multi-step
work, carry an `error` string in a state record and skip later steps when it
is non-empty:

```ball
def validate = fn(action) =>
  choose(length(action) > 0, "", "action must not be empty")

def step = fn(state, action) =>
  let active = state.error == "" in
  let error = choose(active, validate(action), state.error) in
  with({error: error}, state)
```

Because `choose` is eager, avoid calling builtins with side effects inside a
skipped branch. Gate them with a flag from the state.

## 8. Worked examples

### Word frequency

```ball
def text = "the quick brown fox jumps over the lazy dog the fox"

def bump = fn(counts, word) =>
  put(word, get(word, 0, counts) + 1, counts)

def line = fn(item) => item.key ++ ": " ++ str(item.value)

text
  |> lower
  |> split(" ")
  |> foldl(bump, empty_dict)
  |> items
  |> sort_by(fn(item) => -item.value)
  |> map(line)
  |> join("\n")
```

### FizzBuzz

```ball
def copies = fn(text, count) =>
  join("", map(fn(ignored) => text, range(count)))

def word = fn(n) =>
  let fizz = n % 3 == 0 in
  let buzz = n % 5 == 0 in
  let plain = 1 - min(1, fizz + buzz) in
  copies("Fizz", fizz) ++ copies("Buzz", buzz) ++ copies(str(n), plain)

range(100)
  |> map(fn(i) => word(i + 1))
  |> join("\n")
```

### CLI tool with gated output

```ball
def usage = "usage: greet NAME\n"
def name = at(0, "", args)
def has_name = length(args) > 0

def shown_usage = io_stderr(1 - has_name, usage)
def shown_greeting = io_stdout(has_name, "hello, " ++ name ++ "\n")
def exit_code = choose(has_name, 0, 1)

io_set_exit(exit_code)
```

`io_set_exit` suppresses the final expression value, so this program prints
only the greeting or the usage message.

## 9. Running, building, and testing

### Run programs

```sh
python3 ball program.rill arg1 arg2
python3 ball -e '1 + 2 * 3'
python3 ball -e '1 + 2 * 3'      # stdin: echo '6 * 7' | python3 ball
```

The C bootstrap runs the same core language without Python:

```sh
make -C subprojects/compiler/ballc
subprojects/compiler/ballc/ballc program.rill arg1 arg2
subprojects/compiler/ballc/ballc -e '1 + 2 * 3'
```

The Python reference and C bootstrap are kept in sync for the core language.
Linked-library builds use a native `bounce` stage or the Python reference.

### Build native programs

Use `ball-build` or call the BALL build tool directly:

```sh
python3 ball-build build/fizzbuzz
python3 ball-build --list
python3 ball-build --file path/to/ball.build TARGET
python3 ball subprojects/build/build.rill --list
```

A `ball.build` manifest has one target per line:

```text
TARGET = SOURCE [BOUNCE_OPTIONS...]
```

`ball-build` is itself written in BALL at `subprojects/build/build.rill`.
The root `ball-build` script is a small launcher for it. The tool parses
manifests, expands includes and governors, creates output directories, and
compiles through `bounce`.

### Run the test suite

```sh
python3 -m unittest discover -s tests -q
make -C subprojects/compiler/ballc check
```

Add a small program or example for each new behavior. Prefer pure functions
for transformations and gated wrappers for host effects so the core logic is
easy to test without I/O.

## 10. Style checklist

- Use small named helpers instead of deeply nested closures.
- Use pipelines for data transformations; use `let` to name intermediate
  values and indicators.
- Keep flags as `0` or `1`; use `max` for OR, `*` for AND, `1 - x` for NOT,
  and `min(1, x)` to clamp.
- Remember that `choose` evaluates both arguments. Gate every host effect
  with a flag passed to the builtin.
- Build strings and lists with `map`, `keep`, `foldl`, and `join`; never try
  to write a loop or recursion.
- Use records for fixed schemas and dicts for data-driven keys.
- Validate before dangerous operations; return result records instead of
  relying on exceptions.
- Print output once at the end with `io_stdout`, or let the final expression
  print its value when no exit status is needed.
- Test pure helpers directly and test CLI behavior with real files and
  arguments.

## 11. Limits and things that are not available

- No loops, branches, `match`, `return`, booleans, or recursion.
- No mutable variables or mutable values.
- No user-defined modules; includes insert text at the top level, and each
  file is one final expression.
- No `try`/error values from runtime failures; use validation and result
  records for recoverable errors.
- `range` is limited to 10,000,000 items.
- Deep pipelines use the host call stack and can hit recursion limits on very
  large inputs.
- Native machine-code output targets x86-64 Linux. Linked-library and linked
  runtime builds need the compiler/runtime from the `bounce` subproject.
- Host effects are limited to the builtins documented in the root README.
- Paths in `ball.build` manifests must not contain spaces.

## See also

- [Root README](../README.md): language reference, builtins, and subprojects
- [SUBGOALS.md](../SUBGOALS.md): compiler, editor, and compressor slices
- `examples/`: hello world, FizzBuzz, word count, and sales receipt programs
- `subprojects/build/build.rill`: a complete BALL CLI tool
