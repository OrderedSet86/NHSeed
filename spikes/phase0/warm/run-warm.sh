#!/usr/bin/env bash
# Warm batch for the phase 0 Windows comparison: the Linux half. run-warm.bat runs the same command on Windows.
#   run-warm.sh <server dir> <java> <seed file> <out dir>
set -euo pipefail
server=$1
java=$2
seeds=$(paste -sd, "$3")
out=$4
mkdir -p "$out"
cd "$server"
rm -rf World world
cat > server.properties <<EOF
allow-nether=true
level-name=World
level-seed=1
level-type=RWG2_CONTINENTS
online-mode=false
snooper-enabled=false
max-tick-time=-1
server-port=25597
server-ip=127.0.0.1
EOF
echo "eula=true" > eula.txt
"$java" @java9args.txt -Xmx6G -Xms6G -XX:+UseParallelGC \
  -Dprobe.order=spiral -Dprobe.radius=8 -Dprobe.out="$out/seed-{seed}.json" -Dprobe.seeds="$seeds" \
  -Dprobe.search=true -Dprobe.dim0only=true -Dprobe.nohash=false \
  -Dgtnhdet.tracescope=none -Dfml.readTimeout=180 -Dfml.queryResult=confirm \
  -jar lwjgl3ify-forgePatches.jar nogui < /dev/null
