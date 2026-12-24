"""Command-line interface for BALL."""

import sys
from pathlib import Path

from . import BallError, run
from .host import Host
from .values import display

USAGE = """usage: ball [-I DIR | --include-path DIR]... [--governor FILE]... [--eval SOURCE | -e SOURCE | FILE [ARGS...]]

BALL: a branchless, loopless functional language.

-I DIR adds a directory to the ?include search path.
--governor FILE loads a .rillgov governor for malloc and thread limits.
With no FILE or -e, read source from standard input when it is not a terminal.
Arguments after FILE are passed to the program through the builtin `args`.
"""


def _fail(message, code=2):
    print(f"ball: {message}", file=sys.stderr)
    return code


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    search_paths = []
    governor_paths = []
    while raw:
        if raw[0] == "--governor":
            if len(raw) < 2:
                return _fail("option --governor needs a file")
            governor_paths.append(str(Path(raw[1]).resolve()))
            raw = raw[2:]
            continue
        if raw[0].startswith("--governor="):
            governor_paths.append(str(Path(raw[0].split("=", 1)[1]).resolve()))
            raw = raw[1:]
            continue
        if raw[0] in ("-I", "--include-path"):
            if len(raw) < 2:
                return _fail(f"option {raw[0]} needs a directory")
            search_paths.append(raw[1])
            raw = raw[2:]
            continue
        if raw[0].startswith("-I") and len(raw[0]) > 2:
            search_paths.append(raw[0][2:])
            raw = raw[1:]
            continue
        if raw[0].startswith("--include-path="):
            search_paths.append(raw[0].split("=", 1)[1])
            raw = raw[1:]
            continue
        break

    if raw and raw[0] in ("-h", "--help"):
        sys.stdout.write(USAGE)
        return 0

    source = None
    program_args = []
    file_name = None

    if raw and raw[0] in ("-e", "--eval"):
        if len(raw) < 2:
            return _fail("option -e/--eval needs source text")
        source = raw[1]
        program_args = raw[2:]
    elif raw and raw[0] == "--":
        if len(raw) < 2:
            return _fail("expected a FILE after --")
        file_name = raw[1]
        program_args = raw[2:]
    elif raw and raw[0].startswith("-") and raw[0] != "-":
        return _fail(f"unknown option '{raw[0]}'")
    elif raw:
        file_name = raw[0]
        program_args = raw[1:]
    else:
        if sys.stdin.isatty():
            sys.stdout.write(USAGE)
            return 2

    if source is None and file_name is None:
        try:
            source = sys.stdin.read()
        except (OSError, UnicodeError) as exc:
            return _fail(f"cannot read standard input: {exc}", 1)
    elif source is None:
        try:
            source = Path(file_name).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            return _fail(f"cannot read {file_name}: {exc}", 1)

    host = Host(program_args)
    try:
        if governor_paths:
            directives = "".join(
                f'?governor = ["{path}"]\n' for path in governor_paths
            )
            source = directives + source
        try:
            value = run(source, host=host,
                        source_path=Path(file_name) if file_name else None,
                        search_paths=search_paths)
        except BallError as err:
            print(f"ball: {err}", file=sys.stderr)
            return 1
        if host.suppress_final:
            return host.exit_code
        print(display(value, top=True))
        return host.exit_code
    finally:
        host.close()
