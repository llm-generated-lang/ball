"""Tests for the three BALL subprojects, all run through the BALL CLI."""

import fcntl
import os
import pty
import random
import re
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BALL = [sys.executable, str(ROOT / "ball")]
WIDE_TEXT = (
    "你好，这是对基于 BALL 的文本编辑器 Rill 的测试，"
    "该编辑器是参照 AEE（又名 Another Easy Editor）设计的。"
)


def display_width(text):
    return sum(
        2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        for ch in text
    )


def run_subproject(script, args=(), input_bytes=None, timeout=45):
    cmd = BALL + [str(ROOT / "subprojects" / script)] + list(args)
    return subprocess.run(
        cmd,
        cwd=ROOT,
        input=input_bytes,
        capture_output=True,
        timeout=timeout,
    )


class TestInLangCompiler(unittest.TestCase):
    def compile(self, source, *extra):
        return run_subproject(
            "compiler/bounce.rill", list(extra) + [source], timeout=30
        )

    def test_valid_expressions(self):
        cases = {
            "1 + 2 * 3": 7,
            "(1 + 2) * 3": 9,
            "10 / 4": 2.5,
            "1 / 0": 0,
            "7 % 4": 3,
            "1 % 0": 0,
            "-3 + 5": 2,
            "- -2": 2,
            "2 * -3 + 10": 4,
            "-(2 + 3) * 4": -20,
            "2 - -3": 5,
            "1 + 2 * (3 - 5)": -3,
            "((2))": 2,
            "1.5 * 2": 3,
            "1.25 / .5": 2.5,
            "8 / 2 / 2": 2,
            "1 - 2 - 3": -4,
            "10 % 3 * 2 + 1": 3,
            "-10 / -2": 5,
            "2 * (3 + 4) - 5": 9,
            "\t ( 4 + 6 ) \n / 2 ": 5,
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                result = self.compile(source)
                out = result.stdout.decode("utf-8")
                err = result.stderr.decode("utf-8")
                self.assertEqual(result.returncode, 0, err)
                self.assertIn(f"value: {expected}\n", out, out)
                self.assertIn("bytecode:\n", out)

    def test_bytecode_for_precedence(self):
        result = self.compile("1 + 2 * 3")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(
            result.stdout.decode("utf-8"),
            "bytecode:\n  push 1\n  push 2\n  push 3\n  *\n  +\nvalue: 7\n",
        )

    def test_bytecode_for_unary_minus(self):
        result = self.compile("2 * -3 + 10", "--code-only")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(
            result.stdout.decode("utf-8"),
            "push 2\npush 3\nneg\n*\npush 10\n+\n",
        )

    def test_invalid_expressions(self):
        invalid = [
            "",
            " ",
            "1 +",
            "* 2",
            "(1 + 2",
            "1 + 2)",
            "1 2",
            "1 + * 2",
            "()",
            "(1+)",
            "1 + @",
            "1..2",
            ".",
            "1.2.3",
            "+",
            "-",
            "( )",
            "1 (2)",
            "1 + (2))",
        ]
        for source in invalid:
            with self.subTest(source=source):
                result = self.compile(source)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                self.assertIn("invalid expression", result.stderr.decode("utf-8"))

    def test_cli(self):
        result = self.compile("1 + 2 * 3")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(
            result.stdout.decode("utf-8"),
            "bytecode:\n  push 1\n  push 2\n  push 3\n  *\n  +\nvalue: 7\n",
        )

        code_only = self.compile("1 + 2 * 3", "--code-only")
        self.assertEqual(code_only.returncode, 0, code_only.stderr.decode())
        self.assertEqual(
            code_only.stdout.decode("utf-8"),
            "push 1\npush 2\npush 3\n*\n+\n",
        )

        bad = self.compile("1 +")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("invalid expression", bad.stderr.decode("utf-8"))

        piped = run_subproject(
            "compiler/bounce.rill", ["-"], input_bytes=b"7 % 4 + 1\n", timeout=30
        )
        self.assertEqual(piped.returncode, 0, piped.stderr.decode())
        self.assertIn("value: 4\n", piped.stdout.decode("utf-8"))

        missing = run_subproject("compiler/bounce.rill", [], timeout=30)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("missing expression", missing.stderr.decode("utf-8"))

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_self_hosted_native_binary(self):
        source = str(ROOT / "subprojects" / "compiler" / "bounce.rill")
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            stage1 = td / "stage1"
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(stage1), source],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(result.stdout, b"")
            data = stage1.read_bytes()
            self.assertEqual(data[:4], b"\x7fELF")
            self.assertEqual(struct.unpack_from("<H", data, 18)[0], 62)
            self.assertTrue(os.access(stage1, os.X_OK))

            run = subprocess.run(
                [str(stage1), "1 + 2 * 3"], capture_output=True, timeout=30
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(b"value: 7\n", run.stdout)

            stage2 = td / "stage2"
            again = subprocess.run(
                [str(stage1), "--native", str(stage2), source],
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(again.stdout, b"")
            self.assertEqual(stage1.read_bytes(), stage2.read_bytes())

            run = subprocess.run(
                [str(stage2), "10 / 4"], capture_output=True, timeout=30
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(b"value: 2.5\n", run.stdout)

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_ballc_bootstraps_bounce_and_rill(self):
        ballc_dir = ROOT / "subprojects" / "compiler" / "ballc"
        source = str(ROOT / "subprojects" / "compiler" / "bounce.rill")
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            built = subprocess.run(
                ["make", "-C", str(ballc_dir), "ballc"],
                cwd=ROOT,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(built.returncode, 0, built.stderr.decode())
            ballc = str(ballc_dir / "ballc")
            stage1 = td / "bounce1"
            stage2 = td / "bounce2"
            make1 = subprocess.run(
                [ballc, source, "--native", str(stage1), source],
                cwd=ROOT,
                capture_output=True,
                timeout=90,
            )
            self.assertEqual(make1.returncode, 0, make1.stderr.decode())
            run = subprocess.run([str(stage1), "1 + 2 * 3"], capture_output=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(b"value: 7\n", run.stdout)
            make2 = subprocess.run(
                [str(stage1), "--native", str(stage2), source],
                cwd=ROOT,
                capture_output=True,
                timeout=90,
            )
            self.assertEqual(make2.returncode, 0, make2.stderr.decode())
            self.assertEqual(stage1.read_bytes(), stage2.read_bytes())
            rill = td / "rill"
            make_rill = subprocess.run(
                [ballc, source, "--native", str(rill),
                 str(ROOT / "subprojects" / "editor" / "rill.rill")],
                cwd=ROOT,
                capture_output=True,
                timeout=90,
            )
            self.assertEqual(make_rill.returncode, 0, make_rill.stderr.decode())
            self.assertEqual(rill.read_bytes()[:4], b"\x7fELF")

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_c_call_int_and_curses_header(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            program = td / "ffi.rill"
            out = td / "ffi"
            program.write_text(
                'c_call_int("strlen", ["hello"]) + c_call_int("abs", [-7])\n'
            )
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(out), str(program)],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"12")

            curses_program = td / "curses.rill"
            curses_out = td / "curses"
            curses_program.write_text(
                "def win = initscr(1)\n"
                "def w = keypad(win, 1)\n"
                "def h = getmaxy(win)\n"
                "def wd = getmaxx(win)\n"
                "def e = endwin(1)\n"
                "[h, wd]\n"
            )
            result = run_subproject(
                "compiler/bounce.rill",
                [
                    "--native", str(curses_out), "--header",
                    "subprojects/compiler/headers/curses.rillh",
                    str(curses_program),
                ],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertTrue(os.access(curses_out, os.X_OK))

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_linker_and_rillh_headers(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            program = td / "prog.rill"
            out = td / "prog"

            program.write_text("pow(2, 3) + sin(0)\n", encoding="utf-8")
            result = run_subproject(
                "compiler/bounce.rill",
                [
                    "--native", str(out), "--header",
                    "subprojects/compiler/headers/math.rillh", str(program),
                ],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"8")

            lib_c = td / "lib.c"
            lib_so = td / "libtriple.so"
            header = td / "triple.h"
            rillh = td / "triple.rillh"
            lib_c.write_text("double triple(double x) { return x * 3.0; }\n")
            header.write_text("extern double triple(double x);\n")
            subprocess.run(
                ["cc", "-shared", "-fPIC", "-O2", str(lib_c), "-o", str(lib_so)],
                check=True,
                capture_output=True,
            )
            made = run_subproject(
                "compiler/rillh.rill",
                ["--link", str(lib_so), str(header), str(rillh)],
            )
            self.assertEqual(made.returncode, 0, made.stderr.decode())
            self.assertIn(b"# rillh-link:", rillh.read_bytes())
            program.write_text("triple(14)\n", encoding="utf-8")
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(out), "--header", str(rillh), str(program)],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"42")

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_native_include_directives(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            lib = td / "lib.rill"
            lib.write_text("def twice = fn(x) => x * 2\n")
            math_header = ROOT / "subprojects" / "compiler" / "headers" / "math.rillh"
            main = td / "main.rill"
            main.write_text(
                f"?include = [lib.rill, {math_header}]\n"
                "pow(twice(1), 3)\n"
            )
            out = td / "main"
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(out), str(main)],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"8")

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_native_include_search_paths(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            headers = td / "headers"
            src = td / "src"
            headers.mkdir()
            src.mkdir()
            (headers / "lib.rill").write_text("def quad = fn(x) => x * 4\n")
            infile = src / "infile.rill"
            infile.write_text(
                "?include_path = [../headers]\n?include = [lib.rill]\nquad(11)\n"
            )
            out = td / "infile"
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(out), str(infile)],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"44")

            cli_main = td / "cli.rill"
            cli_main.write_text("?include = [lib.rill]\nquad(10)\n")
            out2 = td / "cli"
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(out2), "-I", str(headers), str(cli_main)],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out2)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"40")

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_native_governor(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            gov = td / "limits.rillgov"
            gov.write_text(
                "# limits\n?malloc_limit = 100\n?thread_limit = 1\n?hardened = 1\n"
            )
            main = td / "main.rill"
            main.write_text(
                "?governor = [limits.rillgov]\n"
                "[gov_malloc(60), gov_malloc(50), gov_malloc(40),\n"
                " gov_thread_enter(1), gov_thread_enter(1),\n"
                " gov_thread_leave(1), gov_thread_enter(1),\n"
                " gov_hardened(1), gov_malloc_used(1)]\n"
            )
            out = td / "main"
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(out), str(main)],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"[1, 0, 1, 1, 0, 1, 1, 1, 100]")

            cli_main = td / "cli.rill"
            cli_main.write_text(
                "[gov_malloc(60), gov_malloc(50), gov_thread_enter(1),\n"
                " gov_thread_enter(1), gov_malloc_limit(1)]\n"
            )
            out2 = td / "cli"
            result = run_subproject(
                "compiler/bounce.rill",
                ["--native", str(out2), "--governor", str(gov), str(cli_main)],
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            run = subprocess.run([str(out2)], capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), b"[1, 0, 1, 0, 100]")

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native backend needs x86-64 Linux",
    )
    def test_native_machine_code_elf(self):
        cases = {
            "1 + 2 * 3": b"value: 7\n",
            "(1 + 2) * 3": b"value: 9\n",
            "10 / 4": b"value: 2.5\n",
            "-(2 + 3) * 4": b"value: -20\n",
            "1 / 0": b"value: 0\n",
        }
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            for index, (source, want) in enumerate(cases.items()):
                with self.subTest(source=source):
                    target = td / f"prog{index}"
                    result = run_subproject(
                        "compiler/bounce.rill",
                        ["--native", str(target), source],
                        timeout=30,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr.decode())
                    self.assertEqual(result.stdout, b"")
                    self.assertTrue(target.exists())
                    data = target.read_bytes()
                    self.assertEqual(data[:4], b"\x7fELF")
                    self.assertEqual(struct.unpack_from("<H", data, 18)[0], 62)
                    self.assertEqual(struct.unpack_from("<Q", data, 24)[0], 0x400078)
                    self.assertTrue(os.access(target, os.X_OK))
                    run = subprocess.run(
                        [str(target)], capture_output=True, timeout=10
                    )
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(run.stdout, want)

            missing = td / "missing"
            bad = run_subproject(
                "compiler/bounce.rill", ["--native", str(missing), "1 +"], timeout=30
            )
            self.assertEqual(bad.returncode, 1)
            self.assertFalse(missing.exists())
            self.assertIn("invalid expression", bad.stderr.decode("utf-8"))


class TestPacker(unittest.TestCase):
    def pack_compress(self, data):
        return run_subproject("compressor/packer.rill", ["compress", "-"], data)

    def pack_decompress(self, data):
        return run_subproject("compressor/packer.rill", ["decompress", "-"], data)

    def test_known_encodings(self):
        cases = {
            b"": b"RLP1",
            b"abc": b"RLP1\x02abc",
            b"aa": b"RLP1\x01aa",
            b"aaa": b"RLP1\xfea",
            b"aaaa": b"RLP1\xfda",
        }
        for plain, packed in cases.items():
            with self.subTest(plain=plain):
                result = self.pack_compress(plain)
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                self.assertEqual(result.stdout, packed)

        for packed, plain in [
            (b"RLP1\xffa", b"aa"),
            (b"RLP1\x81a", b"a" * 128),
            (b"RLP1", b""),
        ]:
            with self.subTest(packed=packed):
                result = self.pack_decompress(packed)
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                self.assertEqual(result.stdout, plain)

    def test_round_trip(self):
        rng = random.Random(20261223)
        samples = [
            b"",
            b"a",
            b"aa",
            b"aaa",
            b"a" * 127,
            b"a" * 128,
            b"a" * 129,
            b"a" * 300,
            b"ab" * 100,
            bytes(range(256)),
            bytes(range(256)) * 3,
            b"hello world\n" * 20,
            b"aaabbbcccddddeeefff",
            b"\x00" * 260 + bytes(range(20)),
            rng.randbytes(4096),
            rng.randbytes(37) + b"z" * 1000 + rng.randbytes(37),
        ]
        for data in samples:
            with self.subTest(size=len(data)):
                packed = self.pack_compress(data)
                self.assertEqual(packed.returncode, 0, packed.stderr.decode())
                self.assertEqual(packed.stdout[:4], b"RLP1")
                restored = self.pack_decompress(packed.stdout)
                self.assertEqual(restored.returncode, 0, restored.stderr.decode())
                self.assertEqual(restored.stdout, data)

    def test_repetitive_data_shrinks(self):
        data = b"a" * 10_000 + b"b" * 500 + b"c" * 128
        packed = self.pack_compress(data)
        self.assertEqual(packed.returncode, 0, packed.stderr.decode())
        self.assertLess(len(packed.stdout), len(data) // 10)
        restored = self.pack_decompress(packed.stdout)
        self.assertEqual(restored.returncode, 0, restored.stderr.decode())
        self.assertEqual(restored.stdout, data)

    def test_invalid_streams(self):
        cases = [
            (b"", "not a Packer file"),
            (b"RLP", "not a Packer file"),
            (b"NOPE", "not a Packer file"),
            (b"NOPE\x02abc", "not a Packer file"),
            (b"RLP1\x02ab", "truncated literal run"),
            (b"RLP1\xff", "truncated repeat run"),
            (b"RLP1\x80", "invalid control byte 128"),
            (b"RLP1\x00", "truncated literal run"),
            (b"RLP1\xfe", "truncated repeat run"),
        ]
        for data, message in cases:
            with self.subTest(data=data):
                result = self.pack_decompress(data)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                self.assertIn(message, result.stderr.decode("utf-8"))

    def test_cli_files_and_overwrite_guard(self):
        data = b"aaabbbcccd" + bytes(range(64)) * 3
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            source = td / "data.bin"
            source.write_bytes(data)
            packed = td / "data.bin.rlp"

            result = run_subproject("compressor/packer.rill", ["compress", str(source)])
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertTrue(packed.exists())

            result = run_subproject("compressor/packer.rill", ["compress", str(source)])
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"output exists", result.stderr)

            result = run_subproject("compressor/packer.rill", ["decompress", str(packed)])
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"output exists", result.stderr)
            self.assertEqual(source.read_bytes(), data)

            restored = td / "restored.bin"
            result = run_subproject(
                "compressor/packer.rill", ["decompress", str(packed), str(restored)]
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(restored.read_bytes(), data)

            result = run_subproject(
                "compressor/packer.rill", ["decompress", str(packed), str(restored)]
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"output exists", result.stderr)

            restored.write_bytes(b"old")
            result = run_subproject(
                "compressor/packer.rill",
                ["decompress", str(packed), str(restored), "--force"],
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(restored.read_bytes(), data)

            other = td / "other.rlp"
            result = run_subproject(
                "compressor/packer.rill", ["compress", str(source), str(other)]
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(other.read_bytes(), packed.read_bytes())

    def test_cli_stdio(self):
        data = b"aaabbbcccd" + bytes(range(100))
        packed = self.pack_compress(data)
        self.assertEqual(packed.returncode, 0, packed.stderr.decode())
        self.assertEqual(packed.stdout[:4], b"RLP1")
        restored = self.pack_decompress(packed.stdout)
        self.assertEqual(restored.returncode, 0, restored.stderr.decode())
        self.assertEqual(restored.stdout, data)

    def test_cli_errors(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            bad = td / "bad.rlp"
            bad.write_bytes(b"NOPE")
            result = run_subproject(
                "compressor/packer.rill", ["decompress", str(bad), "-"]
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"not a Packer file", result.stderr)

            result = run_subproject(
                "compressor/packer.rill", ["compress", str(td / "missing.bin")]
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"cannot read", result.stderr)

            result = run_subproject("compressor/packer.rill", [])
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"usage:", result.stderr)


def _pty_available():
    return (
        os.name == "posix"
        and hasattr(os, "openpty")
        and hasattr(termios, "TIOCSWINSZ")
        and shutil.which("stty") is not None
    )


@unittest.skipUnless(_pty_available(), "needs a POSIX pty")
class TestEditorTerminal(unittest.TestCase):
    def run_editor(self, args, key_chunks, timeout=12.0, command=None, cols=80):
        master, slave = pty.openpty()
        try:
            fcntl.ioctl(
                slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, cols, 0, 0)
            )
        except OSError:
            os.close(master)
            os.close(slave)
            self.skipTest("cannot set pty window size")

        env = dict(os.environ)
        env["TERM"] = "xterm-256color"
        cmd = (list(command) if command else
               BALL + [str(ROOT / "subprojects" / "editor" / "rill.rill")]) + args
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                close_fds=True,
                env=env,
                cwd=ROOT,
            )
        except OSError:
            os.close(master)
            os.close(slave)
            self.skipTest("cannot start editor on pty")
        os.close(slave)
        os.set_blocking(master, False)
        output = bytearray()

        def drain(seconds):
            end = time.time() + seconds
            while time.time() < end:
                ready, _, _ = select.select([master], [], [], 0.02)
                if not ready:
                    continue
                try:
                    chunk = os.read(master, 65536)
                except BlockingIOError:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)

        try:
            drain(0.4)
            for chunk in key_chunks:
                try:
                    os.write(master, chunk)
                except OSError:
                    break
                drain(0.12)
            deadline = time.time() + timeout
            while proc.poll() is None and time.time() < deadline:
                drain(0.05)
            if proc.poll() is None:
                proc.kill()
                proc.wait()
                returncode = None
            else:
                returncode = proc.returncode
            drain(0.15)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            os.close(master)
        return returncode, bytes(output)

    def test_open_edit_save_quit(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "note.txt"
            path.write_text("hello\nworld\n", encoding="utf-8")
            rc, output = self.run_editor(
                [str(path)],
                [b"XY", b"\x1b[F", b"Z", b"\x13", b"\x11"],
            )
            self.assertEqual(rc, 0, f"editor did not exit cleanly; output={output[-300:]!r}")
            self.assertEqual(path.read_text(encoding="utf-8"), "XYhelloZ\nworld\n")
            self.assertIn(b"\x1b[?1049h", output)
            self.assertIn(b"Saved", output)
            self.assertIn(b"\x1b[?1049l", output)

    @unittest.skipUnless(
        sys.platform.startswith("linux") and os.uname().machine in ("x86_64", "amd64"),
        "native editor needs x86-64 Linux",
    )
    def test_native_editor_opens_edits_saves(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            bounce = td / "bounce"
            editor = td / "editor"
            build = subprocess.run(
                BALL + [
                    str(ROOT / "subprojects" / "compiler" / "bounce.rill"),
                    "--native", str(bounce),
                    str(ROOT / "subprojects" / "compiler" / "bounce.rill"),
                ],
                cwd=ROOT,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(build.returncode, 0, build.stderr.decode())
            build = subprocess.run(
                [str(bounce), "--native", str(editor),
                 str(ROOT / "subprojects" / "editor" / "rill.rill")],
                cwd=ROOT,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(build.returncode, 0, build.stderr.decode())
            path = td / "note.txt"
            path.write_text("hello\nworld\n", encoding="utf-8")
            rc, output = self.run_editor(
                [str(path)],
                [b"XY", b"\x1b[F", "Привіт".encode("utf-8"), b"Z", b"\x13", b"\x11"],
                command=[str(editor)],
            )
            self.assertEqual(rc, 0, f"native editor did not exit cleanly; output={output[-300:]!r}")
            self.assertEqual(path.read_text(encoding="utf-8"), "XYhelloПривітZ\nworld\n")
            self.assertIn(b"Saved", output)
            wide_path = td / "wide.txt"
            wide_path.write_text(WIDE_TEXT, encoding="utf-8")
            for cols, want_col in ((120, display_width(WIDE_TEXT) + 1), (80, 80)):
                rc, output = self.run_editor(
                    [str(wide_path)], [b"\x1b[F", b"\x11"],
                    command=[str(editor)], cols=cols,
                )
                self.assertEqual(rc, 0, f"native editor did not exit cleanly; output={output[-300:]!r}")
                found = re.findall(rb"\x1b\[(\d+);(\d+)H\x1b\[\?25h", output)
                self.assertTrue(found, "no cursor position found")
                self.assertEqual((int(found[-1][0]), int(found[-1][1])), (4, want_col))

    def test_wide_text_cursor_at_end(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "wide.txt"
            path.write_text(WIDE_TEXT, encoding="utf-8")
            for cols, want_col in ((120, display_width(WIDE_TEXT) + 1), (80, 80)):
                with self.subTest(cols=cols):
                    rc, output = self.run_editor(
                        [str(path)], [b"\x1b[F", b"\x11"], cols=cols
                    )
                    self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
                    found = re.findall(rb"\x1b\[(\d+);(\d+)H\x1b\[\?25h", output)
                    self.assertTrue(found, "no cursor position found")
                    self.assertEqual(
                        (int(found[-1][0]), int(found[-1][1])),
                        (4, want_col),
                    )

    def test_unicode_paste_saved(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "note.txt"
            text = "Привіт, це тестова версія редактора."
            rc, output = self.run_editor(
                [str(path)],
                [text.encode("utf-8"), b"\x13", b"\x11"],
            )
            self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            self.assertIn(b"Saved", output)

    def test_unsaved_guard(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "note.txt"
            path.write_text("hello", encoding="utf-8")
            # Ctrl-Q asks to save; N discards the changes and exits.
            rc, output = self.run_editor([str(path)], [b"X", b"\x11", b"n"])
            self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
            self.assertEqual(path.read_text(encoding="utf-8"), "hello")
            self.assertIn(b"Save modified buffer", output)

    def test_quit_yes_asks_save_as_and_saves(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "new.txt"
            rc, output = self.run_editor(
                [],
                [b"abc", b"\x11", b"y", str(path).encode("utf-8") + b"\r"],
            )
            self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
            self.assertEqual(path.read_text(encoding="utf-8"), "abc")
            self.assertIn(b"Save modified buffer", output)
            self.assertIn(b"Save as:", output)

    def test_quit_yes_keeps_existing_name(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "note.txt"
            path.write_text("hello", encoding="utf-8")
            rc, output = self.run_editor(
                [str(path)], [b"X", b"\x11", b"y", b"\r"]
            )
            self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
            self.assertEqual(path.read_text(encoding="utf-8"), "Xhello")
            self.assertIn(b"Save as:", output)

    def test_rill_syntax_highlighting(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sample.rill"
            path.write_text(
                '# note\ndef x = "hi"\n42 + x\n', encoding="utf-8"
            )
            rc, output = self.run_editor([str(path)], [b"\x11"])
            self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
            self.assertIn(b"\x1b[38;5;244m# note", output)
            self.assertIn(b"\x1b[38;5;39mdef", output)
            self.assertIn(b"\x1b[38;5;114m\"hi\"", output)
            self.assertIn(b"\x1b[38;5;214m42", output)

            plain = Path(td) / "sample.txt"
            plain.write_text('# note\ndef x = "hi"\n42 + x\n', encoding="utf-8")
            rc, output = self.run_editor([str(plain)], [b"\x11"])
            self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
            self.assertNotIn(b"\x1b[38;5;39mdef", output)
            self.assertNotIn(b"\x1b[38;5;114m\"hi\"", output)

    def test_new_file_prompts_for_name_and_saves(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "new.txt"
            rc, output = self.run_editor(
                [],
                [b"abc", b"\x13", str(path).encode("utf-8") + b"\r", b"\x11"],
            )
            self.assertEqual(rc, 0, f"editor did not exit; output={output[-300:]!r}")
            self.assertTrue(path.exists(), "the file was not created by the save prompt")
            self.assertEqual(path.read_text(encoding="utf-8"), "abc")
            self.assertIn(b"File name:", output)
            self.assertIn(b"Saved", output)


if __name__ == "__main__":
    unittest.main()
