@echo off
rem Warm batch for the phase 0 Windows comparison: the Windows half of run-warm.sh. The server runs from C:, because Z: is a network share.
if not exist C:\nhseed mkdir C:\nhseed
if not exist C:\nhseed\jre powershell -NoProfile -Command "Expand-Archive -Path Z:\nhseed\temurin21-jre-win.zip -DestinationPath C:\nhseed\jre"
robocopy Z:\nhseed\server-2.9.2 C:\nhseed\server-2.9.2 /E /NFL /NDL /NJH /NP
cd /d C:\nhseed\server-2.9.2
if exist World rmdir /s /q World
(
echo allow-nether=true
echo level-name=World
echo level-seed=1
echo level-type=RWG2_CONTINENTS
echo online-mode=false
echo snooper-enabled=false
echo max-tick-time=-1
echo server-port=25597
echo server-ip=127.0.0.1
) > server.properties
echo eula=true> eula.txt
if exist C:\nhseed\out rmdir /s /q C:\nhseed\out
mkdir C:\nhseed\out
echo start %DATE% %TIME%
"C:\nhseed\jre\jdk-21.0.13.1+2-jre\bin\java.exe" @java9args.txt -Xmx6G -Xms6G -XX:+UseParallelGC -Dprobe.order=spiral -Dprobe.radius=8 "-Dprobe.out=C:\nhseed\out\seed-{seed}.json" -Dprobe.seeds=1,-1,12345,-645315928233852309,545702619356119891,-5037130244786906026,6962961807334817408,42,-2397444879181054479,7777777 -Dprobe.search=true -Dprobe.dim0only=true -Dprobe.nohash=false -Dgtnhdet.tracescope=none -Dfml.readTimeout=180 -Dfml.queryResult=confirm -jar lwjgl3ify-forgePatches.jar nogui < nul > C:\nhseed\warm.log 2>&1
echo java exit %ERRORLEVEL%
echo end %DATE% %TIME%
if exist Z:\nhseed\win-out rmdir /s /q Z:\nhseed\win-out
robocopy C:\nhseed\out Z:\nhseed\win-out /E /NFL /NDL /NJH /NP
copy /y C:\nhseed\warm.log Z:\nhseed\win-warm.log
powershell -NoProfile -Command "Get-MpThreatDetection | Select-Object InitialDetectionTime,ThreatID,Resources | Format-List"
