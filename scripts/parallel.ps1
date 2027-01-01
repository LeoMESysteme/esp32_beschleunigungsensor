# Dot-source this file. check_setup.ps1 and check_tests.ps1 share the function.
# ASCII-only: Windows PowerShell 5.1 reads BOM-less files with the ANSI code page.

# Runs a list of commands side by side and returns exit code and output per name. Every push
# waits for these scripts, and one after another the commands take several minutes. At most
# half of the processors work at the same time. A command is a hashtable with Name, File,
# Arguments and, if wanted, Environment. A command that takes longer than the timeout is
# stopped with all its child processes and counts as failed.
function Invoke-Parallel([object[]]$Commands, [string]$Directory, [int]$TimeoutSeconds = 600, [int]$GraceSeconds = 10) {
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
                $start.WorkingDirectory = $Directory
                $start.UseShellExecute = $false
                $start.RedirectStandardOutput = $true
                $start.RedirectStandardError = $true
                $start.StandardOutputEncoding = [Text.Encoding]::UTF8
                $start.StandardErrorEncoding = [Text.Encoding]::UTF8
                # The new process inherits these. $start.EnvironmentVariables does not work when a
                # Git shell passes the same name in two spellings (Path and PATH).
                $names = @(if ($command.Environment) { $command.Environment.Keys })
                try {
                    foreach ($name in $names) { Set-Item "Env:$name" $command.Environment[$name] }
                    $process = [Diagnostics.Process]::Start($start)
                } catch {
                    $results[$command.Name] = @{ ExitCode = -1; Output = @("did not start: $($_.Exception.GetBaseException().Message)") }
                    continue
                } finally {
                    foreach ($name in $names) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
                }
                # Read both streams all the time, so that a full pipe never blocks a program.
                $running += @{ Name = $command.Name; Process = $process; End = (Get-Date).AddSeconds($TimeoutSeconds)
                    Out = $process.StandardOutput.ReadToEndAsync(); Err = $process.StandardError.ReadToEndAsync() }
            }
            foreach ($job in $running) {
                if (-not $job.Late -and -not $job.Process.HasExited -and (Get-Date) -ge $job.End) {
                    $job.Late = $true
                    & taskkill.exe /T /F /PID $job.Process.Id *> $null
                }
            }
            # The output ends when the last process that inherited it ends. One that a finished
            # command left behind gets 10 s, then it is stopped and the command counts as failed.
            # It also holds the output of this script, so a caller that reads it would wait, too.
            # The ID of the command stays its own while $job.Process is open.
            foreach ($job in $running) {
                if (-not $job.Process.HasExited -or ($job.Out.IsCompleted -and $job.Err.IsCompleted)) { continue }
                if (-not $job.Grace) { $job.Grace = (Get-Date).AddSeconds($GraceSeconds) }
                if ((Get-Date) -lt $job.Grace) { continue }
                $job.Orphan = $true
                Get-CimInstance Win32_Process -Filter "ParentProcessId = $($job.Process.Id)" -ErrorAction SilentlyContinue |
                    Where-Object { $_.CreationDate -ge $job.Process.StartTime } |
                    ForEach-Object { & taskkill.exe /T /F /PID $_.ProcessId *> $null }
            }
            $done = @($running | Where-Object { $_.Process.HasExited -and ($_.Orphan -or ($_.Out.IsCompleted -and $_.Err.IsCompleted)) })
            foreach ($job in $done) {
                $streams = @($job.Out, $job.Err) | Where-Object { $_.Wait(500) }
                $text = @(($streams | ForEach-Object { $_.Result }) -join "`n" -split "`r?`n" | Where-Object { $_ })
                $exitCode = $job.Process.ExitCode
                if ($job.Orphan) {
                    $text += 'left a process running behind it'
                    $exitCode = -1
                }
                if ($job.Late) {
                    $text += "stopped after $TimeoutSeconds s"
                    $exitCode = -1
                }
                $results[$job.Name] = @{ ExitCode = $exitCode; Output = $text }
            }
            $running = @($running | Where-Object { $done -notcontains $_ })
            if ($done.Count -eq 0) { Start-Sleep -Milliseconds 50 }
        }
    } finally {
        foreach ($job in $running) { if (-not $job.Process.HasExited) { & taskkill.exe /T /F /PID $job.Process.Id *> $null } }
    }
    return $results
}
