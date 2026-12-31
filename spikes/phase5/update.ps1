# replace the seed search instance with the new zip
$prism = (Get-ChildItem C:\nhseed\prism -Recurse -Filter prismlauncher.exe | Select-Object -First 1).DirectoryName
Get-Process javaw -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 5
"python processes after the launcher died: $(@(Get-Process pythonw -ErrorAction SilentlyContinue).Count)"
Get-Process msedge -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-Item -Recurse -Force "$prism\instances\GTNH-Seed-Search"
if (Test-Path "$env:LOCALAPPDATA\nhseed") { Remove-Item -Recurse -Force "$env:LOCALAPPDATA\nhseed" }
tar.exe -xf Z:\nhseed\GTNH-Seed-Search-0.1.0-windows.zip -C "$prism\instances"
