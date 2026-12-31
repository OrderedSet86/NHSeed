$url = Get-Content C:\nhseed\url.txt
$base, $token = $url -split '/\?token='
$body = @{ id = [IO.File]::ReadAllText("C:\nhseed\run.txt").Trim(); servers = 1; reserveGb = 1; keepAwake = $true } | ConvertTo-Json
Invoke-RestMethod "$base/api/resume" -Method Post -Headers @{ 'X-Token' = $token } -Body $body
Start-Sleep 5
