"""scripts/parallel.ps1: a command that leaves a process running behind it."""
import subprocess
import sys
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "parallel.ps1"

LEFT_BEHIND = """
. '{script}'
$command = @{{ Name = 'left'; File = 'powershell.exe'; Arguments = @('-NoProfile', '-Command',
    "Start-Process ping.exe -ArgumentList '-n','60','127.0.0.1' -NoNewWindow; Write-Output done") }}
$result = (Invoke-Parallel @($command) $env:TEMP 50 1).left
"exit $($result.ExitCode)"
$result.Output
"""


@unittest.skipUnless(sys.platform == "win32", "Windows PowerShell only")
class Parallel(unittest.TestCase):
    def test_a_process_left_behind_is_stopped_and_the_output_kept(self):
        start = time.monotonic()
        # Reading the pipe to its end is the point: the process left behind holds it open.
        run = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
             LEFT_BEHIND.format(script=SCRIPT)],
            capture_output=True, text=True, timeout=90)
        self.assertLess(time.monotonic() - start, 40, run.stdout + run.stderr)
        lines = run.stdout.split("\n")
        self.assertEqual(lines[0], "exit -1", run.stdout + run.stderr)
        self.assertIn("done", lines)
        self.assertIn("left a process running behind it", lines)


if __name__ == "__main__":
    unittest.main()
