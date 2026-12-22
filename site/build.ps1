<#
.SYNOPSIS
    Build the documentation website into site/dist and check it.

.DESCRIPTION
    powershell -ExecutionPolicy Bypass -File site\build.ps1 [-Serve] [-Publish] [-Push <remote>]

    -Serve  shows the site on http://127.0.0.1:8321 afterwards, until Ctrl+C.
    -Publish  puts the checked site on the local branch "pages".
    -Push     does the same and replaces the branch "pages" on that remote.

    Uses the Python environment of ESP-IDF, which has markdown-it-py,
    mdit-py-plugins and Pygments, and the Pillow of KiCad 10 for the pictures. Set SITE_PYTHON to use
    another Python with these packages. Nothing is installed or downloaded.
    This file is ASCII-only: Windows PowerShell 5.1 reads BOM-less files as ANSI.
#>
param([switch]$Serve, [switch]$Publish, [string]$Push = '')
$ErrorActionPreference = 'Stop'

$python = $env:SITE_PYTHON
if (-not $python) {
    $python = Get-ChildItem 'C:\Espressif\tools\python\*\venv\Scripts\python.exe' -ErrorAction SilentlyContinue |
        Sort-Object FullName | Select-Object -Last 1 -ExpandProperty FullName
}
if (-not $python) { throw 'No ESP-IDF Python environment under C:\Espressif\tools\python. Set SITE_PYTHON.' }

foreach ($step in 'build.py', 'check.py') {
    & $python -X utf8 (Join-Path $PSScriptRoot $step)
    if ($LASTEXITCODE -ne 0) { throw "$step failed" }
}
if ($Publish -or $Push) {
    $options = @()
    if ($Push) { $options = '--push', $Push }
    & $python -X utf8 (Join-Path $PSScriptRoot 'publish.py') @options
    if ($LASTEXITCODE -ne 0) { throw 'publish.py failed' }
}
if ($Serve) { & $python -X utf8 (Join-Path $PSScriptRoot 'serve.py') }
