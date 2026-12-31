# replace the app instance through the import dialog of Prism. The dialog needs a click on OK in the viewer
$prism = (Get-ChildItem C:\nhseed\prism -Recurse -Filter prismlauncher.exe | Select-Object -First 1).FullName
Get-Process javaw -ErrorAction SilentlyContinue | Stop-Process -Force
Get-Process msedge -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 4
Remove-Item -Recurse -Force "$(Split-Path $prism)\instances\GTNH-Seed-Search" -ErrorAction SilentlyContinue
Copy-Item Z:\nhseed\GTNH-Seed-Search-0.1.0-windows.zip C:\nhseed\dl\
Set-Content -Path C:\nhseed\dl\GTNH-Seed-Search-0.1.0-windows.zip -Stream Zone.Identifier -Value '[ZoneTransfer]', 'ZoneId=3'
Start-Process $prism -ArgumentList '--import', 'C:\nhseed\dl\GTNH-Seed-Search-0.1.0-windows.zip' -RedirectStandardOutput C:\nhseed\prism-out.txt -RedirectStandardError C:\nhseed\prism-err.txt
Start-Sleep 8
Get-Process prismlauncher | ForEach-Object { "prism $($_.Id) $($_.MainWindowTitle)" }
