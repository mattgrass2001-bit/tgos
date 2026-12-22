#!/usr/bin/env bash
# Record in the kernel why KWin's commits fail when the card's memory is full (KI-82). Run as root.
#
#   trace.sh start [KiB per CPU, default 16384]   make the tracing instance tgos-ki82 and start recording
#   trace.sh stop OUTDIR                          stop, write OUTDIR/trace.txt.xz and OUTDIR/trace-setup.txt, remove the instance
#   trace.sh status                               exit code 0: the instance exists, 1: it does not
#
# Everything is done inside /sys/kernel/tracing/instances/tgos-ki82. The global tracer, its options, its filters and its buffer are never written. What is recorded:
#   - the tracepoints amdgpu_dm/amdgpu_dm_atomic_check_finish (the result of the driver's check of each commit) and amdgpu/amdgpu_bo_move (each move of a buffer between
#     the card's memory and the PC's), the latter only for buffers of BO_SIZE bytes, the size of one of KWin's pictures. With BO_SIZE=0 every move is recorded, of
#     every size and of every program: the gentle test wants to see what else was moved, and it moves little;
#   - the tracepoints amdgpu_dm/amdgpu_dm_plane_atomic_check and amdgpu_dm_crtc_atomic_check: which framebuffer each check was about, and whether as a tearing flip. They
#     carry the same state pointer as the check's result, so each refusal can be tied to its picture. A kernel without them is said, and the rest is recorded;
#   - with the tracer function_graph: the calls of the functions in FUNCTIONS below, with their durations and, where the kernel offers funcgraph-retval, their return values,
#     and, where it offers funcgraph-args, their arguments (each call's record is 48 bytes longer then; FUNC_ARGS=no leaves them out).
#     If function_graph cannot be used in an instance, the tracer "function" records the same calls without ends, durations and results.
#
# The function tracers are limited to the threads of the compositor that are not Mesa's (set_ftrace_pid). The file set_graph_function, which would limit them to what
# drm_mode_atomic_ioctl calls, exists only once for the whole kernel (kernel/trace/ftrace.c creates it for the top directory alone), so it is not used here. KWin's own
# threads call the atomic ioctl; Mesa's threads ("kwin_wayla:cs0" and the like, with a colon in the name) hand KWin's drawing to the card, and would fill the buffer with
# ttm_bo_validate. A thread that KWin starts after "start" is not recorded.
#
# Called through sudo, it gives the files it wrote to the one who called it (SUDO_UID), so that he can read and remove them. It gives away nothing else.
#
# Variables: BO_SIZE (33423360; 0: every size), COMPOSITOR (kwin_wayland), FUNC_ARGS (yes). For the tests only: TRACEFS (/sys/kernel/tracing), PROC (/proc).
set -u

TRACEFS=${TRACEFS:-/sys/kernel/tracing}
PROC=${PROC:-/proc}
BO_SIZE=${BO_SIZE:-33423360}
COMPOSITOR=${COMPOSITOR:-kwin_wayland}
FUNC_ARGS=${FUNC_ARGS:-yes}
INSTANCE="$TRACEFS/instances/tgos-ki82"
FUNCTIONS="drm_mode_atomic_ioctl amdgpu_dm_atomic_check drm_atomic_helper_prepare_planes amdgpu_dm_plane_helper_prepare_fb amdgpu_dm_crtc_mem_type_changed amdgpu_bo_pin ttm_bo_validate ttm_bo_evict_alloc ttm_bo_evict amdgpu_vram_mgr_new"
CHECK_EVENT=amdgpu_dm/amdgpu_dm_atomic_check_finish
PICTURE_EVENTS="amdgpu_dm/amdgpu_dm_plane_atomic_check amdgpu_dm/amdgpu_dm_crtc_atomic_check"
MOVE_EVENT=amdgpu/amdgpu_bo_move
MOST_KIB=262144                         # per CPU; and all CPUs together may take a quarter of the free memory at most

say() { printf 'trace.sh: %s\n' "$*"; }
fail() { printf 'trace.sh: %s\n' "$2" >&2; exit "$1"; }

# Write one value into a file of the instance. No output; the caller decides what a refusal means.
put() { printf '%s\n' "$2" 2>/dev/null >"$INSTANCE/$1"; }

remove_instance() {
    [ -d "$INSTANCE" ] || return 0
    put tracing_on 0
    put current_tracer nop
    [ -e "$INSTANCE/events/enable" ] && put events/enable 0
    rmdir "$INSTANCE" 2>/dev/null
    [ ! -d "$INSTANCE" ]
}

# The threads of the compositor as "tid name" lines.
compositor_threads() {
    local process task
    for process in "$PROC"/[0-9]*; do
        [ "$(cat "$process/comm" 2>/dev/null)" = "$COMPOSITOR" ] || continue
        for task in "$process"/task/[0-9]*; do
            [ -r "$task/comm" ] && printf '%s %s\n' "${task##*/}" "$(cat "$task/comm" 2>/dev/null)"
        done
    done
}

# set_option NAME VALUE: an option of this instance. Says so if the kernel does not have it or does not take it.
set_option() {
    if [ ! -e "$INSTANCE/options/$1" ]; then
        say "the option $1 is not there"
        return 1
    fi
    if ! put "options/$1" "$2" || [ "$(cat "$INSTANCE/options/$1" 2>/dev/null)" != "$2" ]; then
        say "the option $1 could not be set to $2"
        return 1
    fi
}

# The columns that analyze.py reads in a function_graph trace: the time, the CPU, the task. Without one of them the trace cannot be read.
graph_columns() {
    local missing=0
    set_option funcgraph-abstime 1 || missing=1
    set_option funcgraph-cpu 1 || missing=1
    set_option funcgraph-proc 1 || missing=1
    return "$missing"
}

start() {
    local kib=${1:-16384} threads traced left_out cpus free found missing name field event check_note filter_note tracer retval=no arguments="no (this kernel has no funcgraph-args)"
    case "$kib" in '' | *[!0-9]*) fail 2 "the buffer size has to be a number of KiB per CPU, not '$kib'" ;; esac
    { [ "$kib" -ge 1024 ] && [ "$kib" -le "$MOST_KIB" ]; } || fail 2 "the buffer size has to be between 1024 and $MOST_KIB KiB per CPU, not $kib"
    case "$BO_SIZE" in '' | *[!0-9]*) fail 2 "BO_SIZE has to be a number of bytes, not '$BO_SIZE'" ;; esac
    if [ ! -d "$TRACEFS/instances" ] || [ ! -w "$TRACEFS/instances" ]; then
        fail 2 "$TRACEFS/instances cannot be written: run this as root on a kernel with tracefs"
    fi
    cpus=$(find "$TRACEFS/per_cpu" -maxdepth 1 -name 'cpu[0-9]*' 2>/dev/null | wc -l)
    free=$(awk '/^MemAvailable:/ { print $2 }' "$PROC/meminfo" 2>/dev/null)
    if [ -n "$free" ] && [ $((kib * cpus)) -gt $((free / 4)) ]; then
        fail 5 "$kib KiB for each of $cpus CPUs is more than a quarter of the free memory ($free KiB); give a smaller size"
    fi

    threads=$(compositor_threads)
    traced=$(printf '%s\n' "$threads" | awk 'NF && $2 !~ /:/ { printf "%s%s", sep, $1; sep = " " }')
    left_out=$(printf '%s\n' "$threads" | awk 'NF && $2 ~ /:/' | wc -l)
    [ -n "$traced" ] || fail 3 "no process named $COMPOSITOR runs: without its threads the function tracer cannot be limited, and nothing is started"

    if [ -d "$INSTANCE" ]; then
        say "the instance exists already, from an earlier run. It is stopped and removed first; its trace is not kept."
        remove_instance || fail 4 "the old instance could not be removed"
    fi
    mkdir "$INSTANCE" || fail 4 "the instance could not be made"
    trap 'remove_instance || say "THE INSTANCE COULD NOT BE REMOVED: rmdir $INSTANCE"' EXIT
    trap 'exit 130' INT TERM HUP

    put tracing_on 0 || fail 4 "tracing_on of the instance cannot be written"
    put trace_clock mono || fail 4 "the clock 'mono' could not be chosen (trace_clock)"
    put buffer_size_kb "$kib" || fail 4 "the buffer size could not be set (buffer_size_kb)"

    # The tracepoints.
    if [ -e "$INSTANCE/events/$CHECK_EVENT/enable" ] && put "events/$CHECK_EVENT/enable" 1; then
        check_note="$CHECK_EVENT"
    else
        check_note="$CHECK_EVENT IS MISSING"
    fi
    for event in $PICTURE_EVENTS; do
        if [ -e "$INSTANCE/events/$event/enable" ] && put "events/$event/enable" 1; then
            check_note="$check_note; $event"
        else
            check_note="$check_note; $event IS MISSING"
        fi
    done
    if [ -e "$INSTANCE/events/$MOVE_EVENT/enable" ]; then
        # The event's own description names the field that holds the size ("field:u64 bo_size; ...").
        field=$(awk '/^[[:space:]]*field:/ && $0 !~ /common_/ { name = $0; sub(/;.*/, "", name); sub(/.*[[:space:]]/, "", name); if (name ~ /size/) { print name; exit } }' "$INSTANCE/events/$MOVE_EVENT/format" 2>/dev/null)
        if [ "$BO_SIZE" -eq 0 ]; then
            [ "$(cat "$INSTANCE/events/$MOVE_EVENT/filter" 2>/dev/null)" = none ] || put "events/$MOVE_EVENT/filter" 0          # a new instance has none
            if [ "$(cat "$INSTANCE/events/$MOVE_EVENT/filter" 2>/dev/null)" = none ]; then
                filter_note="$MOVE_EVENT (no filter, as asked with BO_SIZE=0: every buffer of every size is recorded)"
            else
                filter_note="$MOVE_EVENT (BO_SIZE=0 ASKED FOR NO FILTER, BUT THE EVENT HAS ONE: $(cat "$INSTANCE/events/$MOVE_EVENT/filter" 2>/dev/null))"
            fi
        elif [ -n "$field" ] && put "events/$MOVE_EVENT/filter" "$field == $BO_SIZE"; then
            filter_note="$MOVE_EVENT ($field == $BO_SIZE)"
        else
            put "events/$MOVE_EVENT/filter" 0
            filter_note="$MOVE_EVENT (NOT FILTERED: every buffer of every size is recorded; the kernel refused the filter or names no size field)"
        fi
        put "events/$MOVE_EVENT/enable" 1 || filter_note="$MOVE_EVENT IS MISSING"
    else
        filter_note="$MOVE_EVENT IS MISSING"
    fi

    # The functions: only those that this kernel can trace, and only in the compositor's own threads.
    found=$(awk -v want="$FUNCTIONS" 'BEGIN { n = split(want, w, " "); for (i = 1; i <= n; i++) need[w[i]] = 1 } ($1 in need) && !seen[$1]++ { print $1 }' "$TRACEFS/available_filter_functions" 2>/dev/null)
    missing=""
    for name in $FUNCTIONS; do
        printf '%s\n' "$found" | grep -qx "$name" || missing="$missing $name"
    done
    tracer=nop
    if [ -z "$found" ]; then
        say "none of the functions can be traced on this kernel (available_filter_functions); only the tracepoints are recorded"
    elif ! { printf '%s\n' "$found" >"$INSTANCE/set_ftrace_filter"; } 2>/dev/null || [ "$(filtered)" -lt "$(printf '%s\n' "$found" | wc -l)" ]; then
        fail 4 "the list of functions was not taken (set_ftrace_filter). Without it every function of the kernel would be recorded, so nothing is started"
    elif ! put set_ftrace_pid "$traced" || ! all_there "$traced"; then
        fail 4 "the list of threads was not taken (set_ftrace_pid). Without it every program's calls would be recorded, so nothing is started"
    else
        # Recording is still off. The tracer is chosen first and its options are set then: a kernel may show a tracer's options only while that tracer is chosen.
        for name in function_graph function; do
            if grep -qw "$name" "$INSTANCE/available_tracers" 2>/dev/null && put current_tracer "$name"; then
                if [ "$name" = function_graph ] && ! graph_columns; then
                    say "the tracer function_graph cannot show the time, the CPU and the task in an instance on this kernel, and analyze.py needs them"
                    continue
                fi
                tracer=$name
                break
            fi
            say "the tracer $name cannot be used in an instance on this kernel"
        done
        if [ "$tracer" = function_graph ]; then
            set_option funcgraph-duration 1
            set_option funcgraph-tail 1 >/dev/null    # the function's name at each end, also without return values
            if [ -e "$INSTANCE/options/funcgraph-retval" ] && put options/funcgraph-retval 1; then
                retval=yes
                [ -e "$INSTANCE/options/funcgraph-retval-hex" ] && put options/funcgraph-retval-hex 0
            fi
            # The arguments of each call ("amdgpu_bo_pin(bo=0x..., domain=0x4)"). The kernel takes the tracer out and in again for this option; recording is still off.
            if [ "$FUNC_ARGS" != yes ]; then
                arguments="no (FUNC_ARGS=$FUNC_ARGS)"
            elif [ -e "$INSTANCE/options/funcgraph-args" ]; then
                if put options/funcgraph-args 1 && [ "$(cat "$INSTANCE/options/funcgraph-args" 2>/dev/null)" = 1 ]; then
                    arguments="yes (funcgraph-args)"
                else
                    arguments="no (funcgraph-args could not be set)"
                fi
                # The thread list must have outlived that: without it every program's calls would be recorded.
                all_there "$traced" || fail 4 "the list of threads was lost when funcgraph-args was set (set_ftrace_pid), so nothing is started"
            fi
        fi
        [ "$tracer" = function ] && say "FALLBACK: the tracer 'function' records the same calls, without their ends, durations and return values"
        [ "$tracer" = nop ] && { put current_tracer nop; say "NO FUNCTION TRACER: only the tracepoints are recorded"; }
    fi
    [ -z "$missing" ] || say "not traceable on this kernel and left out:$missing"

    put tracing_on 1 || fail 4 "recording could not be switched on (tracing_on)"
    trap - EXIT
    say "recording in $INSTANCE"
    say "tracer $tracer, return values: $retval, functions: $(printf '%s' "$found" | wc -w) of $(printf '%s' "$FUNCTIONS" | wc -w)"
    [ "$tracer" != function_graph ] || say "arguments of the calls: $arguments"
    say "threads of $COMPOSITOR: $(printf '%s' "$traced" | wc -w) recorded, $left_out of Mesa left out"
    say "tracepoints: $check_note; $filter_note"
    say "buffer: $kib KiB for each of $cpus CPUs, clock mono"
}

# How many functions the instance's filter names. 0: none, or it cannot be read, or it is the kernel's "#### all functions enabled ####". The kernel lists every
# function that a name matches, so there may be more lines than names.
filtered() {
    local n
    n=$(grep -vc '^#' "$INSTANCE/set_ftrace_filter" 2>/dev/null)
    echo "${n:-0}"
}

# all_there "tid tid ...": every one of them is in set_ftrace_pid.
all_there() {
    local tid
    for tid in $1; do
        grep -qw "$tid" "$INSTANCE/set_ftrace_pid" || return 1
    done
}

# give FILE...: under sudo, to the one who called it. Only what this tool made itself.
give() {
    [ -n "${SUDO_UID:-}" ] || return 0
    chown "$SUDO_UID:${SUDO_GID:-$SUDO_UID}" "$@" 2>/dev/null || say "could not give $* to the user $SUDO_UID"
}

stop() {
    local out=${1:-} cpu packer file written=yes made=no
    [ -n "$out" ] || fail 2 "say where the trace shall go: trace.sh stop OUTDIR"
    [ -d "$INSTANCE" ] || fail 1 "there is no instance $INSTANCE: nothing was recorded"
    [ -e "$out" ] || made=yes
    if ! mkdir -p "$out" || [ ! -w "$out" ]; then
        fail 2 "$out cannot be written; the instance is left as it is"
    fi
    [ "$made" = no ] || give "$out"
    put tracing_on 0 || say "recording could not be switched off (tracing_on); the trace may still grow while it is read"
    {
        echo "kernel: $(uname -r)"
        echo "instance: instances/${INSTANCE##*/}"
        echo "tracer: $(cat "$INSTANCE/current_tracer" 2>/dev/null)"
        echo "clock: $(cat "$INSTANCE/trace_clock" 2>/dev/null)"
        echo "buffer_size_kb: $(cat "$INSTANCE/buffer_size_kb" 2>/dev/null)"
        echo "options:"
        for file in "$INSTANCE"/options/funcgraph-* "$INSTANCE"/options/sleep-time "$INSTANCE"/options/latency-format "$INSTANCE"/options/context-info; do
            [ -e "$file" ] && echo "  ${file##*/}=$(cat "$file" 2>/dev/null)"
        done
        echo "functions (set_ftrace_filter):"
        sed 's/^/  /' "$INSTANCE/set_ftrace_filter" 2>/dev/null
        echo "functions wanted: $FUNCTIONS"
        echo "threads (set_ftrace_pid): $(tr '\n' ' ' <"$INSTANCE/set_ftrace_pid" 2>/dev/null)"
        echo "threads of $COMPOSITOR now (tid name):"
        compositor_threads | sed 's/^/  /'
        for file in "$CHECK_EVENT" $PICTURE_EVENTS "$MOVE_EVENT"; do
            echo "event $file: enable=$(cat "$INSTANCE/events/$file/enable" 2>/dev/null) filter=$(cat "$INSTANCE/events/$file/filter" 2>/dev/null)"
        done
        # From the instance itself, not from what this call was given: what was recorded is what the filter let through.
        case "$(cat "$INSTANCE/events/$MOVE_EVENT/filter" 2>/dev/null)" in
        none | 0) echo "moves of buffers: every amdgpu_bo_move was recorded, of every size and of every program (the event has no filter)" ;;
        *) echo "moves of buffers: only those that pass the event's filter were recorded" ;;
        esac
        echo "per CPU (from per_cpu/*/stats; 'overrun' and 'dropped events' count what the buffer lost):"
        for cpu in "$INSTANCE"/per_cpu/cpu[0-9]*; do
            [ -r "$cpu/stats" ] || continue
            awk -v cpu="${cpu##*/}" -F': *' '{ v[$1] = $2 } END { printf "  %s entries=%s overrun=%s commit_overrun=%s dropped_events=%s bytes=%s\n", cpu, v["entries"], v["overrun"], v["commit overrun"], v["dropped events"], v["bytes"] }' "$cpu/stats"
        done
        cat "$INSTANCE"/per_cpu/cpu[0-9]*/stats 2>/dev/null |
            awk -F': *' '$1 == "entries" { e += $2 } $1 == "overrun" { o += $2 } $1 == "dropped events" { d += $2 } END { printf "all CPUs: entries=%d overrun=%d dropped_events=%d\n", e, o, d }'
    } >"$out/trace-setup.txt"
    give "$out/trace-setup.txt"

    if command -v xz >/dev/null 2>&1; then
        packer="xz -T0 -3" file="$out/trace.txt.xz"
    else
        packer="gzip" file="$out/trace.txt.gz"
    fi
    # The file `trace` has to be read while the tracer is still chosen: its lines are printed by that tracer.
    # shellcheck disable=SC2086  # the packer's options are words
    if $packer <"$INSTANCE/trace" >"$file"; then
        give "$file"
        say "$(tail -n 1 "$out/trace-setup.txt")"
        say "wrote $file ($(wc -c <"$file") bytes) and $out/trace-setup.txt"
    else
        written=no
        say "THE TRACE COULD NOT BE WRITTEN to $file; it is lost, because the instance is removed in any case"
    fi
    remove_instance || fail 4 "THE INSTANCE COULD NOT BE REMOVED. Nothing is recorded any more, but its buffers stay until: rmdir $INSTANCE"
    say "the instance is removed"
    [ "$written" = yes ] || exit 6
}

case "${1:-}" in
start)
    start "${2:-}"
    ;;
stop)
    stop "${2:-}"
    ;;
status)
    if [ -d "$INSTANCE" ]; then
        say "the instance exists: tracer $(cat "$INSTANCE/current_tracer" 2>/dev/null), tracing_on $(cat "$INSTANCE/tracing_on" 2>/dev/null)"
    else
        say "there is no instance"
        exit 1
    fi
    ;;
*)
    fail 2 "usage: trace.sh start [KiB per CPU] | stop OUTDIR | status"
    ;;
esac
