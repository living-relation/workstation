"""find_python (hooks/git/state-hook-lib.sh, also used by hooks/run-py.sh) never hangs on a Python that does not answer.

Found 2026-12-22 on a Windows Server PC: a Microsoft Store placeholder python3 in
AppData\\Local\\Microsoft\\WindowsApps came first on PATH and never returned, so every git commit, switch
and pull hung with no message. The finder now tries python, py -3, python3 in PATH folders outside
WindowsApps first, WindowsApps last, and puts a time limit on each try.
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "hooks" / "git" / "state-hook-lib.sh"
RUN_PY = ROOT / "hooks" / "run-py.sh"

HANG = "#!/bin/sh\nexec /bin/sleep 60\n"
FAIL = "#!/bin/sh\nexit 1\n"


def make_exe(folder, name, body):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(body)
    path.chmod(0o755)
    return path


@unittest.skipIf(os.name == "nt" or not Path("/bin/sleep").exists(), "needs POSIX exec and /bin/sleep")
class FindPythonTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.store = self.tmp / "AppData" / "Local" / "Microsoft" / "WindowsApps"
        self.real = self.tmp / "AppData" / "Local" / "Python" / "bin"
        self.real.mkdir(parents=True)
        (self.real / "python").symlink_to(sys.executable)
        # Folder with only the tools the hook needs besides sh builtins (sleep for the wait loop).
        self.tools = self.tmp / "tools"
        self.tools.mkdir()
        (self.tools / "sleep").symlink_to("/bin/sleep")

    def tearDown(self):
        self._tmp.cleanup()

    def find(self, path_dirs, secs="2"):
        env = {"PATH": os.pathsep.join(str(d) for d in path_dirs), "WORKSTATION_PY_PROBE_SECS": secs}
        script = f'. "{LIB}"; if find_python; then echo "FOUND $PY_EXE $PY_ARGS"; else echo NONE; fi'
        start = time.monotonic()
        out = subprocess.run(["/bin/sh", "-c", script], env=env, capture_output=True, text=True, timeout=30)
        return out, time.monotonic() - start

    def test_store_placeholder_ahead_of_real_python_is_skipped_without_waiting(self):
        make_exe(self.store, "python3", HANG)
        make_exe(self.store, "python", HANG)
        out, took = self.find([self.store, self.real, self.tools])
        self.assertEqual(out.stdout.strip(), f"FOUND {self.real / 'python'}")
        self.assertLess(took, 1.5, "a regular Python must be found before any WindowsApps entry is tried")

    def test_hanging_python_is_stopped_at_the_time_limit(self):
        make_exe(self.store, "python3", HANG)
        out, took = self.find([self.store, self.tools], secs="1")
        self.assertEqual(out.stdout.strip(), "NONE")
        self.assertIn("did not answer within 1s", out.stderr)
        self.assertLess(took, 6)

    def test_hanging_python_outside_windowsapps_is_stopped_too(self):
        odd = make_exe(self.tmp / "odd", "python", HANG).parent
        out, took = self.find([odd, self.real, self.tools], secs="1")
        self.assertEqual(out.stdout.strip(), f"FOUND {self.real / 'python'}")
        self.assertLess(took, 6)

    def test_python_that_fails_the_check_is_skipped(self):
        bad = make_exe(self.tmp / "py2", "python", FAIL).parent
        out, _ = self.find([bad, self.real, self.tools])
        self.assertEqual(out.stdout.strip(), f"FOUND {self.real / 'python'}")

    def test_real_store_python_in_windowsapps_still_works(self):
        self.store.mkdir(parents=True)
        (self.store / "python3").symlink_to(sys.executable)
        out, _ = self.find([self.store, self.tools])
        self.assertEqual(out.stdout.strip(), f"FOUND {self.store / 'python3'}")

    def test_py_launcher_gets_dash_3(self):
        launcher = self.tmp / "launcher"
        make_exe(launcher, "py", f'#!/bin/sh\n[ "$1" = -3 ] || exit 1\nshift\nexec "{sys.executable}" "$@"\n')
        out, _ = self.find([launcher, self.tools])
        self.assertEqual(out.stdout.strip(), f"FOUND {launcher / 'py'} -3")

    def test_run_py_launcher_skips_the_placeholder(self):
        make_exe(self.store, "python3", HANG)
        hook = self.tmp / "hook.py"
        hook.write_text("import sys\nprint('ran', sys.argv[1])\nsys.exit(2)\n")
        env = {"PATH": os.pathsep.join(str(d) for d in (self.store, self.real, self.tools)),
               "WORKSTATION_PY_PROBE_SECS": "2"}
        out = subprocess.run(["/bin/sh", str(RUN_PY), str(hook), "x"], env=env, capture_output=True, text=True,
                             timeout=30)
        self.assertEqual(out.stdout.strip(), "ran x")
        self.assertEqual(out.returncode, 2)

    def test_run_py_without_python_exits_0_quietly(self):
        hook = self.tmp / "hook.py"
        hook.write_text("raise SystemExit(2)\n")
        out = subprocess.run(["/bin/sh", str(RUN_PY), str(hook)], env={"PATH": str(self.tools)},
                             capture_output=True, text=True, timeout=30)
        self.assertEqual((out.returncode, out.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
