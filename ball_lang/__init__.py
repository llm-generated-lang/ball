"""BALL: a loopless, branchless functional language."""

from pathlib import Path

from .errors import BallError
from .includes import expand_includes, parse_governor_markers
from .parser import parse
from .runtime import compile_program, resolve_program, standard_env
from .values import Env, display

__all__ = ["BallError", "run", "run_file", "parse", "display"]
__version__ = "0.1.0"


def run(source, host=None, source_path=None, search_paths=None):
    """Parse and evaluate BALL source text. Return the final value."""
    expanded = expand_includes(
        source, source_path=source_path, search_paths=search_paths
    )
    program = parse(expanded)
    resolve_program(program)
    definitions, result = compile_program(program)
    env = standard_env(host, governor=parse_governor_markers(expanded))
    # Each def gets a new frame with a copy of the visible names, built
    # after its expression is evaluated.  Earlier defs are visible, later
    # defs are not, and a def cannot see itself.  This is what makes
    # recursion (and so unbounded looping) impossible in the language.
    values = env.values
    for name, expr in definitions:
        value = expr(env)
        values = dict(values)
        values[name] = value
        env = Env(None, values)
    return result(env)


def run_file(path, host=None, search_paths=None):
    """Read a UTF-8 BALL source file and evaluate it."""
    return run(Path(path).read_text(encoding="utf-8"), host=host,
               source_path=Path(path), search_paths=search_paths)
