"""Photorealistic pictures of the sensor head: board, open assembly and section.

FreeCAD meshes the mechanical parts (head.py --mesh), KiCad 10 exports the board with copper, mask and silkscreen,
scene.py renders both with Blender Cycles.
Usage: python hardware/v1/sensor-head/tools/render.py [view ...]     writes renders/*.jpg
Environment: BLENDER, KICAD10_CLI, FREECADPY, RENDER_MESH=<folder> reuses the meshes of an earlier run, RENDER_SAMPLES (96), RENDER_PERCENT (75).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HEAD = Path(__file__).resolve().parents[1]
LOCAL = Path(os.environ['LOCALAPPDATA']) / 'Programs'
CLI = os.environ.get('KICAD10_CLI', r'C:\Program Files\KiCad\10.0\bin\kicad-cli.exe')
BLENDER = os.environ.get('BLENDER', str(Path.home() / 'Tools/blender-5.3.1-windows-x64/blender.exe'))
FREECAD = os.environ.get('FREECADPY', str(LOCAL / 'FreeCAD 26.3/bin/python.exe'))
MODELS = LOCAL / 'KiCad 8.0.9/share/kicad/3dmodels'

if __name__ == '__main__':
    reuse = os.environ.get('RENDER_MESH')
    MESH = Path(reuse) if reuse else Path(tempfile.mkdtemp(prefix='sensor-head-mesh-'))    # new folder: no stale parts
    print('meshes in', MESH, flush=True)
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    if not reuse:
        subprocess.run([FREECAD, str(HEAD / 'tools/head.py'), '--mesh', str(MESH)], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([CLI, 'pcb', 'export', 'glb', '--force', '--subst-models', '--user-origin', '100x100mm', '-D', f'KICAD8_3DMODEL_DIR={MODELS}',
                        '--include-tracks', '--include-pads', '--include-zones', '--include-silkscreen', '--include-soldermask',
                        '-o', str(MESH / 'board.glb'), str(HEAD / 'board/sensor-head.kicad_pcb')], check=True, stdout=subprocess.DEVNULL)
    out = HEAD / 'renders'
    out.mkdir(exist_ok=True)
    os.environ.setdefault('RENDER_PERCENT', '75')
    sys.exit(subprocess.run([BLENDER, '-b', '--factory-startup', '--python-exit-code', '1', '-P', str(HEAD / 'tools/scene.py'), '--', str(MESH), str(out),
                             os.environ.get('RENDER_SAMPLES', '96'), *sys.argv[1:]]).returncode)
