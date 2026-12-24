"""Top-level include expansion for BALL source files.

A source file may contain top-level directives of this form:

    ?include = [array.rillh, of.rillh, includes.rillh]

Each path is relative to the file that contains the directive.  A quoted
string path is also accepted.  Includes are expanded before parsing, so a
program still has one list of defs and one final expression.
"""

import re
from pathlib import Path

from .errors import BallError

INCLUDE_RE = re.compile(r"^\s*\?include\s*=\s*\[([^\]]*)\]\s*(?:#.*)?$")
INCLUDE_PATH_RE = re.compile(
    r"^\s*\?include_path\s*=\s*\[([^\]]*)\]\s*(?:#.*)?$"
)
GOVERNOR_RE = re.compile(
    r"^\s*\?governor\s*=\s*\[([^\]]*)\]\s*(?:#.*)?$"
)

_GOVERNOR_KEYS = {
    "malloc_limit": "malloc_limit",
    "malloc": "malloc_limit",
    "thread_limit": "thread_limit",
    "threads": "thread_limit",
    "hardened": "hardened",
}

_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "e": "\x1b",
    '"': '"',
    "\\": "\\",
}


def _item_path(text):
    item = text.strip()
    if len(item) >= 2 and item[0] == '"' and item[-1] == '"':
        body = item[1:-1]
        out = []
        i = 0
        while i < len(body):
            if body[i] == "\\" and i + 1 < len(body) and body[i + 1] in _ESCAPES:
                out.append(_ESCAPES[body[i + 1]])
                i += 2
            else:
                out.append(body[i])
                i += 1
        return "".join(out)
    return item


def _parse_paths(inner):
    paths = []
    for raw in inner.split(","):
        if raw.strip() == "":
            continue
        paths.append(_item_path(raw))
    return paths


def _governor_markers(text, name):
    markers = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            raise BallError(
                "syntax",
                f"Invalid governor directive in '{name}' at line {lineno}.",
                lineno,
                1,
            )
        lhs, rhs = line.split("=", 1)
        lhs = lhs.strip()
        if lhs.startswith("?"):
            lhs = lhs[1:].strip()
        key = _GOVERNOR_KEYS.get(lhs)
        rhs = rhs.strip()
        if key is None or not rhs.isdigit():
            raise BallError(
                "syntax",
                f"Invalid governor directive in '{name}' at line {lineno}.",
                lineno,
                1,
            )
        if key == "hardened" and rhs not in ("0", "1"):
            raise BallError(
                "syntax",
                f"Invalid governor hardened value in '{name}' at line {lineno}.",
                lineno,
                1,
            )
        markers.append(f"# rillgov: {key}={rhs}")
    return markers


def parse_governor_markers(source):
    state = {"malloc_limit": 0.0, "thread_limit": 0.0, "hardened": 1.0}
    for line in source.splitlines():
        s = line.strip()
        if not s.startswith("# rillgov:"):
            continue
        body = s[len("# rillgov:"):].strip()
        if "=" not in body:
            continue
        key, raw = body.split("=", 1)
        key = key.strip()
        raw = raw.strip()
        if not raw.isdigit():
            continue
        value = float(int(raw))
        if key in ("malloc_limit", "thread_limit"):
            if value != 0.0:
                current = state[key]
                state[key] = value if current == 0.0 else min(current, value)
        elif key == "hardened":
            state[key] = 1.0 if value != 0.0 else 0.0
    return state


def _find_include(raw_path, base_dir, search):
    target = Path(raw_path)
    if target.is_absolute():
        return target
    local = base_dir / target
    if local.exists():
        return local
    for directory in search:
        candidate = Path(directory) / target
        if candidate.exists():
            return candidate
    return local


def expand_includes(source, source_path=None, seen=None, depth=0,
                    search_paths=None):
    """Return source with every ?include line replaced by its file text."""
    if depth > 64:
        raise BallError("syntax", "Include nesting is too deep.", 1, 1)

    base = Path(source_path) if source_path is not None else None
    base_dir = base.parent if base is not None else Path.cwd()
    search = list(search_paths or [])
    if seen is None:
        seen = set()
        if base is not None:
            try:
                seen.add(base.resolve())
            except OSError:
                pass

    out = []
    for lineno, line in enumerate(source.splitlines(keepends=True), 1):
        text_line = line.rstrip("\r\n")
        path_match = INCLUDE_PATH_RE.match(text_line)
        if path_match:
            added = []
            for raw_dir in _parse_paths(path_match.group(1)):
                entry = Path(raw_dir)
                if not entry.is_absolute():
                    entry = base_dir / entry
                try:
                    entry = entry.resolve()
                except OSError:
                    pass
                added.append(entry)
            search = added + search
            continue
        gov_match = GOVERNOR_RE.match(text_line)
        if gov_match:
            for raw_path in _parse_paths(gov_match.group(1)):
                target = _find_include(raw_path, base_dir, search)
                try:
                    text = target.read_text(encoding="utf-8")
                except (OSError, UnicodeError) as exc:
                    reason = getattr(exc, "strerror", None) or str(exc)
                    raise BallError(
                        "syntax",
                        f"Cannot include governor '{raw_path}': {reason}.",
                        lineno,
                        1,
                    ) from None
                for marker in _governor_markers(text, str(target)):
                    out.append(marker + "\n")
            continue
        match = INCLUDE_RE.match(text_line)
        if not match:
            out.append(line)
            continue
        for raw_path in _parse_paths(match.group(1)):
            target = _find_include(raw_path, base_dir, search)
            try:
                resolved = target.resolve()
            except OSError:
                resolved = target
            if resolved in seen:
                raise BallError(
                    "syntax",
                    f"Include cycle at '{raw_path}'.",
                    lineno,
                    1,
                )
            try:
                text = resolved.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                reason = getattr(exc, "strerror", None) or str(exc)
                raise BallError(
                    "syntax",
                    f"Cannot include '{raw_path}': {reason}.",
                    lineno,
                    1,
                ) from None
            included = expand_includes(
                text, resolved, seen=seen | {resolved}, depth=depth + 1,
                search_paths=search,
            )
            out.append(included)
            if included and not included.endswith("\n"):
                out.append("\n")
    return "".join(out)
