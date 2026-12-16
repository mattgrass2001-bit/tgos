#!/usr/bin/env bash
# The command that gameperf.py runs for the core dump test (KI-77 a, E-117): vkcube as in E-128, and CRASH_AFTER seconds after it
# starts, crash-hog.py with CRASH_GIB GiB and the core limit CRASH (unlimited, a number of bytes, or none for no crash).
# The harness stops the whole process group at the end of its log; this script only waits for vkcube.
HERE=$(cd "$(dirname "$0")" && pwd)
"$@" &
vk=$!
sleep "${CRASH_AFTER:-12}"
if [ "${CRASH:-none}" != none ]; then
    python3 -I "$HERE/crash-hog.py" "${CRASH_GIB:-3}" "$CRASH"
fi
wait "$vk"
