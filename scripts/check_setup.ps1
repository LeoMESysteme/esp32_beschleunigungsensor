<#
.SYNOPSIS
    Build and run the C++ host tests in tests/*_test.cpp.

.DESCRIPTION
    powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1

    The tests run on the PC without a board or ESP-IDF. The esp-clang of ESP-IDF only
    targets RISC-V and Xtensa, so the script uses a clang++ from PATH or the one of
    Visual Studio (component "C++ Clang tools for Windows").
    Run scripts\check.ps1 in addition: it checks the format and builds the firmware.

    -UpdateFixtures writes tests\fixtures\xyz_setup_v1.json again after a wanted change of
    the setup protocol. Review the diff before committing it.

    The file is ASCII-only on purpose: Windows PowerShell 5.1 reads BOM-less
    files with the ANSI code page.
#>
param([switch]$UpdateFixtures)

$root = Split-Path $PSScriptRoot -Parent

# Test file and the firmware sources it links. tests\stubs replaces ESP-IDF headers.
$tests = [ordered]@{
    'band_values_test.cpp' = @('band_values.cpp')
    'echo_test.cpp'           = @()
    'health_trend_test.cpp'   = @('health_trend.cpp')
    'envelope_test.cpp'       = @('envelope.cpp')
    'impact_rhythm_test.cpp'  = @('impact_rhythm.cpp')
    'impact_rule_test.cpp'    = @('impact_rule.cpp', 'monitor_learned_set.cpp')
    'machine_frame_test.cpp'  = @('settings_slots.cpp')
    'preview_session_test.cpp' = @('acquisition.cpp')
    'raw_stream_test.cpp'     = @('raw_stream.cpp', 'acquisition.cpp', 'frame_builder.cpp')
    'setup_apply_test.cpp'    = @('acquisition.cpp', 'setup_service.cpp', 'setup_validation.cpp', 'setup_changes.cpp', 'presets.cpp', 'settings_slots.cpp', 'stored_settings.cpp')
    'setup_service_test.cpp'  = @('acquisition.cpp', 'setup_service.cpp', 'setup_validation.cpp', 'setup_changes.cpp', 'presets.cpp', 'settings_slots.cpp')
    'setup_transaction_test.cpp' = @('settings_slots.cpp', 'stored_settings.cpp', 'setup_validation.cpp', 'presets.cpp')
    'setup_validation_test.cpp' = @('setup_validation.cpp', 'setup_changes.cpp', 'setting_commands.cpp', 'presets.cpp')
    'stream_start_test.cpp'   = @('frame_builder.cpp')
    'wifi_arguments_test.cpp' = @()
}
$arguments = @{
    'health_trend_test.cpp' = @(Join-Path $root 'tests/fixtures/health_trend.txt')
    'envelope_test.cpp' = @(Join-Path $root 'tests/fixtures/envelope.txt')
    'band_values_test.cpp' = @(Join-Path $root 'tests/fixtures/band_values.txt')
    'impact_rule_test.cpp' = @(Join-Path $root 'tests/fixtures/impact_rule.txt')
    'setup_service_test.cpp' = @(Join-Path $root 'tests\fixtures\xyz_setup_v1.json')
}
if ($UpdateFixtures) { $arguments['setup_service_test.cpp'] += '--update' }

function Find-HostClang {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path $vswhere) {
        foreach ($path in & $vswhere -all -products '*' -property installationPath) {
            $clang = Join-Path $path 'VC\Tools\Llvm\x64\bin\clang++.exe'
            if (Test-Path $clang) { return $clang }
        }
    }
    # An activated ESP-IDF shell has esp-clang on PATH. It cannot build for the PC.
    foreach ($command in Get-Command clang++ -All -ErrorAction SilentlyContinue) {
        if ($command.Source -notmatch 'esp-clang') { return $command.Source }
    }
    return $null
}

$clang = Find-HostClang
if (-not $clang) {
    Write-Host 'check_setup: no clang++ for the PC found. Install the Visual Studio component "C++ Clang tools for Windows".' -ForegroundColor Red
    exit 1
}

$unlisted = Get-ChildItem (Join-Path $root 'tests') -Filter '*_test.cpp' | Where-Object { -not $tests.Contains($_.Name) }
if ($unlisted) {
    Write-Host "check_setup: add to `$tests: $($unlisted.Name -join ', ')" -ForegroundColor Red
    exit 1
}

$out = Join-Path ([IO.Path]::GetTempPath()) "xyz-host-tests-$PID"
New-Item -ItemType Directory -Force $out | Out-Null
$failed = @()
try {
    foreach ($test in $tests.Keys) {
        $exe = Join-Path $out ([IO.Path]::ChangeExtension($test, '.exe'))
        $sources = @(Join-Path $root "tests\$test") + @($tests[$test] | ForEach-Object { Join-Path $root "main\$_" })
        # No NDEBUG: the tests use assert.
        & $clang -std=c++20 -O1 -Wall -Wextra -Werror -D_CRT_SECURE_NO_WARNINGS "-I$root\main" "-I$root\tests\stubs" $sources -o $exe
        if ($LASTEXITCODE -eq 0) { $extra = @($arguments[$test] | Where-Object { $_ }); & $exe @extra }
        if ($LASTEXITCODE -eq 0) {
            Write-Host "ok      $test"
        } else {
            Write-Host "FAILED  $test" -ForegroundColor Red
            $failed += $test
        }
    }
} finally {
    Remove-Item -Recurse -Force $out -ErrorAction SilentlyContinue
}

if ($failed) { exit 1 }
Write-Host "check_setup: $($tests.Count) host tests passed" -ForegroundColor Green
exit 0
