"""automode_entries (D-2026-12-19-automode-entries): offered by pc-setup, written only with --yes, merges safely."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "automode_entries.py"
WANTED = json.loads((ROOT / "templates" / "automode-entries.json").read_text(encoding="utf-8"))


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=30)


class Entries(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.settings = self.dir / "settings.json"

    def test_entries_text(self):
        self.assertIn("github.com/living-relation and github.com/research655", WANTED["environment"][0])
        self.assertIn("trust_rung 3", WANTED["allow"][0])
        self.assertIn("never an integration branch, never another person's", WANTED["allow"][1])

    def test_apply_needs_yes(self):
        r = run("apply", "--settings", str(self.settings))
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.settings.exists())

    def test_merge_keeps_existing_and_defaults(self):
        self.settings.write_text(json.dumps({
            "permissions": {"defaultMode": "auto"},
            "autoMode": {"soft_deny": ["$defaults", "Never push to main"], "allow": ["Own rule"]},
        }), encoding="utf-8")
        self.assertEqual(run("check", "--settings", str(self.settings)).returncode, 1)
        r = run("apply", "--yes", "--settings", str(self.settings))
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["permissions"], {"defaultMode": "auto"})
        self.assertEqual(data["autoMode"]["soft_deny"], ["$defaults", "Never push to main"])
        self.assertEqual(data["autoMode"]["allow"], ["$defaults", "Own rule", *WANTED["allow"]])
        self.assertEqual(data["autoMode"]["environment"], ["$defaults", *WANTED["environment"]])
        self.assertEqual(run("check", "--settings", str(self.settings)).returncode, 0)
        before = self.settings.read_text(encoding="utf-8")
        self.assertEqual(run("apply", "--yes", "--settings", str(self.settings)).returncode, 0)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), before)  # re-run adds nothing

    def test_show_marks_present(self):
        out = run("show", "--settings", str(self.settings)).stdout
        self.assertEqual(out.count("[missing]"), 3)

    def test_pc_setup_and_doctor_mention_it(self):
        skill = (ROOT / "skills" / "pc-setup" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Auto mode entries", skill)
        self.assertIn("automode_entries.py", (ROOT / "scripts" / "doctor.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
