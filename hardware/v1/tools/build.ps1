# Regenerate, check and export both V1 boards.
# Usage: powershell -ExecutionPolicy Bypass -File hardware/v1/tools/build.ps1 [-Order "<seed> <net> ..."]
# Needs KiCad 8.0.9 (user-local install) and Visual Studio 2022 C++ tools for the router.
# Keep this file ASCII-only: Windows PowerShell 5.1 reads BOM-less files with the ANSI code page.
param(
    [string]$Order = ''
)
$ErrorActionPreference = 'Stop'

$tools = $PSScriptRoot
$v1 = Split-Path $tools -Parent
$repo = Split-Path (Split-Path $v1 -Parent) -Parent
$kicad = Join-Path $env:LOCALAPPDATA 'Programs\KiCad 8.0.9'
$python = Join-Path $kicad 'bin\python.exe'
$cli = Join-Path $kicad 'bin\kicad-cli.exe'
$build = $env:PCB_V1_BUILD
if (-not $build) { $build = Join-Path $env:TEMP 'pcb-v1-build' }
$env:PCB_V1_BUILD = $build
$env:KICAD8_3DMODEL_DIR = Join-Path $kicad 'share\kicad\3dmodels'
New-Item -ItemType Directory -Force $build | Out-Null

function Invoke-Step([string]$Name, [scriptblock]$Block) {
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "$Name failed with exit code $LASTEXITCODE" }
}

# Build the grid router when it is missing or older than its source.
$router = Join-Path $build 'route.exe'
$source = Join-Path $tools 'route.cpp'
if (-not (Test-Path $router) -or (Get-Item $source).LastWriteTime -gt (Get-Item $router).LastWriteTime) {
    $vcvars = 'C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat'
    Push-Location $build
    try {
        Invoke-Step 'router build' { cmd.exe /c "call `"$vcvars`" >nul 2>&1 && cl /nologo /O2 /EHsc /std:c++17 /Fe:`"$router`" `"$source`"" }
    } finally { Pop-Location }
}

Push-Location $repo
try {
    Invoke-Step 'schematic generation' { & $python (Join-Path $tools 'gen.py') }
    $routeArgs = @()
    if ($Order) { $routeArgs = $Order.Split(' ') }
    Invoke-Step 'board generation' { & $python (Join-Path $tools 'pcb.py') @routeArgs }
    Invoke-Step '3D model assignment' { & $python (Join-Path $v1 '3d\assign_models.py') }
    foreach ($b in 'carrier', 'vibration') {
        $sch = Join-Path $v1 "$b\$b.kicad_sch"
        $pcb = Join-Path $v1 "$b\$b.kicad_pcb"
        Invoke-Step "$b ERC" { & $cli sch erc --exit-code-violations -o (Join-Path $build "$b.erc") $sch | Out-Null }
        Invoke-Step "$b DRC" { & $cli pcb drc --schematic-parity --exit-code-violations -o (Join-Path $build "$b.drc") $pcb | Out-Null }
        Invoke-Step "$b netlist" { & $cli sch export netlist --format kicadxml -o (Join-Path $build "$b.xml") $sch | Out-Null }
        Invoke-Step "$b PDF" { & $cli sch export pdf -o (Join-Path $v1 "$b\$b.pdf") $sch | Out-Null }
        Invoke-Step "$b STEP" { & $cli pcb export step --force --no-dnp --no-unspecified --subst-models --user-origin 100x80mm -o (Join-Path $v1 "$b\$b.step") $pcb | Out-Null }
        foreach ($l in 'F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu', 'F.Fab', 'F.Silkscreen', 'B.Fab', 'B.Silkscreen', 'Edge.Cuts') {
            Invoke-Step "$b $l SVG" { & $cli pcb export svg -l $l --page-size-mode 2 --exclude-drawing-sheet -o (Join-Path $build "$b-$l.svg") $pcb | Out-Null }
        }
    }
    $wiring = Join-Path $v1 'verification\wiring'
    Invoke-Step 'pad export' { & $python (Join-Path $wiring 'dump_pads.py') $build }
    Invoke-Step 'wiring check' { & $python (Join-Path $wiring 'wiring_check.py') $build --output (Join-Path $v1 'verification\wiring.md') }
    # Open enclosure with populated board and cable envelopes.
    Invoke-Step 'assembly STEP' { & $python (Join-Path $tools 'render.py') --assembly-step | Out-Null }
    Invoke-Step 'layer viewer' { & $python (Join-Path $tools 'view.py') }
    Invoke-Step 'netlist and link check' { & $python (Join-Path $tools 'check.py') }
    # Strict once the V1.1 two-layer routing mode is used (set PCB_V11_LAYOUT=1).
    $strict = @(); if ($env:PCB_V11_LAYOUT) { $strict = @('--strict') }
    Invoke-Step 'plane and coupling check' { & $python (Join-Path $tools 'coupling.py') @strict }
} finally { Pop-Location }
Write-Host "Done. Reports and netlists are in $build"
