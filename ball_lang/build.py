"""Build native BALL programs from a simple ball.build manifest."""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USAGE = """usage: ball-build [--file FILE] [--list] [TARGET...]

Build native x86-64 BALL programs from a manifest. The default manifest is
`ball.build` in the current directory.

Each non-comment line has this form:

    TARGET = SOURCE [BOUNCE_OPTIONS...]

TARGET is the output executable path. SOURCE is a BALL source file. Options
after SOURCE are passed to bounce, such as --governor, --header, --link, --cxx,
or -I. Paths are relative to the manifest directory.
"""


def parse_manifest(path: Path):
    """Return an ordered list of (target, source, options) records."""
    targets = []
    seen = set()
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head, sep, tail = line.partition("=")
        if not sep:
            raise ValueError(f"{path}:{number}: expected TARGET = SOURCE [OPTIONS]")
        target = head.strip()
        if not target or any(ch.isspace() for ch in target):
            raise ValueError(f"{path}:{number}: target must be one path without spaces")
        try:
            parts = shlex.split(tail, comments=True)
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: {exc}") from exc
        if not parts:
            raise ValueError(f"{path}:{number}: missing source file")
        if target in seen:
            raise ValueError(f"{path}:{number}: duplicate target '{target}'")
        seen.add(target)
        targets.append((target, parts[0], parts[1:]))
    if not targets:
        raise ValueError(f"{path}: no build targets")
    return targets


def build_target(manifest_dir: Path, target: str, source: str, options):
    """Compile one target with bounce. Return True on success."""
    out = manifest_dir / target
    src = manifest_dir / source
    compiler = ROOT / "subprojects" / "compiler" / "bounce.rill"
    if not compiler.exists():
        print(
            "ball-build: missing compiler; run git submodule update --init --recursive",
            file=sys.stderr,
        )
        return False
    if not src.exists():
        print(f"ball-build: target '{target}': source not found: {source}", file=sys.stderr)
        return False
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"ball-build: target '{target}': cannot create output directory: {exc}", file=sys.stderr)
        return False
    cmd = (
        [sys.executable, str(ROOT / "ball"), str(compiler), "--native", str(out)]
        + list(options)
        + [str(src)]
    )
    result = subprocess.run(
        cmd,
        cwd=manifest_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        print(f"ball-build: target '{target}' failed", file=sys.stderr)
        if result.stdout:
            sys.stderr.write(result.stdout)
        if result.stderr:
            sys.stderr.write(result.stderr)
        return False
    print(f"built {target}")
    return True


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    manifest = None
    show_list = False
    selected = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("-h", "--help"):
            sys.stdout.write(USAGE)
            return 0
        if arg == "--file":
            if i + 1 >= len(args):
                print("ball-build: --file needs a path", file=sys.stderr)
                return 2
            manifest = Path(args[i + 1])
            i += 2
            continue
        if arg == "--list":
            show_list = True
            i += 1
            continue
        if arg.startswith("-"):
            print(f"ball-build: unknown option '{arg}'", file=sys.stderr)
            return 2
        selected.append(arg)
        i += 1
    if manifest is None:
        manifest = Path("ball.build")
    manifest = manifest.resolve()
    try:
        targets = parse_manifest(manifest)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"ball-build: {exc}", file=sys.stderr)
        return 1
    manifest_dir = manifest.parent
    by_target = {target: (source, options) for target, source, options in targets}
    if show_list:
        for target, source, options in targets:
            extra = " " + " ".join(options) if options else ""
            print(f"{target} = {source}{extra}")
        return 0
    names = selected or [target for target, _, _ in targets]
    unknown = [name for name in names if name not in by_target]
    if unknown:
        print(f"ball-build: unknown target '{unknown[0]}'", file=sys.stderr)
        return 1
    ok = True
    for name in names:
        source, options = by_target[name]
        if not build_target(manifest_dir, name, source, options):
            ok = False
            break
    return 0 if ok else 1
