$search = Join-Path "$env:LOCALAPPDATA\nhseed\searches" (Get-Content C:\nhseed\run.txt)
Get-ChildItem -Recurse $search -File | ForEach-Object { "$($_.Length) $($_.LastWriteTime.ToString('HH:mm:ss')) $($_.FullName.Substring($search.Length))" }
"now $(Get-Date -Format HH:mm:ss)"
Get-Content (Get-ChildItem "$search\logs" | Sort-Object LastWriteTime | Select-Object -Last 1).FullName -Tail 14
Get-Content "$env:LOCALAPPDATA\nhseed\app.log" -Tail 3
