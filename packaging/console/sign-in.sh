# At each sign-in, before the desktop starts: whether to start in console mode. The switch in its settings writes an entry of the autostart list.
# After console mode has ended by itself, the next sign-in leads to the desktop, once.
tgos_entry="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/org.tgos.Console.desktop"
tgos_failed="${XDG_STATE_HOME:-$HOME/.local/state}/tgos/console-failed"
if [ -n "$XDG_RUNTIME_DIR" ]; then
    rm -f "$XDG_RUNTIME_DIR/tgos-console-first"
    if [ -e "$tgos_failed" ]; then
        rm -f "$tgos_failed"
    elif [ -f "$tgos_entry" ] && ! grep -qi '^Hidden *= *true' "$tgos_entry"; then
        true 2>/dev/null > "$XDG_RUNTIME_DIR/tgos-console-first" || true      # not ":", with which sh would end the whole script where it can't write
    fi
fi
unset tgos_entry tgos_failed
