# start a routemap of the first match of the newest run through the API of the page
$url = Get-Content C:\nhseed\url.txt
$base, $token = $url -split '/\?token='
$headers = @{ 'X-Token' = $token }
$run = (Invoke-RestMethod "$base/api/state" -Headers $headers).runs | Where-Object matchCount -gt 0 | Select-Object -First 1
$viewed = (Invoke-RestMethod "$base/api/state?run=$($run.id)" -Headers $headers).viewed
"run $($run.id), blocked: $($viewed.blockedReason)"
$body = @{ instance = $viewed.instanceName; worldType = $viewed.worldType; seed = $viewed.matches[0].seed; reserveGb = 1; keepAwake = $true } | ConvertTo-Json
Invoke-RestMethod "$base/api/routemap" -Method Post -Headers $headers -Body $body
$run.id | Set-Content C:\nhseed\run.txt
Start-Sleep 20
powershell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\routemap-status.ps1"
