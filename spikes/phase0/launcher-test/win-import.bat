@echo off
rem Phase 0 on Windows, part 1: unpack portable Prism, give test zip C the mark of a browser download, and start the
rem import. The import dialog of Prism needs a click in the VM.
if exist C:\nhseed\prism rmdir /s /q C:\nhseed\prism
powershell -NoProfile -Command "Expand-Archive -Path Z:\nhseed\PrismLauncher-Windows-MinGW-w64-Portable-12.0.0.zip -DestinationPath C:\nhseed\prism"
dir /b C:\nhseed\prism
if not exist C:\nhseed\dl mkdir C:\nhseed\dl
copy /y Z:\nhseed\phase0-C.zip C:\nhseed\dl\phase0-C.zip
powershell -NoProfile -Command "Set-Content -Path C:\nhseed\dl\phase0-C.zip -Stream Zone.Identifier -Value '[ZoneTransfer]','ZoneId=3','HostUrl=https://github.com/'"
powershell -NoProfile -Command "Get-Content -Path C:\nhseed\dl\phase0-C.zip -Stream Zone.Identifier"
for /f "delims=" %%p in ('dir /b /s C:\nhseed\prism\prismlauncher.exe') do set PRISM=%%p
echo prism: %PRISM%
start "" "%PRISM%" --import C:\nhseed\dl\phase0-C.zip
