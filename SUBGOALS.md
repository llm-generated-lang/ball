# BALL subgoals

This file tracks three subgoals beyond the language core and the C bootstrap.
The compiler is called **bounce**, the editor is called **Rill**, and the
compressor is called **Packer**. All three subprojects are written in BALL and
run through the BALL CLI. Each is a separate repository, linked here as a git
submodule: [bounce](https://github.com/llm-generated-lang/bounce),
[Rill](https://github.com/llm-generated-lang/rill), and
[Packer](https://github.com/llm-generated-lang/packer). Their
side effects use the host builtins (`args`, `io_*`, `term_*`, `event_loop`);
the language itself stays loopless and branchless.

The motivation is to assess LLMs in constrained environments. BALL requires
creativity and new skills because the usual loop and branch patterns are not
available.

## 1. In-language compiler (bounce)

**Goal:** write a compiler for BALL in BALL itself, so the language can grow
past its host interpreters.

**First slice:**
[`bounce.rill`](https://github.com/llm-generated-lang/bounce) (in
`subprojects/compiler/bounce.rill`) is an arithmetic expression compiler,
stack virtual machine, and native code generator written entirely in BALL. It
uses no loops, no branches, and no recursion.

- Input: numbers (digits and at most one dot), `+ - * / %`, unary minus, and
  parentheses.
- The tokenizer, shunting-yard compiler, and stack VM all use `foldl` over
  finite lists. Selection uses `choose`, which picks between two evaluated
  values with the list index builtin `at`.
- The same file has a command-line entry that reads `args`, reads `-` from
  standard input when requested, and prints the bytecode and value.
- `--native OUTPUT EXPR` constant-folds the expression and writes a small
  static x86-64 Linux ELF64 executable. Its machine code prints the value
  with direct `write` and `exit` system calls. It checks `arch` and rejects
  non-x86-64 hosts with an error.
- `--native OUTPUT FILE.rill` parses the full BALL program and emits x86-64
  machine code directly into a new ELF load segment. The binary has no BALL
  source or bytecode; generated code calls exported runtime helpers for values
  and builtins. Linked-library builds use the same native path. This gives a
  self-hosted fixed point: `bounce.rill` compiles its own source to stage 1,
  stage 1 compiles the source to an identical stage 2, and stage 2 compiles
  to the same stage 3.
- `?include = [file.rillh, other.rill]` expands includes relative to the
  including file in the Python CLI, the C bootstrap, and native builds.
  Included headers bring their link directives into native builds.
- `?include_path = [dir, ...]` and CLI `-I DIR` / `--include-path DIR` add
  include search directories. The including file's directory is tried first.
- `.rillgov` governors (`?governor = [file.rillgov]` or `--governor FILE`) are
  compiled into native programs as malloc and thread limits. Builtins
  `gov_malloc`, `gov_free`, `gov_thread_enter`, `gov_thread_leave`, and query
  functions enforce and report the limits. Zero-size and overflow checks follow
  hardened allocation practice.
- `--header FILE.rillh` adds BALL header definitions and link directives.
  `--link LIB` and `--cxx` pass libraries and the C++ driver to the host
  linker. `c_call_num` calls numeric C functions and `c_call_int` calls C
  functions with integer, string, or pointer-number arguments. `rillh.rill`
  translates simple C headers into `.rillh` files, and native `.rillh`
  headers cover libraries such as libm and ncurses
  (`headers/curses.rillh`). The self-hosted compiler carries its C runtime
  source, so it can relink with other libraries too.
- The native runtime implements the terminal builtins (`term_*` and
  `event_loop`), so the editor builds and runs as a native binary.

```
python3 ball subprojects/compiler/bounce.rill '1 + 2 * (3 - 5)'
python3 ball subprojects/compiler/bounce.rill --code-only '2 * -3 + 10'
python3 ball subprojects/compiler/bounce.rill --native prog '1 + 2 * (3 - 5)'
./prog
printf '7 %% 4 + 1\n' | python3 ball subprojects/compiler/bounce.rill -
```

Output:
- `bytecode:` then one instruction per line, with ops `push`, `neg`, `+`,
  `-`, `*`, `/`, and `%`; then `value: N`.
- `--code-only` prints only the instruction lines.
- `--native OUTPUT EXPR` writes the executable and prints nothing; running it
  prints `value: N`.
- An invalid expression prints an error to standard error and exits with
  status 1.

**Not done yet:**
- Full C header interpretation with macros, includes, structs, pointers, and
  non-numeric types. Complex libraries need a native `.rillh` header.
- Variables, `let`, comparisons, and boolean indicators.
- Lists, strings, records, dicts, and field access.
- Functions, closures, currying, and pipelines.
- A serialized bytecode format and a loader.
- Native backends for architectures other than x86-64 Linux.
- Running bytecode in the C bootstrap.

## 2. TUI text editor (Rill)

**Goal:** a terminal text editor for code, config files, and notes.

**First slice:** [`rill.rill`](https://github.com/llm-generated-lang/rill) (in
`subprojects/editor/rill.rill`) is a modeless, full-screen terminal editor
written in BALL. Buffer and cursor
state are immutable records updated with `with`. The host supplies terminal
size, key events, and file reads/writes through gated builtins, and runs the
step function with `event_loop`.

```
python3 ball subprojects/editor/rill.rill notes.rill
python3 ball subprojects/editor/rill.rill            # new buffer; Ctrl-S asks for a file name
```

The screen has a two-line key bar, editing area, status line, and message or
prompt line. Esc opens centered popup menus for edit, file, search/replace,
settings, and help. Use Up/Down and Enter to move and select, Left/Right for
submenus, or press the letter shown in the menu.

Features:
- Open, save, save as, and new file. Ctrl-Q on changed text asks to save:
  Y saves and asks for a file name, N discards, and Esc or ^C cancels.
  Ctrl-N and Ctrl-O need a second press before discard.
- Arrow keys, Home/End, PageUp/PageDown, typing, Enter, Backspace, Delete,
  Tab, and optional auto indent.
- Ctrl-Z undoes the last edit; Ctrl-X or Ctrl-K cuts the current line;
  Ctrl-C copies it; Ctrl-V pastes below the current line.
- Ctrl-F searches and Ctrl-R replaces all matches; Ctrl-G goes to a line.
- Settings toggle tab-to-spaces, auto indent, and line numbers.
- Rill source files get syntax highlighting for comments, strings, keywords,
  numbers, and operators.
- Ctrl-L redraws. The view scrolls in both directions and follows a terminal
  resize on the next key.

Editing logic, rendering, menus, and key dispatch are in BALL. Pseudo-terminal
tests start the real editor, edit a file, save it, and check the result.

**Not done yet:**
- Redo and visual selection.
- Multiple buffers, split views, and a file browser.
- Vim-style modes or commands, and a configuration file.
- Syntax highlighting for BALL.
- Word wrapping and wide-character cell widths. Cursor placement assumes one
  cell per character, with tabs expanded.
- Mouse support.

## 3. Simple (de)compressor (Packer)

**Goal:** a small lossless compressor and decompressor for project files.

**First slice:** [`packer.rill`](https://github.com/llm-generated-lang/packer) (in
`subprojects/compressor/packer.rill`)
implements the RLP1 byte run-length codec and its command line in BALL.

- Header: `RLP1`.
- Literal run: control byte `0..127`, then `control + 1` bytes copied as-is.
- Repeat run: control byte `129..255`, then one byte repeated
  `257 - control` times (2 to 128 bytes).
- Control byte `128` is invalid.

The compressor emits a repeat run for three or more equal bytes. It flushes
literals in chunks of up to 128 bytes. The decompressor rejects a bad header,
a truncated run, and control byte `128`.

```
python3 ball subprojects/compressor/packer.rill compress notes.txt
python3 ball subprojects/compressor/packer.rill decompress notes.txt.rlp notes.restored.txt
python3 ball subprojects/compressor/packer.rill compress - < notes.txt > notes.rlp
python3 ball subprojects/compressor/packer.rill decompress - < notes.rlp > notes.txt
```

Defaults:
- `compress` writes `INPUT.rlp`.
- `decompress` removes a trailing `.rlp`, or adds `.out` when there is none.
- When the input is `-` (standard input) and no output is given, the output is
  standard output.
- The tool refuses to overwrite an existing output file unless `--force` is
  given. Use the positional `OUTPUT` to choose another name.

**Not done yet:**
- A format version or checksum, so damage can be detected reliably.
- Dictionary or LZ77 compression, and Huffman coding.
- Streaming for files larger than memory.

## Shared ground rules

- The Python reference and the C bootstrap (`ballc`) must stay in sync for
  the core language. `ballc` can run BALL programs and bootstrap `bounce`
  and Rill without Python. Linked-library builds use a native `bounce` stage
  or the Python reference.
- The language itself keeps its rules: no loops, no branches, no recursion,
  immutable values. Any iteration or selection in a BALL program comes from
  a library operation such as `foldl` or `at`. The editor's interactive event
  loop is a host builtin (`event_loop`); each step is a pure state update.
- Host effects in BALL subprojects are gated with 0/1 flags, because `choose`
  evaluates both arguments.
- C code in the bootstrap includes `banned.h` and must build with the flags
  in `subprojects/compiler/ballc/Makefile`.
