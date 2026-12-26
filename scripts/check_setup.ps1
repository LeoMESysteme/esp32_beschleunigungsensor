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
    'bearing_reference_test.cpp' = @('bearing_reference.cpp', 'bearing.cpp', 'bearing_rules.cpp')
    'bearing_test.cpp'           = @('bearing.cpp', 'bearing_rules.cpp')
    'cycle_frames_test.cpp'      = @('welch.cpp', 'cycle.cpp', 'cycle_record.cpp', 'cycle_bearing.cpp', 'bearing.cpp', 'bearing_rules.cpp', 'signal_check.cpp')
    'shadow_test.cpp'            = @('pulse_track.cpp', 'shadow_settings.cpp', 'welch.cpp', 'cycle.cpp', 'cycle_record.cpp', 'cycle_bearing.cpp', 'bearing.cpp', 'bearing_rules.cpp', 'signal_check.cpp')
    'cycle_test.cpp'             = @('welch.cpp', 'cycle.cpp', 'cycle_record.cpp', 'signal_check.cpp')
    'data_stream_test.cpp'       = @('data_stream.cpp', 'raw_stream.cpp', 'acquisition.cpp', 'frame_builder.cpp', 'cycle_record.cpp', 'gsvmulti_stream.cpp', 'setup_validation.cpp', 'presets.cpp')
    'echo_test.cpp'              = @()
    'envelope_test.cpp'          = @('envelope.cpp')
    'health_trend_test.cpp'      = @('health_trend.cpp')
    'impact_rhythm_test.cpp'     = @('impact_rhythm.cpp')
    'impact_rule_test.cpp'       = @('impact_rule.cpp', 'monitor_learned_set.cpp')
    'interval_mode_test.cpp'     = @('interval_mode.cpp', 'settings_slots.cpp')
    'machine_frame_test.cpp'     = @('settings_slots.cpp')
    'monitor_test.cpp'           = @('monitor.cpp', 'monitor_learned_set.cpp', 'impact_rule.cpp', 'impact_rhythm.cpp', 'setup_validation.cpp', 'presets.cpp')
    'node_store_test.cpp'        = @('node_store.cpp', 'stored_settings.cpp', 'settings_slots.cpp', 'setup_changes.cpp', 'setup_validation.cpp', 'presets.cpp', 'acquisition.cpp')
    'preview_session_test.cpp'   = @('acquisition.cpp')
    'raw_stream_test.cpp'        = @('raw_stream.cpp', 'acquisition.cpp', 'frame_builder.cpp', 'cycle_record.cpp')
    'recording_store_test.cpp'   = @('recording_store.cpp')
    'setup_apply_test.cpp'       = @('acquisition.cpp', 'setup_service.cpp', 'setup_validation.cpp', 'setup_changes.cpp', 'presets.cpp', 'settings_slots.cpp', 'stored_settings.cpp')
    'setup_service_test.cpp'     = @('acquisition.cpp', 'setup_service.cpp', 'setup_validation.cpp', 'setup_changes.cpp', 'presets.cpp', 'settings_slots.cpp')
    'setup_transaction_test.cpp' = @('settings_slots.cpp', 'stored_settings.cpp', 'setup_validation.cpp', 'presets.cpp')
    'setup_validation_test.cpp'  = @('setup_validation.cpp', 'setup_changes.cpp', 'setting_commands.cpp', 'presets.cpp')
    'signal_check_test.cpp'      = @('signal_check.cpp')
    'stream_start_test.cpp'      = @('frame_builder.cpp', 'cycle_record.cpp')
    'wifi_arguments_test.cpp'    = @()
}
$arguments = @{
    'band_values_test.cpp'   = @(Join-Path $root 'tests\fixtures\band_values.txt')
    'bearing_reference_test.cpp' = @(Join-Path $root 'tests\fixtures\bearing_reference.txt')
    'bearing_test.cpp'       = @(Join-Path $root 'tests\fixtures\bearing')
    'cycle_frames_test.cpp'  = @(Join-Path $root 'tests\fixtures\cycle_frames')
    'envelope_test.cpp'      = @(Join-Path $root 'tests\fixtures\envelope.txt')
    'health_trend_test.cpp'  = @(Join-Path $root 'tests\fixtures\health_trend.txt')
    'impact_rule_test.cpp'   = @(Join-Path $root 'tests\fixtures\impact_rule.txt')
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

# Runs a list of commands side by side and returns exit code and output per name. Every push
# waits for this script, and one after another the compiler runs take several minutes. At
# most half of the processors work at the same time.
function Invoke-Parallel([object[]]$Commands) {
    $limit = [Math]::Max(1, [Math]::Min(8, [int]([Environment]::ProcessorCount / 2)))
    $results = @{}
    $running = @()
    $next = 0
    try {
        while ($next -lt $Commands.Count -or $running.Count -gt 0) {
            while ($next -lt $Commands.Count -and $running.Count -lt $limit) {
                $command = $Commands[$next++]
                $start = New-Object Diagnostics.ProcessStartInfo
                $start.FileName = $command.File
                $start.Arguments = ($command.Arguments | ForEach-Object { '"' + $_ + '"' }) -join ' '
                $start.WorkingDirectory = $root
                $start.UseShellExecute = $false
                $start.RedirectStandardOutput = $true
                $start.RedirectStandardError = $true
                try {
                    $process = [Diagnostics.Process]::Start($start)
                } catch {
                    $results[$command.Name] = @{ ExitCode = -1; Output = @("did not start: $($_.Exception.GetBaseException().Message)") }
                    continue
                }
                # Read both streams all the time, so that a full pipe never blocks a program.
                $running += @{ Name = $command.Name; Process = $process
                    Out = $process.StandardOutput.ReadToEndAsync(); Err = $process.StandardError.ReadToEndAsync() }
            }
            $done = @($running | Where-Object { $_.Process.HasExited })
            foreach ($job in $done) {
                $job.Process.WaitForExit()
                $text = ($job.Out.Result + $job.Err.Result) -split "`r?`n" | Where-Object { $_ }
                $results[$job.Name] = @{ ExitCode = $job.Process.ExitCode; Output = @($text) }
            }
            $running = @($running | Where-Object { $done -notcontains $_ })
            if ($done.Count -eq 0) { Start-Sleep -Milliseconds 50 }
        }
    } finally {
        foreach ($job in $running) { if (-not $job.Process.HasExited) { $job.Process.Kill() } }
    }
    return $results
}

function Get-Build([string]$Name, [string]$Exe, [string[]]$Sources) {
    $paths = @($Sources | ForEach-Object { Join-Path $root $_ })
    return @{ Name = $Name; File = $clang; Arguments = @($flags + $paths + @('-o', (Join-Path $out $Exe))) }
}

$failed = @()
$passed = 0
function Write-Result([string]$Label, [string]$Name, $Result) {
    # A missing result is a failure, never a pass.
    if (-not $Result) { $Result = @{ ExitCode = -1; Output = @('no result') } }
    if ($Result.ExitCode -eq 0) {
        $script:passed++
        if ($Label) { Write-Host "ok      $Label" }
        return
    }
    $Result.Output | ForEach-Object { Write-Host "        $_" }
    if (-not $Label) { $Label = "$Name (build)" }
    Write-Host "FAILED  $Label" -ForegroundColor Red
    $script:failed += $Name
}

try {
    $builds = @(foreach ($test in $tests.Keys) {
        Get-Build $test ([IO.Path]::ChangeExtension($test, '.exe')) (@("tests\$test") + @($tests[$test] | ForEach-Object { "main\$_" }))
    })
    # Host tools of the comparison scripts (bearing_core_compare.py, signal_check_compare.py).
    # Built here so that they keep compiling.
    $builds += Get-Build 'bearing_replay.cpp' 'bearing_replay.exe' @('tools\bearing_replay.cpp', 'main\bearing.cpp', 'main\bearing_rules.cpp')
    $builds += Get-Build 'signal_check_replay.cpp' 'signal_check_replay.exe' @('tools\signal_check_replay.cpp', 'main\signal_check.cpp')
    $builds += Get-Build 'xyz_replay.cpp' 'xyz_replay.exe' $replaySources
    $built = Invoke-Parallel $builds
    foreach ($build in $builds) { Write-Result '' $build.Name $built[$build.Name] }

    $runs = @(foreach ($test in $tests.Keys) {
        if ($built[$test].ExitCode -ne 0) { continue }
        @{ Name = $test; Label = $test; File = Join-Path $out ([IO.Path]::ChangeExtension($test, '.exe'))
            Arguments = @($arguments[$test] | Where-Object { $_ }) }
    })
    if ($built['xyz_replay.cpp'].ExitCode -eq 0) {
        $mode = if ($UpdateFixtures) { '--write-golden' } else { '--golden' }
        # The replay checks the windows against the recorded frames in both modes.
        $runs += @(foreach ($golden in $goldens) {
            @{ Name = "$($golden.Clip) $($golden.Options)"; Label = "golden $($golden.Clip)"; File = Join-Path $out 'xyz_replay.exe'
                Arguments = @(Join-Path $root $golden.Clip) + $golden.Options + @($mode, (Join-Path $root $golden.Expected), '--quiet') }
        })
    }
    $ran = Invoke-Parallel $runs
    foreach ($run in $runs) { Write-Result $run.Label $run.Name $ran[$run.Name] }
} catch {
    # Without this, an error inside try would continue at the message that all tests passed.
    Write-Host "check_setup: aborted at line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    if (-not $Keep) { Remove-Item -Recurse -Force $out -ErrorAction SilentlyContinue }
}

if ($failed) { exit 1 }
$expected = $builds.Count + $tests.Count + $goldens.Count
if ($passed -ne $expected) {
    Write-Host "check_setup: $passed of $expected builds and runs passed" -ForegroundColor Red
    exit 1
}
Write-Host "check_setup: $($tests.Count) host tests and $($goldens.Count) golden replays passed" -ForegroundColor Green
exit 0
