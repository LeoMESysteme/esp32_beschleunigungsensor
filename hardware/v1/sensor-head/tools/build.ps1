# Regenerate, check and export the sensor head: board, mechanics, cable simulation and figures.
# Usage: powershell -ExecutionPolicy Bypass -File hardware/v1/sensor-head/tools/build.ps1 [-Quick]
# -Quick stops after the board checks. The renders run separately: python tools/render.py
# Needs KiCad 8.0.9 and FreeCAD 26.3 (user-local installs) and Python with numpy and scipy (.venv or $env:SCIPY_PYTHON).
# Keep this file ASCII-only: Windows PowerShell 5.1 reads BOM-less files with the ANSI code page.
param([switch]$Quick)
$ErrorActionPreference = 'Stop'

$tools = $PSScriptRoot
$head = Split-Path $tools -Parent
$repo = Split-Path (Split-Path (Split-Path $head -Parent) -Parent) -Parent
$kicad = Join-Path $env:LOCALAPPDATA 'Programs\KiCad 8.0.9'
$python = Join-Path $kicad 'bin\python.exe'
$cli = Join-Path $kicad 'bin\kicad-cli.exe'
$freecad = Join-Path $env:LOCALAPPDATA 'Programs\FreeCAD 26.3\bin\python.exe'
$scipy = $env:SCIPY_PYTHON
if (-not $scipy) { $scipy = Join-Path $repo '.venv\Scripts\python.exe' }
$build = $env:SENSOR_HEAD_BUILD
if (-not $build) { $build = Join-Path $env:TEMP 'sensor-head-build' }
$env:PCB_V1_BUILD = $build
$env:KICAD8_3DMODEL_DIR = Join-Path $kicad 'share\kicad\3dmodels'
$env:PYTHONDONTWRITEBYTECODE = '1'
New-Item -ItemType Directory -Force $build | Out-Null

function Invoke-Step([string]$Name, [scriptblock]$Block) {
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "$Name failed with exit code $LASTEXITCODE" }
    Write-Host "ok  $Name"
}

$sch = Join-Path $head 'board\sensor-head.kicad_sch'
$pcb = Join-Path $head 'board\sensor-head.kicad_pcb'
$net = Join-Path $build 'sensor-head.xml'
Invoke-Step 'schematic and board generation' { & $python (Join-Path $tools 'board.py') | Out-Null }
Invoke-Step 'ERC' { & $cli sch erc --exit-code-violations -o (Join-Path $build 'erc.rpt') $sch | Out-Null }
Invoke-Step 'DRC with schematic parity' { & $cli pcb drc --schematic-parity --exit-code-violations -o (Join-Path $build 'drc.rpt') $pcb | Out-Null }
Invoke-Step 'netlist' { & $cli sch export netlist --format kicadxml -o $net $sch | Out-Null }
Invoke-Step 'pinout, contact, land pattern and limit checks' { & $python (Join-Path $tools 'check.py') $net }
Invoke-Step 'schematic PDF' { & $cli sch export pdf -o (Join-Path $head 'board\sensor-head.pdf') $sch | Out-Null }
Invoke-Step 'schematic SVG' { & $cli sch export svg -e -o (Join-Path $head 'board') $sch | Out-Null }
Move-Item -Force (Join-Path $head 'board\sensor-head.svg') (Join-Path $head 'board\schematic.svg')
Invoke-Step 'layout figure' { & $python (Join-Path $tools 'layout_figure.py') | Out-Null }
Invoke-Step 'board STEP' { & $cli pcb export step --force --subst-models --user-origin 100x100mm -o (Join-Path $head 'board\sensor-head.step') $pcb | Out-Null }
if (-not $Quick) {
    Invoke-Step 'head model, fit, drawing and section' { & $freecad (Join-Path $tools 'head.py') | Out-Null }
    Invoke-Step 'strain from tightening' { & $scipy (Join-Path $tools 'strain.py') | Out-Null }
    Invoke-Step 'cable simulation' { & $scipy (Join-Path $tools 'spi_cable.py') | Out-Null }
}
Write-Host "Done. Reports are in $build"
