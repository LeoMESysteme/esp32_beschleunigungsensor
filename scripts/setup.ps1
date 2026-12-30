<#
.SYNOPSIS
    One-time setup per clone: enable the pre-push check and test the toolchain.

.DESCRIPTION
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

    Requirements: Git for Windows and ESP-IDF in the version from
    .forgejo/workflows/build.yml, installed with the Espressif Installation
    Manager (EIM). Nothing else needs to be configured.
#>

$repo = (git -C $PSScriptRoot rev-parse --show-toplevel).Trim()

git -C $repo config core.hooksPath .githooks
if ($LASTEXITCODE -ne 0) {
    Write-Host 'setup: could not set core.hooksPath' -ForegroundColor Red
    exit 1
}
Write-Host 'setup: pre-push check enabled (core.hooksPath = .githooks)' -ForegroundColor Green

Write-Host 'setup: running the check once to test ESP-IDF and clang-format ...'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'check.ps1')
if ($LASTEXITCODE -ne 0) {
    Write-Host 'setup: the hook is enabled, but the check failed. See the message above.' -ForegroundColor Yellow
    exit 1
}
Write-Host 'setup: done. Every git push now checks formatting, the firmware build and the tests.' -ForegroundColor Green
