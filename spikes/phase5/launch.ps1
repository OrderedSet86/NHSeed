# the command line of a running Edge has the address of an earlier start
Get-Process msedge -ErrorAction SilentlyContinue | Stop-Process -Force
$prism = (Get-ChildItem C:\nhseed\prism -Recurse -Filter prismlauncher.exe | Select-Object -First 1).DirectoryName
$app = (Get-ChildItem "$prism\instances" -Filter 'GTNH-Seed-Search*' | Select-Object -First 1).FullName
"instance: $app"
Start-Process -FilePath 'C:\nhseed\jre\jdk-21.0.13.1+2-jre\bin\javaw.exe' -WorkingDirectory "$app\minecraft" -ArgumentList '-Xms64m', '-Xmx256m', '-cp', '..\libraries\*', 'nhseed.Launcher'
Start-Sleep 25
"processes:"
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'nhseed' -and $_.Name -match 'java|python' } | ForEach-Object { "$($_.Name) $($_.ProcessId)" }
$page = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match '(http://127\.0\.0\.1:\d+/\?token=[\w-]+)' } | Select-Object -First 1
if ($page -and $page.CommandLine -match '(http://127\.0\.0\.1:\d+/\?token=[\w-]+)') { $Matches[1] | Set-Content C:\nhseed\url.txt; "browser: $($page.Name)" } else { 'no browser with the page' }
"app.log:"; Get-Content "$env:LOCALAPPDATA\nhseed\app.log"
