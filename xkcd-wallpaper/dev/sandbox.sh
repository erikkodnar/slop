#!/bin/bash
# Runs the top bar stepper in a throwaway headless GNOME Shell (private D-Bus,
# dirs and keyfile GSettings, never your session), clicks it, and saves
# screenshots of the panel and the wallpaper to sandbox-out/.
set -euo pipefail
UUID=xkcd-wallpaper@slop.local
SRC="$(cd "$(dirname "$0")/.." && pwd)"

if [[ "${1:-}" != --inner ]]; then
    OUT="$(mkdir -p "$SRC/sandbox-out" && cd "$SRC/sandbox-out" && pwd)"
    SBX="$(mktemp -d /tmp/xkcd-sbx.XXXXXX)"
    trap 'rm -rf "${SBX:?}"' EXIT
    mkdir -p "$SBX"/{config,state,run,cache,data/gnome-shell/extensions/unsafe-helper@test}
    chmod 700 "$SBX/run"
    ln -s "$SRC/extension" "$SBX/data/gnome-shell/extensions/$UUID"
    # Reuse the downloaded comic so the sandbox needs no network.
    [[ -d "$HOME/.cache/xkcd-wallpaper" ]] && cp -r "$HOME/.cache/xkcd-wallpaper" "$SBX/cache/"
    echo '{"uuid":"unsafe-helper@test","name":"h","description":"h","shell-version":["50"]}' \
        > "$SBX/data/gnome-shell/extensions/unsafe-helper@test/metadata.json"
    echo 'export default class { enable() { global.context.unsafe_mode = true; } disable() {} }' \
        > "$SBX/data/gnome-shell/extensions/unsafe-helper@test/extension.js"
    env -u WAYLAND_DISPLAY -u DISPLAY -u DBUS_SESSION_BUS_ADDRESS \
        XDG_CONFIG_HOME="$SBX/config" XDG_DATA_HOME="$SBX/data" XDG_CACHE_HOME="$SBX/cache" \
        XDG_STATE_HOME="$SBX/state" XDG_RUNTIME_DIR="$SBX/run" GSETTINGS_BACKEND=keyfile \
        XDG_CURRENT_DESKTOP=ubuntu:GNOME \
        dbus-run-session -- "$0" --inner "$OUT" 2> >(grep -v dbus-daemon >&2) || true
    exit 0
fi

OUT="$2"
gsettings set org.gnome.shell enabled-extensions "['$UUID', 'unsafe-helper@test']"
gnome-shell --headless --wayland --mode=ubuntu --virtual-monitor 1920x1080 > "$OUT/shell.log" 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null; wait $PID 2>/dev/null' EXIT
sleep 12
EVAL() { gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.gnome.Shell.Eval "$1"; }
shot() { gdbus call --session --dest org.gnome.Shell.Screenshot --object-path /org/gnome/Shell/Screenshot \
    --method org.gnome.Shell.Screenshot.Screenshot false false "$1" > /dev/null; }
EXT="Main.extensionManager.lookup('$UUID')"
LABEL="$EXT.stateObj._stepper._label.text"

echo "extension state: $(EVAL "$EXT.state + ' ' + $EXT.error")"
echo "label before any page: $(EVAL "$LABEL")"
python3 "$SRC/xkcd_wallpaper.py" show
sleep 2; echo "after show: $(EVAL "$LABEL")"; shot "$OUT/1-show.png"
echo "click: $(EVAL "$EXT.stateObj._stepper._next.emit('clicked', 1); 'ok'")"
sleep 0.3; echo "busy while stepping: $(EVAL "$EXT.stateObj._stepper._busy")"
sleep 6; echo "after next: $(EVAL "$LABEL")"; shot "$OUT/2-next.png"
EVAL "$EXT.stateObj._stepper._next.emit('clicked', 1); 1" > /dev/null; sleep 6
echo "after next, next: $(EVAL "$LABEL")"
EVAL "$EXT.stateObj._stepper._prev.emit('clicked', 1); 1" > /dev/null; sleep 6
echo "after next, prev: $(EVAL "$LABEL")"
EVAL "Main.extensionManager.disableExtension('$UUID'); 1" > /dev/null; sleep 1
echo "after disable, state: $(EVAL "$EXT.state")"
echo "JS errors in shell log: $(grep -ciE 'JS ERROR|xkcd-wallpaper|Stack trace' "$OUT/shell.log" || true)"
