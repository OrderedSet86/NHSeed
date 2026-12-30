@echo off
rem Phase 0 on Windows, part 2: check the mark of a browser download on the files that Prism extracted, then start the
rem test launcher with javaw.exe, as Prism starts a game. Run 1 uses the files as Prism wrote them. Run 2 first gives
rem each file of python\ the mark, and opens the browser.
for /f "delims=" %%d in ('dir /b /s /ad C:\nhseed\prism ^| findstr /i /e "\\instances\\phase0-C"') do if not defined INST set INST=%%d
echo instance: %INST%
if not defined INST exit /b 1
echo === marks on extracted files (a Zone.Identifier stream, or nothing)
powershell -NoProfile -Command "foreach ($f in 'python\pythonw.exe','python\python312.dll','libraries\launcher-test-0.1.jar','instance.cfg') { $p = Join-Path $env:INST $f; $s = Get-Item -LiteralPath $p -Stream * | Where-Object Stream -eq 'Zone.Identifier'; '{0}: {1}' -f $f, $(if ($s) { (Get-Content -LiteralPath $p -Stream Zone.Identifier) -join ' ' } else { 'no mark' }) }"
set JAVAW=C:\nhseed\jre\jdk-21.0.13.1+2-jre\bin\javaw.exe
cd /d "%INST%\minecraft"
echo 40> phase0-seconds.txt

echo === run 1: files as Prism extracted them
del /q phase0-marker.txt phase0-child.txt 2>nul
start "" /wait "%JAVAW%" -cp "%INST%\libraries\launcher-test-0.1.jar" nhseed.phase0.Main
type phase0-marker.txt
echo child:
type phase0-child.txt
echo.

echo === run 2: each file of python\ has the mark, and the launcher opens the browser
powershell -NoProfile -Command "Get-ChildItem -LiteralPath (Join-Path $env:INST 'python') -Recurse -File | ForEach-Object { Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value '[ZoneTransfer]','ZoneId=3' }"
echo.> phase0-browse.txt
del /q phase0-marker.txt phase0-child.txt 2>nul
start "" /wait "%JAVAW%" -cp "%INST%\libraries\launcher-test-0.1.jar" nhseed.phase0.Main
type phase0-marker.txt
echo child:
type phase0-child.txt
echo.
del /q phase0-browse.txt
echo === Defender detections
powershell -NoProfile -Command "Get-MpThreatDetection | Select-Object InitialDetectionTime,ThreatID,Resources | Format-List"
