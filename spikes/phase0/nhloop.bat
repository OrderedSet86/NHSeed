@echo off
rem Every 10 seconds, run Z:\run.bat if the host put one there. Each run gets stdin from nul, so a run that calls
rem PowerShell leaves the console of this loop unchanged.
rem Windows doesn't always reconnect Z: at logon. Start this file from File Explorer then.
if not exist Z:\ net use Z: \\host.lan\Data
echo %DATE% %TIME% nhloop > Z:\loop-started.txt
:loop
if exist Z:\run.bat (
  move /y Z:\run.bat C:\OEM\nhrun.bat > nul
  cmd /c C:\OEM\nhrun.bat < nul > Z:\run.log 2>&1
  echo finished > Z:\run.done
)
ping -n 11 127.0.0.1 > nul
goto loop
