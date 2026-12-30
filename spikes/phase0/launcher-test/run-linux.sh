#!/usr/bin/env bash
# Start one phase 0 test instance in the flatpak Prism under headless gamescope, and collect the results.
#   run-linux.sh <test root> <instance id> <result dir>
# The test root is a Prism data folder inside the flatpak's own data folder, because the flatpak can't read other
# folders. Writes marker.txt, child.txt, http.txt, windows.txt, screen.png and prism.log to the result dir.
set -u
root=$1
instance=$2
results=$3
mkdir -p "$results"
mcdir="$root/instances/$instance/minecraft"
rm -f "$mcdir/phase0-marker.txt" "$mcdir/phase0-child.txt" "$results/display.txt"

gamescope --backend headless -W 1280 -H 720 -- sh -c \
  "echo \"\$DISPLAY\" > '$results/display.txt'; exec flatpak run org.prismlauncher.PrismLauncher --dir '$root' --launch '$instance' --offline Phase0" \
  > "$results/prism.log" 2>&1 &
gamescope_pid=$!
echo "$gamescope_pid" > "$results/gamescope.pid"

# A Prism root without a Microsoft account opens the Quick Setup wizard on the account page. Finish skips the page.
wizard_done=0
for _ in $(seq 1 180); do
  grep -q '^port=' "$mcdir/phase0-marker.txt" 2>/dev/null && break
  display=$(cat "$results/display.txt" 2>/dev/null)
  if [ "$wizard_done" = 0 ] && [ -n "$display" ]; then
    wizard=$(DISPLAY=$display xwininfo -root -tree 2>/dev/null | grep 'Quick Setup' | awk '{print $1}')
    if [ -n "$wizard" ]; then
      DISPLAY=$display import -window "$wizard" "$results/wizard.png"
      DISPLAY=$display xdotool mousemove 568 637 click 1
      wizard_done=1
    fi
  fi
  kill -0 "$gamescope_pid" 2>/dev/null || break
  sleep 1
done
sleep 3

# Prism passes the UUID of the real account, even when --offline is given
sed -E 's/(--uuid, )[0-9a-f]+/\1<redacted>/' "$mcdir/phase0-marker.txt" > "$results/marker.txt" 2>/dev/null ||
  echo "no marker" > "$results/marker.txt"
cp "$mcdir/phase0-child.txt" "$results/child.txt" 2>/dev/null || echo "no child marker" > "$results/child.txt"
port=$(sed -n 's/^port=//p' "$results/marker.txt")
if [ -n "$port" ]; then
  curl -s -m 5 "http://127.0.0.1:$port/" > "$results/http.txt" 2>&1 || echo "curl failed" >> "$results/http.txt"
else
  echo "no port" > "$results/http.txt"
fi
display=$(cat "$results/display.txt" 2>/dev/null)
if [ -n "$display" ]; then
  DISPLAY=$display xwininfo -root -tree > "$results/windows.txt" 2>&1
  # gamescope doesn't draw the root window, so capture the test launcher's window by id
  window=$(grep '"GTNH Seed Search"' "$results/windows.txt" | awk '{print $1}')
  if [ -n "$window" ]; then
    DISPLAY=$display import -window "$window" "$results/screen.png" 2>> "$results/windows.txt"
  fi
fi

kill "$gamescope_pid" 2>/dev/null
wait "$gamescope_pid" 2>/dev/null
echo "done: $results"
