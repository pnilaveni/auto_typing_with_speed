#!/usr/bin/env bash
# Run a command inside a real X11 desktop session: Xvfb + a full XFCE session (xfwm4 window
# manager, panel, desktop and settings daemon), as a Linux desktop user would have.
# Usage: scripts/ci/with-xfce.sh <command> [args...]   (exit status is the command's)
#
# Required packages (Debian/Ubuntu): xvfb x11-utils dbus-x11 wmctrl xfce4-session xfwm4
# xfce4-panel xfdesktop4 xfce4-settings xfconf
set -euo pipefail

display=":${XFCE_DISPLAY_NUMBER:-77}"
workdir="$(mktemp -d)"
export DISPLAY="$display"
export XDG_SESSION_TYPE=x11
export XDG_CURRENT_DESKTOP=XFCE
export XDG_CONFIG_HOME="$workdir/config"
unset WAYLAND_DISPLAY

# Accept the default panel layout up front; otherwise the panel opens a first-run dialog that
# would take keyboard focus in the middle of a test.
panel_cfg="$XDG_CONFIG_HOME/xfce4/xfconf/xfce-perchannel-xml"
mkdir -p "$panel_cfg"
if [ -f /etc/xdg/xfce4/panel/default.xml ]; then
  cp /etc/xdg/xfce4/panel/default.xml "$panel_cfg/xfce4-panel.xml"
fi

Xvfb "$display" -screen 0 1600x1000x24 -nolisten tcp >"$workdir/xvfb.log" 2>&1 &
xvfb_pid=$!
for _ in $(seq 100); do xdpyinfo >/dev/null 2>&1 && break; sleep 0.1; done
xdpyinfo >/dev/null

eval "$(dbus-launch --sh-syntax)"
startxfce4 >"$workdir/xfce.log" 2>&1 &
xfce_pid=$!

cleanup() {
  kill "$xfce_pid" 2>/dev/null || true
  kill "${DBUS_SESSION_BUS_PID:-0}" 2>/dev/null || true
  kill "$xvfb_pid" 2>/dev/null || true
}
trap cleanup EXIT

# Wait for the window manager, then give the panel and desktop time to settle.
for _ in $(seq 150); do
  wmctrl -m 2>/dev/null | grep -qi xfwm4 && break
  sleep 0.2
done
if ! wmctrl -m 2>/dev/null | grep -qi xfwm4; then
  echo "XFCE did not start; log follows" >&2
  cat "$workdir/xfce.log" >&2
  exit 1
fi
sleep 4
echo "--- X11 desktop session ready on $DISPLAY"
wmctrl -m
pgrep -a 'xfwm4|xfce4-panel|xfdesktop|xfsettingsd|xfce4-session' || true
echo "---"

set +e
"$@"
status=$?
set -e
exit "$status"
