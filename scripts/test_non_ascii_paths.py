#!/usr/bin/env python3
"""A repo folder with non-ASCII characters resolves to itself, not to a mis-decoded twin (git prints UTF-8)."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "scripts" / "state"


class NonAsciiPaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / "Proj \u2014 \u00fc"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def test_init_writes_into_the_real_repo(self):
        r = subprocess.run([sys.executable, str(STATE / "state_manager.py"), "init", "--repo", str(self.repo)],
                           capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.repo / "STATE.md").is_file(), r.stdout)
        self.assertEqual([p.name for p in self.base.iterdir()], [self.repo.name])

    def test_markers_check_sees_the_repo(self):
        spec = importlib.util.spec_from_file_location("markers_check", ROOT / "hooks" / "markers-check.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod._git_root(self.repo), self.repo)


if __name__ == "__main__":
    unittest.main()
