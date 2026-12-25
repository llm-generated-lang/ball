"""Host interface for BALL programs.

The core language is pure.  A BALL program gets arguments, files, bytes, and
terminal events only through the host builtins backed by this class.  The
same interface is used by the Python reference CLI; it is documented in the
main README.

The terminal helpers are POSIX-only (termios).  The C bootstrap does not yet
provide this host interface.
"""

import ctypes
import os
import platform
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import tty
from pathlib import Path

ALT_ON = "\x1b[?1049h\x1b[?7l\x1b[2J\x1b[H"
ALT_OFF = "\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l"

KEY_SEQUENCES = {
    b"[A": "up",
    b"[B": "down",
    b"[C": "right",
    b"[D": "left",
    b"[H": "home",
    b"[F": "end",
    b"OH": "home",
    b"OF": "end",
    b"[1~": "home",
    b"[7~": "home",
    b"[4~": "end",
    b"[8~": "end",
    b"[3~": "delete",
    b"[5~": "pageup",
    b"[6~": "pagedown",
}


class Host:
    """Arguments, file and byte I/O, exit status, and a raw terminal."""

    def __init__(self, argv=None):
        self.argv = list(argv or [])
        machine = platform.machine().lower()
        self.arch = "x86_64" if machine in ("x86_64", "amd64") else machine
        self.exit_code = 0
        self.suppress_final = False
        self._raw_active = False
        self._term_fd = None
        self._term_old = None
        self._last_size = None

    # -- flags and exit -----------------------------------------------------

    @staticmethod
    def _flag(value):
        return value != 0

    def set_exit(self, code):
        self.exit_code = int(code)
        self.suppress_final = True
        return 0

    # -- text and bytes -----------------------------------------------------

    def read_stdin_text(self, flag):
        if not self._flag(flag):
            return ""
        return sys.stdin.read()

    def read_text(self, flag, path, default):
        if not self._flag(flag):
            return default
        try:
            return Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return default

    def write_text(self, flag, path, text):
        if not self._flag(flag):
            return 0
        try:
            Path(path).write_text(text, encoding="utf-8")
        except (OSError, UnicodeError):
            return 0
        return 1

    def exists(self, path):
        try:
            return 1 if Path(path).exists() else 0
        except OSError:
            return 0

    def chmod(self, flag, path, mode):
        if not self._flag(flag):
            return 0
        try:
            os.chmod(path, mode)
        except OSError:
            return 0
        return 1

    def mkdir(self, flag, path):
        if not self._flag(flag):
            return 0
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
        except OSError:
            return 0
        return 1

    def stdout(self, flag, text):
        if self._flag(flag) and text:
            sys.stdout.write(text)
            sys.stdout.flush()
        return 0

    def stderr(self, flag, text):
        if self._flag(flag) and text:
            sys.stderr.write(text)
            sys.stderr.flush()
        return 0

    def read_bytes(self, flag, source):
        if not self._flag(flag):
            return []
        if source == "-":
            data = sys.stdin.buffer.read()
        else:
            data = Path(source).read_bytes()
        return list(data)

    def write_bytes(self, flag, target, data):
        if not self._flag(flag):
            return 0
        payload = bytes(data)
        if target == "-":
            sys.stdout.buffer.write(payload)
            sys.stdout.buffer.flush()
        else:
            Path(target).write_bytes(payload)
        return 1

    def native_runtime(self, flag):
        """Bytes of the native runtime used for self-hosted executables."""
        if not self._flag(flag):
            return []
        path = Path(__file__).resolve().parent.parent / "subprojects" / "compiler" / "native_runtime"
        return list(path.read_bytes())

    def link_runtime(self, flag, libraries, cxx):
        """Build a native runtime and link it against the given libraries."""
        if not self._flag(flag):
            return []
        root = Path(__file__).resolve().parent.parent
        ballc_dir = root / "subprojects" / "compiler" / "ballc"
        source = ballc_dir / "ballc.c"
        banned = ballc_dir / "banned.h"
        include = ballc_dir
        cc = os.environ.get("CC", "cc")
        linker = os.environ.get("CXX", "c++") if self._flag(cxx) else cc
        csrc_marker = b"\nRILL_NATIVE_CSRC_V1\n"
        banned_marker = b"\nRILL_NATIVE_BANNED_V1\n"
        with tempfile.TemporaryDirectory(prefix="ball-link-") as td:
            td = Path(td)
            obj = td / "runtime.o"
            exe = td / "runtime"
            compile_cmd = [
                cc, "-std=c11", "-O2", "-march=native",
                "-DRILL_NATIVE_RUNTIME", "-I", str(include),
                "-c", str(source), "-o", str(obj),
            ]
            try:
                subprocess.run(compile_cmd, check=True, capture_output=True)
            except (OSError, subprocess.CalledProcessError):
                return []
            link_cmd = [linker, "-no-pie", "-o", str(exe), str(obj), "-lm", "-ldl", "-rdynamic"]
            for lib in libraries:
                if "/" in lib or lib.endswith((".a", ".so")):
                    link_cmd.append(lib)
                else:
                    link_cmd.append("-l" + lib)
            try:
                subprocess.run(link_cmd, check=True, capture_output=True)
                payload = (
                    exe.read_bytes()
                    + csrc_marker
                    + source.read_bytes()
                    + banned_marker
                    + banned.read_bytes()
                )
                return list(payload)
            except (OSError, subprocess.CalledProcessError):
                return []

    def native_compile(self, flag, source):
        """Compile BALL source to a native executable and return its bytes."""
        if not self._flag(flag):
            return b""
        root = Path(__file__).resolve().parent.parent
        ballc_dir = root / "subprojects" / "compiler" / "ballc"
        ballc = ballc_dir / "ballc"
        runtime = root / "subprojects" / "compiler" / "native_runtime"
        if not ballc.exists():
            subprocess.run(
                ["make", "-C", str(ballc_dir), "ballc"],
                check=True,
                capture_output=True,
            )
        with tempfile.TemporaryDirectory(prefix="ball-native-") as td:
            td = Path(td)
            src = td / "program.rill"
            out = td / "program"
            src.write_text(source, encoding="utf-8")
            subprocess.run(
                [str(ballc), "--native-compile", str(runtime),
                 str(src), str(out)],
                check=True,
                capture_output=True,
            )
            return out.read_bytes()

    def native_compile_linked(self, flag, source, libraries, cxx):
        """Compile BALL source to a native executable with linked libraries."""
        if not self._flag(flag):
            return b""
        runtime = bytes(int(x) for x in self.link_runtime(1, libraries, cxx))
        root = Path(__file__).resolve().parent.parent
        ballc_dir = root / "subprojects" / "compiler" / "ballc"
        ballc = ballc_dir / "ballc"
        if not ballc.exists():
            subprocess.run(
                ["make", "-C", str(ballc_dir), "ballc"],
                check=True,
                capture_output=True,
            )
        with tempfile.TemporaryDirectory(prefix="ball-native-") as td:
            td = Path(td)
            src = td / "program.rill"
            rt = td / "runtime"
            out = td / "program"
            src.write_text(source, encoding="utf-8")
            rt.write_bytes(runtime)
            subprocess.run(
                [str(ballc), "--native-compile", str(rt),
                 str(src), str(out)],
                check=True,
                capture_output=True,
            )
            return out.read_bytes()

    @staticmethod
    def c_call_num(name, args):
        """Call a C function with double arguments and a double result."""
        process = ctypes.CDLL(None)
        try:
            fn = getattr(process, name)
        except AttributeError:
            for lib in (
                "libm.so.6", "libc.so.6", "libstdc++.so.6",
                "libncursesw.so.6", "libncurses.so.6", "libtinfo.so.6",
            ):
                try:
                    fn = getattr(ctypes.CDLL(lib), name)
                    break
                except (OSError, AttributeError):
                    fn = None
            if fn is None:
                raise OSError(f"unknown C function '{name}'") from None
        fn.restype = ctypes.c_double
        fn.argtypes = [ctypes.c_double] * len(args)
        return float(fn(*[float(a) for a in args]))

    @staticmethod
    def c_call_int(name, args):
        """Call a C function with integer, pointer-number, or string arguments."""
        process = ctypes.CDLL(None)
        try:
            fn = getattr(process, name)
        except AttributeError:
            fn = None
            for lib in (
                "libc.so.6", "libm.so.6", "libstdc++.so.6",
                "libncursesw.so.6", "libncurses.so.6", "libtinfo.so.6",
            ):
                try:
                    fn = getattr(ctypes.CDLL(lib), name)
                    break
                except (OSError, AttributeError):
                    fn = None
            if fn is None:
                raise OSError(f"unknown C function '{name}'") from None
        fn.restype = ctypes.c_long
        fn.argtypes = [
            ctypes.c_char_p if isinstance(a, str) else ctypes.c_long
            for a in args
        ]
        values = [a.encode("utf-8") if isinstance(a, str) else int(a) for a in args]
        return float(fn(*values))

    # -- terminal -----------------------------------------------------------

    def term_enter(self, flag=1):
        if not self._flag(flag):
            return 0
        if self._raw_active:
            return 0
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise OSError("standard input and output must be a terminal")
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        tty.setraw(fd)
        try:
            sys.stdout.write(ALT_ON)
            sys.stdout.flush()
        except OSError:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            raise
        self._raw_active = True
        self._term_fd = fd
        self._term_old = old
        self._last_size = self.term_size()
        return 0

    def term_leave(self, flag=1):
        if not self._flag(flag):
            return 0
        self._leave()
        return 0

    def _leave(self):
        if not self._raw_active:
            return
        fd = self._term_fd
        old = self._term_old
        self._raw_active = False
        self._term_fd = None
        self._term_old = None
        try:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        finally:
            try:
                sys.stdout.write(ALT_OFF)
                sys.stdout.flush()
            except OSError:
                pass

    def close(self):
        try:
            self._leave()
        except (OSError, termios.error):
            pass

    @staticmethod
    def term_size():
        cols, rows = shutil.get_terminal_size((80, 24))
        return max(rows, 4), max(cols, 20)

    def term_key(self, flag=1):
        if not self._flag(flag):
            return ""
        if not self._raw_active:
            raise OSError("term_key needs term_enter first")
        fd = self._term_fd
        while True:
            ready, _, _ = select.select([fd], [], [], 0.2)
            if not ready:
                now = self.term_size()
                if self._last_size is None:
                    self._last_size = now
                elif now != self._last_size:
                    self._last_size = now
                    return "resize"
                continue
            key = self._read_key(fd)
            self._last_size = self.term_size()
            return key

    def _read_key(self, fd):
        while True:
            try:
                first = os.read(fd, 1)
            except InterruptedError:
                continue
            if not first:
                raise OSError("terminal input closed")
            break
        code = first[0]

        if code == 0x1B:
            seq = b""
            while len(seq) < 4:
                ready, _, _ = select.select([fd], [], [], 0.02)
                if not ready:
                    break
                seq += os.read(fd, 1)
                if seq.endswith(b"~"):
                    break
                if len(seq) >= 2 and seq[:1] in (b"[", b"O") and seq[-1:].isalpha():
                    break
            return KEY_SEQUENCES.get(seq, "escape")

        if code in (13, 10):
            return "enter"
        if code in (127, 8):
            return "backspace"
        if code == 9:
            return "tab"
        if code < 32:
            if 1 <= code <= 26:
                return "ctrl-" + chr(code + 96)
            return "unknown"
        if code >= 0xC0:
            length = 2 if code < 0xE0 else 3 if code < 0xF0 else 4 if code < 0xF8 else 1
            data = first
            while len(data) < length:
                ready, _, _ = select.select([fd], [], [], 0.05)
                if not ready:
                    break
                data += os.read(fd, 1)
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError:
                return "unknown"
        return chr(code)
