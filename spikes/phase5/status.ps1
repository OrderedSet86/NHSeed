$url = Get-Content C:\nhseed\url.txt
$base, $token = $url -split '/\?token='
$run = Get-Content C:\nhseed\run.txt
$state = Invoke-RestMethod "$base/api/state?run=$run" -Headers @{ 'X-Token' = $token }
"free RAM GB: $($state.freeRamGb)"
$state.viewed | Select-Object status, message, phase, seeds, checked, passed, waiting, generated, matchCount, nearMissCount, elapsedSeconds, crashLog, @{n = 'servers'; e = { $_.servers | ConvertTo-Json -Compress } } | Format-List | Out-String -Width 300
"processes:"
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(java|python)' } | ForEach-Object { "$($_.Name) $($_.ProcessId) parent $($_.ParentProcessId) window '$((Get-Process -Id $_.ProcessId).MainWindowTitle)' MB $([int]($_.WorkingSetSize/1MB))" }
"app.log:"; Get-Content "$env:LOCALAPPDATA\nhseed\app.log" -Tail 8
