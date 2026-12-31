# print the state of the routemap, the processes with a window title, and the finished files
$url = Get-Content C:\nhseed\url.txt
$base, $token = $url -split '/\?token='
$state = Invoke-RestMethod "$base/api/state" -Headers @{ 'X-Token' = $token }
"free RAM GB: $($state.freeRamGb)"
$state.routemap | ConvertTo-Json -Compress
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(java|python|conhost)' } | ForEach-Object { "$($_.Name) $($_.ProcessId) parent $($_.ParentProcessId) window '$((Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue).MainWindowTitle)' MB $([int]($_.WorkingSetSize/1MB))" }
Get-ChildItem -Recurse "$env:LOCALAPPDATA\nhseed\routemaps" -File -ErrorAction SilentlyContinue | Where-Object Name -match 'html$|log$|json$' | Select-Object -First 12 | ForEach-Object { "$($_.FullName) $($_.Length)" }
