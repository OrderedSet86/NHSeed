# close the launcher window during a search, as a player does
Get-Process javaw | ForEach-Object { [void]$_.CloseMainWindow() }
foreach ($second in 1..25) {
  Start-Sleep 1
  $left = @(Get-Process java, javaw, pythonw -ErrorAction SilentlyContinue)
  if ($left.Count -eq 0) { "all processes exited after $second s"; break }
}
if ($left.Count) { "still running: $($left.Name -join ', ')" }
Get-Content "$env:LOCALAPPDATA\nhseed\app.log" -Tail 4
$search = Join-Path "$env:LOCALAPPDATA\nhseed\searches" (Get-Content C:\nhseed\run.txt)
(Get-Content "$search\state.json" -Raw).Substring(0, 160)
