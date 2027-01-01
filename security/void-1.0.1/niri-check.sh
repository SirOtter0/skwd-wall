#!/bin/bash
# Run one package set in a private Niri on the real NVIDIA GPU. Nothing is shown on the desktop,
# With SKWD_OLD_GPU=uuid:HEX, start from beta29-style settings and check that both programs move them.
# nothing is installed, and the session's Skwd, sockets, configuration and D-Bus stay out of reach.
set -euo pipefail
umask 077
[[ $(id -u) != 0 && $# == 4 ]] || {
    echo 'Usage: niri-check.sh PACKAGE-ROOT DXC-LIBRARY FIXTURES NEW-OUTPUT' >&2
    exit 2
}
payload=$(realpath -- "$1") dxc=$(realpath -- "$2") fixtures=$(realpath -- "$3")
mkdir -- "$4"
output=$(realpath -- "$4")
cage=$(realpath -- "${SKWD_CAGE:-$(command -v cage)}")
node=${SKWD_RENDER_NODE:-/dev/dri/renderD128}
[[ $(cat "/sys/class/drm/${node##*/}/device/vendor") == 0x10de ]]
devices=(--dev-bind /dev/dri /dev/dri)
for device in /dev/nvidia0 /dev/nvidiactl /dev/nvidia-uvm /dev/nvidia-modeset; do
    devices+=(--dev-bind-try "$device" "$device")
done
cat > "$output/session.sh" <<'SESSION'
#!/bin/bash
# Runs inside the private Niri.
set -uo pipefail
exec > /output/session.log 2>&1
result=0
check() { if "${@:2}"; then echo "PASS $1"; else echo "FAIL $1"; result=1; fi; }
now() { date +%s%3N; }
rss() { awk '/^VmRSS/ {printf "%.1f MiB", $2/1024}' "/proc/$1/status"; }
shot() { niri msg action screenshot-screen --write-to-disk true --show-pointer false --path "/output/$1.png"; sleep 1; }

files=("$HOME"/Pictures/Wallpapers/*)
check 'The library has its five files' test ${#files[@]} = 5
started=$(now)
skwd-walld > /output/deck.log 2>&1 & deck=$!
complete() { # every file of the library is listed
    local list file
    list=$(skwd-helm list --json 2>/dev/null) || return 1
    for file in "${files[@]}"; do [[ $list == *"${file##*/}"* ]] || return 1; done
}
took=0 listed=
while [[ -z $listed ]] && (( took < 40000 )); do
    if complete; then listed=1; else sleep 0.1; fi
    took=$(( $(now) - started ))
done
if [[ -n $listed && ${#files[@]} == 5 ]] && (( took < 40000 )); then echo "PASS Deck lists the whole library over IPC"; echo "METRIC deck_catalogue_ms $took"
else echo "FAIL Deck lists the whole library over IPC"; result=1; fi
skwd-helm displays --json
sleep 2
echo "METRIC deck_rss $(rss $deck)"

for media in synthetic.png h264-1080.mkv hevc-1080.mkv; do
    skwd-helm apply "$HOME/Pictures/Wallpapers/$media"
    check "Deck accepts $media" test $? = 0
    sleep 6
    niri msg --json layers > "/output/layers-$media.json"
    check "Paper layer for $media" grep -q 'skwd\|wallpaper' "/output/layers-$media.json"
    shot "wallpaper-$media"
    for renderer in $(pgrep -f 'skwd-wall-vk|skwd-wall-still'); do
        echo "METRIC renderer_rss $media $(tr '\0' ' ' < "/proc/$renderer/cmdline" | cut -d' ' -f1) $(rss "$renderer")"
        grep -oE '/[^ ]*(libnvcuvid|libcuda|libva|libvulkan|libdxcompiler|libavcodec)[^ ]*' "/proc/$renderer/maps" |
            sort -u | tr '\n' ' '
        echo
    done
done

config=$HOME/.config/skwd-wall-v2/config.json
if [[ -n ${SKWD_OLD_GPU:-} ]]; then
    for _ in {1..100}; do grep -q "$SKWD_OLD_GPU" "$config" || break; sleep 0.1; done
    check "Deck replaced the old GPU preference with $SKWD_GPU" python3 -c '
import json, os, sys
assert json.load(open(sys.argv[1]))["performance"]["gpuDevice"] == os.environ["SKWD_GPU"]' "$config"
    grep -o '"gpuDevice"[^,}]*' "$config"
fi
skwd-wall-v2 > /output/wall.log 2>&1 & wall=$!
sleep 7
if [[ -n ${SKWD_OLD_GPU:-} ]]; then
    check 'Wall moved the old picker settings to its state' python3 -c '
import json, os
home = os.environ["HOME"]
state = json.load(open(home + "/.local/state/skwd-wall-v2/picker.json"))
config = json.load(open(home + "/.config/skwd-wall-v2/config.json"))
last = state["filterBar"]["last"]
assert (last["sort"], last["kind"], last["color"]) == ("name", "static", 4), state
assert state["components"]["wallpaperSelector"]["lastAppliedKey"] == "static:synthetic.png", state
assert "last" not in config.get("filterBar", {}), config
assert config["transition"]["durationMs"] == 1234, config'
fi
check 'Wall is running' kill -0 $wall
echo "METRIC wall_rss $(rss $wall)"
shot wall
skwd-helm ui state > /output/wall-state.json
check 'Wall answers over IPC' test -s /output/wall-state.json
skwd-helm ui open settings; sleep 2; shot settings
skwd-helm ui dismiss; sleep 1
for mode in hex wall lighthouse crescents bias; do
    if skwd-helm ui mode $mode > /dev/null 2>&1; then sleep 2; shot "mode-$mode"; fi
done
timeout 5 skwd-helm ui close
for _ in {1..50}; do kill -0 $wall 2>/dev/null || break; sleep 0.1; done
check "Wall closes on request" sh -c "! kill -0 $wall 2>/dev/null"
kill -TERM $wall 2>/dev/null; wait $wall; echo "Wall exit $?"
for run in $(seq "${SKWD_PICKER_RUNS:-0}"); do
    SKWD_WALL_AUTO_EXIT_MS=3000 skwd-wall-v2 --debug > "/output/picker-$run.log" 2>&1
    sleep 0.5
done
kill -TERM $deck; wait $deck; echo "Deck exit $?"
sleep 1
check 'No Skwd process is left' sh -c '! pgrep "^skwd-"'
pgrep -a '^skwd-' || true
echo "$result" > /output/result
niri msg action quit --skip-confirmation
SESSION
cat > "$output/start.sh" <<'START'
#!/bin/bash
set -euo pipefail
mkdir -m700 "$HOME" "$XDG_RUNTIME_DIR"
mkdir -p "$HOME/.config/skwd-wall-v2" "$HOME/Pictures/Wallpapers"
cp /fixtures/*.png /fixtures/*-1080.mkv "$HOME/Pictures/Wallpapers/"
printf '{"paths":{"wallpaper":"%s","videoWallpaper":"%s"}}\n' "$HOME/Pictures/Wallpapers" "$HOME/Pictures/Wallpapers" \
    > "$HOME/.config/skwd-wall-v2/config.json"
if [[ -n ${SKWD_OLD_GPU:-} ]]; then
    python3 - "$HOME/.config/skwd-wall-v2/config.json" "$SKWD_OLD_GPU" <<'SEED'
import json, sys
settings = json.load(open(sys.argv[1]))
settings |= {"performance": {"gpuDevice": sys.argv[2]}, "transition": {"durationMs": 1234},
             "filterBar": {"last": {"sort": "name", "kind": "static", "color": 4}},
             "components": {"wallpaperSelector": {"lastAppliedKey": "static:synthetic.png"}}}
json.dump(settings, open(sys.argv[1], "w"))
SEED
fi
cat > /tmp/niri.kdl <<'KDL'
xwayland-satellite {
    off
}
hotkey-overlay {
    skip-at-startup
}
KDL
niri validate -c /tmp/niri.kdl
/opt/cage -- niri -c /tmp/niri.kdl -- /bin/bash /output/session.sh || true
mkdir /output/home
cp -r "$HOME/.local" "$HOME/.cache" "$HOME/.config" /output/home/ || true
START
timeout 120 bwrap --unshare-all --die-with-parent --cap-drop ALL --new-session \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --ro-bind /etc/fonts /etc/fonts --ro-bind /etc/passwd /etc/passwd \
    --ro-bind "$payload/usr" /opt/skwd --ro-bind "$dxc" /opt/libdxcompiler.so --ro-bind "$cage" /opt/cage \
    --ro-bind "$fixtures" /fixtures --bind "$output" /output \
    --proc /proc --dev /dev --ro-bind /sys /sys "${devices[@]}" --tmpfs /tmp --tmpfs /dev/shm \
    --clearenv --setenv PATH /opt/skwd/bin:/usr/bin:/usr/sbin --setenv HOME /tmp/home \
    --setenv XDG_RUNTIME_DIR /tmp/runtime --setenv LANG C.UTF-8 \
    --setenv VK_DRIVER_FILES /usr/share/vulkan/icd.d/nvidia_icd.json \
    --setenv SKWD_DXC_PATH /opt/libdxcompiler.so --setenv RUST_LOG info \
    --setenv WLR_BACKENDS headless --setenv WLR_LIBINPUT_NO_DEVICES 1 \
    --setenv WLR_RENDERER gles2 --setenv WLR_RENDER_DRM_DEVICE "$node" --setenv GBM_BACKEND nvidia-drm \
    --setenv __EGL_VENDOR_LIBRARY_FILENAMES /usr/share/glvnd/egl_vendor.d/10_nvidia.json \
    --setenv SKWD_PICKER_RUNS "${SKWD_PICKER_RUNS:-0}" --setenv SKWD_OLD_GPU "${SKWD_OLD_GPU:-}" \
    --setenv SKWD_GPU "pci:$(basename "$(realpath "/sys/class/drm/${node##*/}/device")")" \
    /bin/bash /output/start.sh > "$output/run.log" 2>&1 || echo "sandbox exit $?"
grep -E '^(PASS|FAIL|METRIC)|exit' "$output/session.log" || true
[[ $(cat "$output/result" 2>/dev/null) == 0 ]]
