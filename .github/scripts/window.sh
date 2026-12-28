#!/usr/bin/env bash
# Open the dashboard's window in the image that build.sh has built, with that image's own GTK, and use it: bench/dashboardperf.py (E-981). The screen is a virtual one
# of GitHub's machine, without a graphics card. A lost press or a window that stands still stops the job. Environment: NAME.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
if ! { command -v Xvfb && command -v openbox; } >/dev/null; then sudo apt-get update -q && sudo apt-get install -y -q xvfb openbox; fi
Xvfb :7 -screen 0 1600x1000x24 -nolisten tcp -ac >/dev/null 2>&1 &
for _ in $(seq 50); do [[ -S /tmp/.X11-unix/X7 ]] && break; sleep 0.1; done
DISPLAY=:7 openbox >/dev/null 2>&1 &
out=$(mktemp)
box --privileged -v "$WORK/storage:/var/lib/containers" -v "$WORK/tmp:/var/tmp" -v "$REPO:/repo:ro" -v /tmp/.X11-unix:/tmp/.X11-unix -v "$REPO/.github/scripts/storage.conf:/etc/containers/storage.conf:ro" \
  --entrypoint podman "$TOOLS" run --rm --network none -v /repo:/repo:ro -v /tmp/.X11-unix:/tmp/.X11-unix -e DISPLAY=:7 -e GDK_BACKEND=x11 -e GSK_RENDERER=cairo -e LC_ALL=C.UTF-8 \
  -e XDG_RUNTIME_DIR=/tmp/run -e PYTHONDONTWRITEBYTECODE=1 --user 1000:1000 --entrypoint bash "localhost/$NAME:$VER" \
  -c 'mkdir -m 700 /tmp/run && exec dbus-run-session -- python3 /repo/bench/dashboardperf.py --need-presses' | tee "$out" && code=0 || code=$?
{ echo "### The dashboard's window"; echo '```'; cat "$out"; echo '```'; } >>"$GITHUB_STEP_SUMMARY"
exit "$code"
