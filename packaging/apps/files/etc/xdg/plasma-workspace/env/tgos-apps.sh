# Once for each account, before its desktop starts: its files keep the programs that opened them, and a new PC asks for a web browser. In a shell of its own: an error in here must not cost
# the desktop the variables that the other files of this folder set
(
config="$HOME/.config"
case ${XDG_CONFIG_HOME:-} in /*) config="$XDG_CONFIG_HOME" ;; esac
mark="$config/tgos/apps-1"
# a try that fails is made again at the next sign-in, three times at most
if [ ! -e "$mark" ] && [ -x /usr/libexec/tgos/apps-for-this-account ] && mkdir -p "$config/tgos" && echo try >> "$mark.tries"; then
    said=$(timeout 10 /usr/libexec/tgos/apps-for-this-account "$config" 2>&1)
    code=$?
    logger -t tgos-apps -- "$said (exit $code)"
    if [ "$code" = 0 ] || [ "$(grep -c try "$mark.tries")" -ge 3 ]; then
        : > "$mark" && rm -f "$mark.tries"
    fi
fi
) >/dev/null 2>&1 || :
