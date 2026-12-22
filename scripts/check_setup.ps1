<#
.SYNOPSIS
    Build and run the C++ host tests in tests/*_test.cpp and the golden replays.

.DESCRIPTION
    powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1

    The tests run on the PC without a board or ESP-IDF. The esp-clang of ESP-IDF only
    targets RISC-V and Xtensa, so the script uses a clang++ from PATH or the one of
    Visual Studio (component "C++ Clang tools for Windows").
    scripts\check.ps1 calls this script after the firmware build.

    The golden replays feed the clips in tests\fixtures\cycle through tools\xyz_replay.cpp:
    every 1 s window and spectrum must match the frames the device recorded, and the cycle
    results must match the expected CSV. -UpdateFixtures writes the expected CSVs again after
    a wanted change of the cycle computation, and tests\fixtures\xyz_setup_v1.json after a
    wanted change of the setup protocol. Review the diff before committing it.

    -Keep leaves the built programs in build-host\ (for example build-host\xyz_replay.exe).

    The file is ASCII-only on purpose: Windows PowerShell 5.1 reads BOM-less
    files with the ANSI code page.
#>
param([switch]$UpdateFixtures, [switch]$Keep)

$root = Split-Path $PSScriptRoot -Parent

# Test file and the firmware sources it links. tests\stubs replaces ESP-IDF headers.
$tests = [ordered]@{
    'band_values_test.cpp'       = @('band_values.cpp')
    'bearing_test.cpp'           = @('bearing.cpp', 'bearing_rules.cpp')
    'cycle_test.cpp'             = @('welch.cpp', 'cycle.cpp', 'cycle_record.cpp', 'signal_check.cpp')
    'echo_test.cpp'              = @()
    'envelope_test.cpp'          = @('envelope.cpp')
    'health_trend_test.cpp'      = @('health_trend.cpp')
    'impact_rhythm_test.cpp'     = @('impact_rhythm.cpp')
    'machine_frame_test.cpp'     = @('settings_slots.cpp')
    'preview_session_test.cpp'   = @('acquisition.cpp')
    'raw_stream_test.cpp'        = @('raw_stream.cpp', 'acquisition.cpp', 'frame_builder.cpp')
    'setup_apply_test.cpp'       = @('acquisition.cpp', 'setup_service.cpp', 'setup_validation.cpp', 'setup_changes.cpp', 'presets.cpp', 'settings_slots.cpp', 'stored_settings.cpp')
    'setup_service_test.cpp'     = @('acquisition.cpp', 'setup_service.cpp', 'setup_validation.cpp', 'setup_changes.cpp', 'presets.cpp', 'settings_slots.cpp')
    'setup_transaction_test.cpp' = @('settings_slots.cpp', 'stored_settings.cpp', 'setup_validation.cpp', 'presets.cpp')
    'setup_validation_test.cpp'  = @('setup_validation.cpp', 'setup_changes.cpp', 'setting_commands.cpp', 'presets.cpp')
    'signal_check_test.cpp'      = @('signal_check.cpp')
    'stream_start_test.cpp'      = @('frame_builder.cpp')
    'wifi_arguments_test.cpp'    = @()
}
$arguments = @{
    'band_values_test.cpp'   = @(Join-Path $root 'tests\fixtures\band_values.txt')
    'bearing_test.cpp'       = @(Join-Path $root 'tests\fixtures\bearing')
    'envelope_test.cpp'      = @(Join-Path $root 'tests\fixtures\envelope.txt')
    'health_trend_test.cpp'  = @(Join-Path $root 'tests\fixtures\health_trend.txt')
    'setup_service_test.cpp' = @(Join-Path $root 'tests\fixtures\xyz_setup_v1.json')
    'signal_check_test.cpp'  = @(Join-Path $root 'tests\fixtures\signal')
}
if ($UpdateFixtures) { $arguments['setup_service_test.cpp'] += '--update' }

# Golden replays: clip, replay options, expected cycle results.
$goldens = @(
    @{ Clip = 'tests\fixtures\cycle\knock-6s.xyz'; Options = @('--window', '2.4576'); Expected = 'tests\fixtures\cycle\knock-6s.csv' }
)
$replaySources = @('tools\xyz_replay.cpp', 'main\welch.cpp', 'main\cycle.cpp', 'main\cycle_record.cpp', 'main\signal_check.cpp')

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

# No NDEBUG: the tests use assert. No FMA contraction, so results do not depend on the CPU.
$flags = @('-std=c++20', '-O2', '-Wall', '-Wextra', '-Werror', '-ffp-contract=off', '-D_CRT_SECURE_NO_WARNINGS', "-I$root\main", "-I$root\tests\stubs")

if ($Keep) {
    $out = Join-Path $root 'build-host'
} else {
    $out = Join-Path ([IO.Path]::GetTempPath()) "xyz-host-tests-$PID"
}
New-Item -ItemType Directory -Force $out | Out-Null
$failed = @()
try {
    foreach ($test in $tests.Keys) {
        $exe = Join-Path $out ([IO.Path]::ChangeExtension($test, '.exe'))
        $sources = @(Join-Path $root "tests\$test") + @($tests[$test] | ForEach-Object { Join-Path $root "main\$_" })
        & $clang @flags $sources -o $exe
        $testOutput = @()
        if ($LASTEXITCODE -eq 0) { $extra = @($arguments[$test] | Where-Object { $_ }); $testOutput = & $exe @extra }
        if ($LASTEXITCODE -eq 0) {
            Write-Host "ok      $test"
        } else {
            $testOutput | ForEach-Object { Write-Host "        $_" }
            Write-Host "FAILED  $test" -ForegroundColor Red
            $failed += $test
        }
    }

    # Host tool for bearing_core_compare.py. Built here so that it keeps compiling.
    & $clang @flags @('tools\bearing_replay.cpp', 'main\bearing.cpp', 'main\bearing_rules.cpp' | ForEach-Object { Join-Path $root $_ }) -o (Join-Path $out 'bearing_replay.exe')
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'FAILED  bearing_replay.cpp (build)' -ForegroundColor Red
        $failed += 'bearing_replay.cpp'
    }

    # Host tool for signal_check_compare.py.
    & $clang @flags @('tools\signal_check_replay.cpp', 'main\signal_check.cpp' | ForEach-Object { Join-Path $root $_ }) -o (Join-Path $out 'signal_check_replay.exe')
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'FAILED  signal_check_replay.cpp (build)' -ForegroundColor Red
        $failed += 'signal_check_replay.cpp'
    }

    $replay = Join-Path $out 'xyz_replay.exe'
    & $clang @flags @($replaySources | ForEach-Object { Join-Path $root $_ }) -o $replay
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'FAILED  xyz_replay.cpp (build)' -ForegroundColor Red
        $failed += 'xyz_replay.cpp'
    } else {
        foreach ($golden in $goldens) {
            $clip = Join-Path $root $golden.Clip
            $expected = Join-Path $root $golden.Expected
            $mode = if ($UpdateFixtures) { '--write-golden' } else { '--golden' }
            # The replay checks the windows against the recorded frames in both modes.
            $output = & $replay $clip @($golden.Options) $mode $expected --quiet
            if ($LASTEXITCODE -eq 0) {
                Write-Host "ok      golden $($golden.Clip)"
            } else {
                $output | ForEach-Object { Write-Host "        $_" }
                Write-Host "FAILED  golden $($golden.Clip)" -ForegroundColor Red
                $failed += $golden.Clip
            }
        }
    }
} finally {
    if (-not $Keep) { Remove-Item -Recurse -Force $out -ErrorAction SilentlyContinue }
}

if ($failed) { exit 1 }
Write-Host "check_setup: $($tests.Count) host tests and $($goldens.Count) golden replays passed" -ForegroundColor Green
exit 0
