<#
.SYNOPSIS
    Run the tests of the web pages, the Python scripts and the documentation website.

.DESCRIPTION
    powershell -ExecutionPolicy Bypass -File scripts\check_tests.ps1

    Runs side by side: every tests\test_*.mjs with Node.js, every tests\test_*.py with
    Python, and site\build.ps1, which builds and checks the website. The setup page test needs
    an installed Chrome or Edge. scripts\check.ps1 calls this script after the host tests.

    Python: the environment .venv of this checkout or of the main checkout, because the
    worktree of the pre-push hook has none. XYZ_PYTHON names another one. It needs
    numpy, scipy and pyserial.

    Exit code 0: everything ran and passed. 1: something failed. 3: everything that ran
    passed, but a tool is missing and some tests did not run. They are named at the end.

    The file is ASCII-only on purpose: Windows PowerShell 5.1 reads BOM-less
    files with the ANSI code page.
#>
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'parallel.ps1')

# Tests that take long and can run in parts (environment variable XYZ_SHARD).
$shards = @{ 'test_xyz_setup_page.mjs' = 3 }

function Find-TestPython {
    if ($env:XYZ_PYTHON) {
        $candidates = @($env:XYZ_PYTHON)
    } else {
        $common = "$(git -C $root rev-parse --path-format=absolute --git-common-dir)".Trim()
        $candidates = @($root, (Split-Path $common -Parent)) | Select-Object -Unique |
            ForEach-Object { Join-Path $_ '.venv\Scripts\python.exe' }
    }
    foreach ($python in $candidates) {
        if (-not (Test-Path $python)) { continue }
        # Without these packages most tests would skip themselves and the run would look passed.
        & $python -c 'import importlib.util as u, sys; sys.exit(not all(map(u.find_spec, sys.argv[1:])))' numpy scipy serial
        if ($LASTEXITCODE -eq 0) { return $python }
    }
    return $null
}

# Counts passed and skipped tests in the output of node (TAP) or unittest (-v).
function Get-Count([string]$Kind, [string[]]$Output) {
    $text = $Output -join "`n"
    if ($Kind -eq 'node') {
        $reasons = @([regex]::Matches($text, '(?m)^\s*ok .* # SKIP ?(.*)$') | ForEach-Object { $_.Groups[1].Value } |
            Where-Object { $_ -ne 'in another shard' })
        $passed = if ($text -match '(?m)^# pass (\d+)$') { [int]$Matches[1] } else { 0 }
        # A file without a test is reported as one passed test with the name of the file.
        if ($passed -eq 1 -and $text -match '(?m)^ok 1 - \S+\.mjs$') { $passed = 0 }
    } else {
        $reasons = @([regex]::Matches($text, "(?m)\bskipped ['`"](.*)['`"]\s*$") | ForEach-Object { $_.Groups[1].Value })
        $ran = if ($text -match '(?m)^Ran (\d+) tests? in') { [int]$Matches[1] } else { 0 }
        # A class or module that skips itself has a line, but its tests are not in the sum.
        $whole = [regex]::Matches($text, "(?m)^setUp(Class|Module) .*\bskipped ['`"]").Count
        $passed = $ran - ($reasons.Count - $whole)
    }
    return @{ Passed = $passed; Reasons = $reasons }
}

# The lines of a failed run that say what is wrong: all names, then the first message.
function Get-Failure([string]$Kind, [string[]]$Output) {
    if ($Kind -ne 'node') { return $Output | Where-Object { $_ -notmatch '\.\.\. ok$' } | Select-Object -Last 40 }
    $names = @($Output | Where-Object { $_ -match '^not ok ' })
    if ($names.Count -eq 0) { return $Output | Select-Object -Last 40 }
    $names
    $first = [Array]::IndexOf($Output, $names[0])
    # A file that does not even load reports the reason before its line.
    if ($names.Count -eq 1 -and $names[0] -match '\.mjs$') { $first = 0 }
    $Output | Select-Object -Skip $first -First 25 | Where-Object { $_.Trim() }
}

$failed = @()
$notRun = @()
$passed = 0
try {
    $jobs = @()
    $site = Join-Path $root 'site\build.ps1'
    $nodeTests = @(Get-ChildItem (Join-Path $root 'tests') -Filter 'test_*.mjs' | Sort-Object Name)
    $pythonTests = @(Get-ChildItem (Join-Path $root 'tests') -Filter 'test_*.py' | Sort-Object Name)

    $node = Get-Command node -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $nodeProblem = 'Node.js not found'
    if ($node) {
        # The browser tests use the WebSocket of Node.js 22.
        $major = [int]("$(& $node.Source --version)" -replace '^v(\d+).*$', '$1')
        if ($major -lt 22) { $nodeProblem = "Node.js $major found, 22 or later needed"; $node = $null }
    }
    if ($node) {
        # The longest jobs first, so that none of them starts last.
        $jobs += foreach ($file in $nodeTests | Sort-Object { -[int]$shards[$_.Name] }, Name) {
            $parts = [Math]::Max(1, [int]$shards[$file.Name])
            foreach ($part in 1..$parts) {
                $name = if ($parts -gt 1) { "$($file.Name) ($part/$parts)" } else { $file.Name }
                @{ Name = $name; Kind = 'node'; File = $node.Source; Environment = @{ XYZ_SHARD = "$part/$parts" }
                    Arguments = @('--test', '--test-reporter=tap', "tests/$($file.Name)") }
            }
        }
        if (Test-Path $site) {
            $jobs = @(@{ Name = 'website'; Kind = 'site'; File = 'powershell.exe'
                    Arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $site) }) + $jobs
        }
    } else {
        $notRun += "$($nodeTests.Count) test files of the web pages and the website check: $nodeProblem"
    }

    $python = Find-TestPython
    if ($python) {
        $jobs += foreach ($file in $pythonTests) {
            @{ Name = $file.Name; Kind = 'python'; File = $python
                Arguments = @('-B', '-X', 'utf8', '-m', 'unittest', 'discover', '-v', '-s', 'tests', '-p', $file.Name) }
        }
    } else {
        $notRun += "$($pythonTests.Count) Python test files: no .venv with numpy, scipy and pyserial (see docs\setup.md)"
    }

    $results = if ($jobs) { Invoke-Parallel $jobs $root 300 } else { @{} }
    foreach ($job in $jobs) {
        $result = $results[$job.Name]
        # A missing result is a failure, never a pass.
        if (-not $result) { $result = @{ ExitCode = -1; Output = @('no result') } }
        if ($job.Kind -eq 'site' -and $result.ExitCode -ne 0 -and ($result.Output -match 'No Python with Pillow found')) {
            $notRun += 'website: no Python with Pillow (KiCad 10) for the pictures'
            continue
        }
        if ($result.ExitCode -ne 0) {
            Get-Failure $job.Kind $result.Output | ForEach-Object { Write-Host "        $_" }
            Write-Host "FAILED  $($job.Name)" -ForegroundColor Red
            $failed += $job.Name
            continue
        }
        if ($job.Kind -eq 'site') {
            Write-Host "ok      $($job.Name)"
            continue
        }
        $count = Get-Count $job.Kind $result.Output
        $passed += $count.Passed
        if ($count.Passed -gt 0) {
            Write-Host "ok      $($job.Name): $($count.Passed) passed"
        } elseif ($count.Reasons.Count -gt 0) {
            $notRun += "$($job.Name): $($count.Reasons[0])"
        } else {
            Write-Host "FAILED  $($job.Name): no test ran" -ForegroundColor Red
            $failed += $job.Name
        }
        foreach ($group in $count.Reasons | Group-Object) {
            Write-Host "        skipped $($group.Count): $($group.Name)" -ForegroundColor Yellow
        }
    }
} catch {
    Write-Host "check_tests: aborted at line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

foreach ($line in $notRun) { Write-Host "NOT RUN $line" -ForegroundColor Yellow }
if ($failed) {
    Write-Host "check_tests: failed: $($failed -join ', ')" -ForegroundColor Red
    exit 1
}
if ($notRun) {
    Write-Host "check_tests: $passed tests passed, but not all tests ran" -ForegroundColor Yellow
    exit 3
}
Write-Host "check_tests: $passed tests passed" -ForegroundColor Green
exit 0
