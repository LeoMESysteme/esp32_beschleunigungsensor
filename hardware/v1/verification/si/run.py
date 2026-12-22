"""Run the signal and power integrity check of the V1 boards in one command:

    .venv\\Scripts\\python.exe hardware/v1/verification/si/run.py [--resolve]

1. extract_boards.py under the KiCad 8.0.9 Python dumps both boards to out/rev-a-boards.json
   (pcbnew.LoadBoard, read-only, never saved).
2. rev_a.py computes paths, reference planes, impedance, crosstalk, transients, the SPI
   timing budget and the power path, and writes out/rev-a.json.
   --resolve repeats the 2D field solutions (about 1 min) instead of using out/fieldsolve.json.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
kicad = Path(os.environ.get('KICAD_PYTHON', Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'KiCad 8.0.9' / 'bin' / 'python.exe'))
subprocess.run([str(kicad), str(HERE / 'extract_boards.py'), '--rev-a'], check=True, cwd=HERE)
subprocess.run([sys.executable, str(HERE / 'rev_a.py'), '--rev-a'] + sys.argv[1:], check=True, cwd=HERE)
