$ErrorActionPreference = 'Stop'
$prism = (Get-ChildItem C:\nhseed\prism -Recurse -Filter prismlauncher.exe | Select-Object -First 1).DirectoryName
"prism: $prism"
$inst = Join-Path $prism 'instances'
New-Item -ItemType Directory -Force $inst | Out-Null
New-Item -ItemType Directory -Force (Join-Path $prism 'java') | Out-Null
$jre = Join-Path $prism 'java\jdk-21.0.13.1+2-jre'
if (-not (Test-Path $jre)) { Copy-Item -Recurse 'C:\nhseed\jre\jdk-21.0.13.1+2-jre' $jre }
foreach ($zip in 'instance.zip', 'GTNH-Seed-Search-0.1.0-windows.zip') {
  Copy-Item "Z:\nhseed\$zip" "C:\nhseed\$zip"
  $watch = [Diagnostics.Stopwatch]::StartNew()
  # the pack has files whose names differ only in case, and tar overwrites the first file
  tar.exe -xf "C:\nhseed\$zip" -C $inst
  "$zip extracted in $([int]$watch.Elapsed.TotalSeconds) s"
  Remove-Item "C:\nhseed\$zip"
}
Get-ChildItem $inst | ForEach-Object Name
Get-CimInstance Win32_OperatingSystem | ForEach-Object { "free RAM MB: $([int]($_.FreePhysicalMemory/1024))" }
"free disk GB: $([int]((Get-PSDrive C).Free/1GB))"
