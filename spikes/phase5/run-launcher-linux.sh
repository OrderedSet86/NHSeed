#!/bin/bash
# Start the launcher of an extracted app instance under headless gamescope, and check the page, the window, and the stop.
#
#     run-launcher-linux.sh <Prism folder>/instances/GTNH-Seed-Search <java> <output folder>
#
# A stub of xdg-open in the output folder writes the address of the page to opened.txt.
set -u
instance=$(realpath "$1") java=$2
mkdir -p "$3/home" "$3/bin"
out=$(realpath "$3")
printf '#!/bin/sh\necho "$1" > %s/opened.txt\n' "$out" > "$out/bin/xdg-open"
chmod +x "$out/bin/xdg-open"
cd "$instance/minecraft" || exit 1
# Swing leaves the window blank under gamescope without _JAVA_AWT_WM_NONREPARENTING
timeout 20 gamescope --backend headless -W 1280 -H 720 -- sh -c "echo \$DISPLAY > '$out/display'
    exec env HOME='$out/home' XDG_DATA_HOME='$out/data' _JAVA_AWT_WM_NONREPARENTING=1 PATH='$out/bin:$PATH' \
    '$java' -Xmx256m -cp '../libraries/*' nhseed.Launcher" > "$out/launcher.log" 2>&1 &
sleep 12
export DISPLAY=$(cat "$out/display")
window=$(xwininfo -root -tree | awk '/GTNH Seed Search/ {print $1; exit}')
import -window "$window" "$out/window.png"
url=$(cat "$out/opened.txt")
curl -s -H "X-Token: ${url##*token=}" "${url%%/\?*}/api/setup" | head -c 300
wait
sleep 1
echo
echo "app processes after the stop: $(ps -eo args | grep -c 'start.p[y] page')"
