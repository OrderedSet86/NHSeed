# wait for the routemap, start a routemap of another seed, and close the launcher window during the routemap
$url = Get-Content C:\nhseed\url.txt
$base, $token = $url -split '/\?token='
$headers = @{ 'X-Token' = $token }
foreach ($try in 1..360) {
  $routemap = (Invoke-RestMethod "$base/api/state" -Headers $headers).routemap
  if ($routemap.status -in 'finished', 'failed') { break }
  Start-Sleep 5
}
$routemap | ConvertTo-Json -Compress
Get-Content "$env:LOCALAPPDATA\nhseed\routemaps\step_seconds.json"
Get-ChildItem -Recurse "$env:LOCALAPPDATA\nhseed\routemaps" -Filter *.html | ForEach-Object { "$($_.Name) $($_.Length)"; Copy-Item $_.FullName Z:\nhseed\ }
if ($routemap.status -ne 'finished') { exit }
$run = [IO.File]::ReadAllText('C:\nhseed\run.txt').Trim()
$seed = Get-Content "$env:LOCALAPPDATA\nhseed\searches\$run\seeds.txt" | Where-Object { $_ -ne $routemap.seed } | Select-Object -First 1
$viewed = (Invoke-RestMethod "$base/api/state?run=$run" -Headers $headers).viewed
$body = @{ instance = $viewed.instanceName; worldType = $viewed.worldType; seed = "$seed"; reserveGb = 1; keepAwake = $true } | ConvertTo-Json
Invoke-RestMethod "$base/api/routemap" -Method Post -Headers $headers -Body $body
Start-Sleep 30
"during the second routemap: $((Get-Process java, javaw, python, pythonw -ErrorAction SilentlyContinue).Name -join ', ')"
Get-Process javaw | ForEach-Object { [void]$_.CloseMainWindow() }
foreach ($second in 1..40) {
  Start-Sleep 1
  $left = @(Get-Process java, javaw, python, pythonw -ErrorAction SilentlyContinue)
  if ($left.Count -eq 0) { "all processes exited after $second s"; break }
}
if ($left.Count) { "still running: $($left.Name -join ', ')" }
