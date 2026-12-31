#!/bin/sh
# Start the app of the Linux zip through a separate flatpak Prism without an account. The windows open in headless
# gamescope. Demo mode has the update steps of an online launch. Offline mode skips the steps.
#
# usage: prism-online-linux.sh ZIP JAVA OUT
#   JAVA  a `bin/java`
#   OUT   a new folder outside /tmp. The sandbox doesn't have /tmp of the computer
zip=$(realpath "$1")
java=$(realpath "$2")
mkdir "$3" || exit 1
out=$(realpath "$3")
mkdir -p "$out/bin" "$out/instances" "$out/appdata"
unzip -q "$zip" -d "$out/instances"
printf '#!/bin/sh\necho "$1" > %s/opened.txt\n' "$out" > "$out/bin/xdg-open"
printf '#!/bin/sh\nexport XDG_DATA_HOME=%s/appdata PATH=%s/bin:$PATH _JAVA_AWT_WM_NONREPARENTING=1\nexec %s "$@"\n' \
    "$out" "$out" "$java" > "$out/bin/java"
chmod +x "$out/bin/xdg-open" "$out/bin/java"
cat > "$out/prismlauncher.cfg" <<CONFIG
[General]
ConfigVersion=1.3
Language=en_US
IconTheme=pe_colored
ApplicationTheme=dark
JavaPath=$out/bin/java
UserAskedAboutAutomaticJavaDownload=true
AutomaticJavaDownload=false
AutomaticJavaSwitch=false
IgnoreJavaWizard=true
PastebinType=0
ShowConsole=true
CONFIG
cat > "$out/steps.sh" <<STEPS
findWindow() {
    for _ in \$(seq 40); do
        window=\$(xdotool search --onlyvisible --name "\$1" 2>/dev/null | head -1)
        [ -n "\$window" ] && sleep 0.4 && return
        sleep 0.2
    done
    echo "no window \$1"
    exit 1
}
click() { xdotool mousemove --window "\$window" "\$1" "\$2"; sleep 0.2; xdotool click 1; }
flatpak run --filesystem="$out" --filesystem="$(dirname "$(dirname "$java")")":ro --nosocket=wayland \
    --env=QT_QPA_PLATFORM=xcb org.prismlauncher.PrismLauncher --dir "$out" --launch GTNH-Seed-Search \
    > "$out/prism.log" 2>&1 &
findWindow 'Quick Setup'; click 568 638
findWindow 'No Accounts'; xdotool key alt+n
findWindow 'Play demo'; click 160 77
findWindow 'Player name'; xdotool key Return
for _ in \$(seq 100); do [ -f "$out/opened.txt" ] && break; sleep 0.2; done
sleep 2
import -window "\$(xdotool search --name 'Console window' | head -1)" "png:$out/console.png"
import -window "\$(xdotool search --name '^GTNH Seed Search' | head -1)" "png:$out/launcher.png"
curl -s -o /dev/null -w 'page %{http_code}\n' "\$(cat "$out/opened.txt")"
STEPS
timeout 50 gamescope --backend headless -W 1280 -H 720 -- sh "$out/steps.sh" > "$out/gamescope.log" 2>&1
grep -E '^(no window|page)' "$out/gamescope.log"
sleep 1
echo "app processes after the stop: $(ps -eo args | grep "$out" | grep -c 'start.p[y] page')"
