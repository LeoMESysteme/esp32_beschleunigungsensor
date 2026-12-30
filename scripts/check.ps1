<#
.SYNOPSIS
    Check formatting, build the firmware the same way the Forgejo CI does, and run the
    host tests and golden replays (scripts/check_setup.ps1) and the tests of the web pages,
    Python scripts and website (scripts/check_tests.ps1). The CI does not run the tests yet.

.DESCRIPTION
    Manual use (checks the current working tree, incl. uncommitted changes):
        powershell -ExecutionPolicy Bypass -File scripts\check.ps1

    The pre-push hook (.githooks/pre-push) calls this with -Commit <sha>[,<sha>].
    Each commit is checked out into a separate worktree under .git/prepush-worktree,
    so exactly the pushed state is checked, without local changes or a local sdkconfig.
    A lock file next to it makes parallel pushes wait for each other.

    ESP-IDF is located automatically: an already activated shell is used as is,
    otherwise the installation of the required version is looked up in the
    EIM configuration (eim_idf.json). The required version is the tag of the
    espressif/idf image in .forgejo/workflows/build.yml.

    The file is ASCII-only on purpose: Windows PowerShell 5.1 reads BOM-less
    files with the ANSI code page.
#>
param(
    [string]$Commit = ''
)

# Git runs hooks from its MSYS shell. GIT_* variables would redirect the git calls
# below, and idf.py refuses to run when it sees MSYSTEM.
foreach ($name in 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX', 'MSYSTEM') {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}

function Write-Step([string]$Message) { Write-Host "==> $Message" -ForegroundColor Cyan }

function Stop-Check([string]$Message) {
    Write-Host "check: $Message" -ForegroundColor Red
    exit 1
}

function Get-RequiredIdfVersion([string[]]$Roots) {
    foreach ($root in $Roots) {
        $workflow = Join-Path $root '.forgejo\workflows\build.yml'
        if (-not (Test-Path $workflow)) { continue }
        $match = Select-String -Path $workflow -Pattern 'espressif/idf:(v[0-9][0-9.]*)' | Select-Object -First 1
        if ($match) { return $match.Matches[0].Groups[1].Value }
    }
    Stop-Check 'Required ESP-IDF version not found (image tag in .forgejo/workflows/build.yml).'
}

function Find-IdfActivationScript([string]$Version) {
    $candidates = @()
    if ($env:IDF_TOOLS_PATH) { $candidates += Join-Path $env:IDF_TOOLS_PATH 'eim_idf.json' }
    $candidates += 'C:\Espressif\tools\eim_idf.json'
    $candidates += Join-Path $env:USERPROFILE '.espressif\tools\eim_idf.json'

    foreach ($file in ($candidates | Select-Object -Unique)) {
        if (-not (Test-Path $file)) { continue }
        $config = Get-Content $file -Raw | ConvertFrom-Json
        $entry = $config.idfInstalled | Where-Object { $_.name -eq $Version } | Select-Object -First 1
        if ($entry -and (Test-Path $entry.activationScript)) { return $entry.activationScript }
    }
    return $null
}

function Get-PrepushWorktree([string]$Repo) {
    $commonDir = (git -C $Repo rev-parse --path-format=absolute --git-common-dir).Trim()
    return Join-Path $commonDir 'prepush-worktree'
}

# All pushes of a clone share one worktree, so only one run at a time may use it. The lock is
# an exclusively opened file: Windows releases it even when the process is killed.
function Lock-PrepushWorktree([string]$Worktree, [int]$TimeoutSeconds = 900) {
    $path = "$Worktree.lock"
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $waiting = $false
    while ($true) {
        try {
            return [IO.File]::Open($path, 'OpenOrCreate', 'ReadWrite', 'None')
        } catch {
            $cause = $_.Exception.GetBaseException()
            # 32 = ERROR_SHARING_VIOLATION: another run holds the lock.
            if (($cause.HResult -band 0xFFFF) -ne 32) { Stop-Check "Could not lock ${path}: $($cause.Message)" }
        }
        if ((Get-Date) -ge $deadline) {
            Stop-Check "Another check still uses $Worktree after $TimeoutSeconds s. Try again when it has finished."
        }
        if (-not $waiting) {
            Write-Step "Waiting for another check that uses $Worktree"
            $waiting = $true
        }
        Start-Sleep -Milliseconds 500
    }
}

# Get-FileHash is a script function that Windows PowerShell does not find when it inherits
# PSModulePath from PowerShell 7, so use .NET directly.
function Get-Sha256([string]$Path) {
    $sha256 = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($sha256.ComputeHash([IO.File]::ReadAllBytes($Path))).Replace('-', '')
    } finally {
        $sha256.Dispose()
    }
}

function Sync-Worktree([string]$Repo, [string]$Sha) {
    $worktree = Get-PrepushWorktree $Repo

    if (Test-Path (Join-Path $worktree '.git')) {
        git -C $worktree checkout -q --force --detach $Sha | Out-Null
        if ($LASTEXITCODE -ne 0) { Stop-Check "Checkout of $Sha in $worktree failed." }
        # Keep build output, sdkconfig and the pictures of the website, so that only changes are built.
        git -C $worktree clean -q -fdx -e /build/ -e /sdkconfig -e /managed_components/ -e /site/cache/ | Out-Null
        # Checkout skips files whose content is unchanged, so after a .gitattributes change a
        # file can keep its old line endings. Check out only those files again, so the
        # build stays incremental.
        $stale = @(git -C $worktree ls-files --eol | ForEach-Object {
            if ($_ -match '^i/\S*\s+w/(lf|crlf|mixed)\s+attr/[^\t]*\beol=(lf|crlf)\b[^\t]*\t(.+)$' -and
                $Matches[1] -ne $Matches[2]) { $Matches[3] }
        })
        if ($stale.Count -gt 0) {
            foreach ($path in $stale) { Remove-Item -Force -LiteralPath (Join-Path $worktree $path) }
            git -C $worktree checkout -q -- @stale | Out-Null
            if ($LASTEXITCODE -ne 0) { Stop-Check "Could not refresh line endings in $worktree." }
        }
        # The kept sdkconfig wins over sdkconfig.defaults, so a value from another branch, such
        # as CONFIG_SPIRAM, would survive the checkout. Start from the defaults again whenever
        # they differ from the ones the sdkconfig was made from.
        $defaults = Join-Path $worktree 'sdkconfig.defaults'
        $stamp = Join-Path $worktree 'build\check-sdkconfig-defaults.sha256'
        $hash = if (Test-Path $defaults) { Get-Sha256 $defaults } else { '' }
        # Get-Content -Raw returns $null for an empty file; the string makes that ''.
        $previous = if (Test-Path $stamp) { "$(Get-Content $stamp -Raw)".Trim() } else { '' }
        if ($hash -ne $previous) {
            Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $worktree 'sdkconfig')
            New-Item -ItemType Directory -Force (Join-Path $worktree 'build') | Out-Null
            Set-Content -Encoding ascii -Path $stamp -Value $hash
        }
    } else {
        git -C $Repo worktree prune | Out-Null
        if (Test-Path $worktree) { Remove-Item -Recurse -Force $worktree }
        git -C $Repo worktree add -q --detach $worktree $Sha | Out-Null
        if ($LASTEXITCODE -ne 0) { Stop-Check "Could not create worktree $worktree." }
    }
    return $worktree
}

function Find-ClangFormat {
    $command = Get-Command clang-format -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    if ($env:IDF_TOOLS_PATH) {
        $exe = Get-ChildItem "$env:IDF_TOOLS_PATH\esp-clang\*\esp-clang\bin\clang-format.exe" -ErrorAction SilentlyContinue |
            Select-Object -Last 1
        if ($exe) { return $exe.FullName }
    }
    return $null
}

function Test-Formatting([string]$Root) {
    $clangFormat = Find-ClangFormat
    if (-not $clangFormat) {
        Stop-Check "clang-format not found. Install the ESP-IDF tool esp-clang: python `"$env:IDF_PATH\tools\idf_tools.py`" install esp-clang"
    }
    $version = (& $clangFormat --version | Out-String).Trim()
    if ($version -notmatch 'version 20\.') {
        Stop-Check "clang-format 20 required (same major version as CI), found: $version"
    }

    # Tracked and new files, without files deleted in the working tree.
    $files = @(git -C $Root ls-files --cached --others --exclude-standard '*.c' '*.cpp' '*.h' '*.hpp' |
        Sort-Object -Unique | Where-Object { Test-Path -LiteralPath (Join-Path $Root $_) })
    if ($files.Count -eq 0) { return }
    Push-Location $Root
    try {
        $global:LASTEXITCODE = $null  # stays $null when the program does not start
        & $clangFormat --dry-run --Werror @files
        $exitCode = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($exitCode -ne 0) {
        Stop-Check "Formatting differs from .clang-format. Fix with: clang-format -i <file>"
    }
}

function Invoke-FirmwareBuild([string]$Root) {
    # One log per process: parallel runs must not block each other's redirection.
    $log = Join-Path $env:TEMP "esp32s3_iis3dwb_check_$PID.log"
    # If the redirection fails, idf.py never runs and $LASTEXITCODE keeps its old value.
    # Reset it, with the global scope because a plain assignment would create a local variable.
    $global:LASTEXITCODE = $null
    idf.py -C $Root -B (Join-Path $Root 'build') build *> $log
    $exitCode = $global:LASTEXITCODE
    if ($null -eq $exitCode) { Stop-Check "Build did not start. Log, if any: $log" }
    if ($exitCode -ne 0) {
        Select-String -Path $log -Pattern 'error:|FAILED|CMake Error' | Select-Object -First 20 |
            ForEach-Object { Write-Host $_.Line }
        Stop-Check "Build failed. Full log: $log"
    }
    # App and bootloader sizes; the app line is missing when nothing was relinked.
    Select-String -Path $log -Pattern 'binary size' | ForEach-Object { Write-Host $_.Line }
    Remove-Item -Force -ErrorAction SilentlyContinue $log
}

# --- Main --------------------------------------------------------------------

$chkRepo = (git -C $PSScriptRoot rev-parse --show-toplevel).Trim()
$chkShas = @($Commit -split '[,\s]+' | Where-Object { $_ } | Select-Object -Unique)

$chkLock = $null
$chkIncomplete = $false

try {
    if ($chkShas.Count -eq 0) {
        $chkTargets = @(@{ Label = 'working tree'; Root = $chkRepo; Sha = '' })
    } else {
        $chkWorktree = Get-PrepushWorktree $chkRepo
        $chkLock = Lock-PrepushWorktree $chkWorktree
        $chkTargets = @(foreach ($chkSha in $chkShas) {
            $chkShort = (git -C $chkRepo rev-parse --short $chkSha).Trim()
            @{ Label = "commit $chkShort"; Root = $chkWorktree; Sha = $chkSha }
        })
    }

    foreach ($chkTarget in $chkTargets) {
        # All commits share the worktree, so check out each one right before its own check.
        if ($chkTarget.Sha) {
            Write-Step "Preparing $($chkTarget.Label)"
            Sync-Worktree $chkRepo $chkTarget.Sha | Out-Null
        }

        # Activation must happen at script scope: the EIM script defines idf.py as an alias.
        # It also sets script variables (e.g. $IdfVersion), hence the chk prefix.
        $chkIdfVersion = Get-RequiredIdfVersion @($chkTarget.Root, $chkRepo)
        if (-not (Get-Command idf.py -ErrorAction SilentlyContinue)) {
            $chkActivation = Find-IdfActivationScript $chkIdfVersion
            if (-not $chkActivation) {
                Stop-Check ("ESP-IDF $chkIdfVersion not found. Install it with the Espressif Installation Manager (EIM): " +
                    'https://docs.espressif.com/projects/idf-im-ui/en/latest/')
            }
            . $chkActivation *> $null
        }
        $chkActiveVersion = (idf.py --version 2>$null | Out-String).Trim()
        if ($chkActiveVersion -notmatch [regex]::Escape($chkIdfVersion)) {
            Stop-Check "Active ESP-IDF is '$chkActiveVersion', expected $chkIdfVersion. Open a new shell or install $chkIdfVersion."
        }

        Write-Step "Checking formatting ($($chkTarget.Label))"
        Test-Formatting $chkTarget.Root
        Write-Step "Building firmware with ESP-IDF $chkIdfVersion ($($chkTarget.Label))"
        Invoke-FirmwareBuild $chkTarget.Root
        # Host tests and golden replays of the processing core. Older commits have no runner.
        $chkHostTests = Join-Path $chkTarget.Root 'scripts\check_setup.ps1'
        if (Test-Path $chkHostTests) {
            Write-Step "Running host tests and golden replays ($($chkTarget.Label))"
            $global:LASTEXITCODE = $null
            & powershell -NoProfile -ExecutionPolicy Bypass -File $chkHostTests
            if ($LASTEXITCODE -ne 0) { Stop-Check 'Host tests failed (scripts\check_setup.ps1).' }
        }
        # Tests of the web pages, scripts and website. Older commits have no runner.
        $chkPageTests = Join-Path $chkTarget.Root 'scripts\check_tests.ps1'
        if (Test-Path $chkPageTests) {
            Write-Step "Running page, script and website tests ($($chkTarget.Label))"
            $global:LASTEXITCODE = $null
            & powershell -NoProfile -ExecutionPolicy Bypass -File $chkPageTests
            # 3: a tool is missing on this PC, so some tests did not run.
            if ($LASTEXITCODE -eq 3) { $chkIncomplete = $true }
            elseif ($LASTEXITCODE -ne 0) { Stop-Check 'Page, script or website tests failed (scripts\check_tests.ps1).' }
        }
    }
} catch {
    # Without this, an error inside try skips the rest of the checks and continues at "check: OK".
    Stop-Check "Check aborted at line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)"
} finally {
    if ($chkLock) { $chkLock.Dispose() }
}

if ($chkIncomplete) {
    Write-Host 'check: OK, but some tests did NOT RUN (see above)' -ForegroundColor Yellow
} else {
    Write-Host 'check: OK' -ForegroundColor Green
}
exit 0
