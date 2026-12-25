"""Tests for the ball-build manifest builder."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = [sys.executable, str(ROOT / "ball-build")]


class TestBallBuild(unittest.TestCase):
    def run_build(self, cwd, *args):
        return subprocess.run(
            BUILD + list(args),
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=90,
        )

    def test_build_and_run_target(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "prog.rill").write_text("40 + 2\n", encoding="utf-8")
            (td / "ball.build").write_text(
                "# comment\nbin/prog = prog.rill\n", encoding="utf-8"
            )
            result = self.run_build(td)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("built bin/prog", result.stdout)
            exe = td / "bin" / "prog"
            self.assertTrue(exe.exists())
            run = subprocess.run([str(exe)], cwd=td, capture_output=True, text=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), "42")

    def test_select_target_and_list(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "a.rill").write_text("1 + 2\n", encoding="utf-8")
            (td / "b.rill").write_text("3 + 4\n", encoding="utf-8")
            (td / "jobs.build").write_text(
                "out/a = a.rill\nout/b = b.rill\n", encoding="utf-8"
            )
            listed = self.run_build(td, "--file", "jobs.build", "--list")
            self.assertEqual(listed.returncode, 0, listed.stderr)
            self.assertIn("out/a = a.rill", listed.stdout)
            self.assertIn("out/b = b.rill", listed.stdout)
            result = self.run_build(td, "--file", "jobs.build", "out/b")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((td / "out" / "b").exists())
            self.assertFalse((td / "out" / "a").exists())

    def test_manifest_errors(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "ball.build").write_text("out/prog prog.rill\n", encoding="utf-8")
            result = self.run_build(td)
            self.assertEqual(result.returncode, 1)
            self.assertIn("expected TARGET = SOURCE", result.stderr)
            (td / "ball.build").write_text("out/prog = missing.rill\n", encoding="utf-8")
            result = self.run_build(td)
            self.assertEqual(result.returncode, 1)
            self.assertIn("source not found", result.stderr)
            result = self.run_build(td, "nope")
            self.assertEqual(result.returncode, 1)
            self.assertIn("unknown target", result.stderr)


if __name__ == "__main__":
    unittest.main()
