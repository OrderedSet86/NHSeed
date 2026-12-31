# start a real search through the API of the page
$url = Get-Content C:\nhseed\url.txt
$base, $token = $url -split '/\?token='
$headers = @{ 'X-Token' = $token }
$setup = Invoke-RestMethod "$base/api/setup" -Headers $headers
"computer: $($setup.computer | ConvertTo-Json -Compress)"
$setup.instances | ForEach-Object { "$($_.name) $($_.packVersion) $($_.fixMod) coven=$($_.supportsCoven)" }
$condition = $setup.presets | Where-Object title -eq 'smeltery-and-clay'
$body = @{ condition = $condition; instance = 'GT_New_Horizons_2.9.2_Java_17-26'; worldType = 'RWG2_CONTINENTS'; seeds = 60; servers = 1; reserveGb = 1; keepAwake = $true } | ConvertTo-Json -Depth 9
$id = Invoke-RestMethod "$base/api/start" -Method Post -Headers $headers -Body $body
"run $id" ; $id | Set-Content C:\nhseed\run.txt
Start-Sleep 5
