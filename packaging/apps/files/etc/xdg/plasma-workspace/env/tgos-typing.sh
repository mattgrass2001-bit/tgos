# Japanese, Korean and Chinese are typed through IBus, which is in the system and which nothing starts. An account in one of these languages gets it as KDE's input method, once for each
# language: who chooses another one in Settings > Virtual Keyboard, or none, keeps that (D-532)
tgos_typing() {
    local config="$HOME/.config" ibus=/usr/share/applications/org.freedesktop.IBus.Panel.Wayland.Gtk3.desktop language mark set now
    case ${XDG_CONFIG_HOME:-} in /*) config="$XDG_CONFIG_HOME" ;; esac
    language=$(sed -n '/^\[Formats\]/,/^\[/s/^LANG=//p' "$config/plasma-localerc" 2>/dev/null | head -n 1)
    language=${language:-${LANG:-}}
    set=$(sed -n '/^\[Wayland\]/,/^\[/s/^InputMethod\(\[[^]]*\]\)\{0,1\}=/=/p' "$config/kwinrc" 2>/dev/null | tail -n 1)
    now=${set#=}
    case $language in
        ja | ja[_.]* | ko | ko[_.]* | zh | zh[_.]*)
            mark="$config/tgos/typing-${language%%[_.]*}"
            mkdir -p "$config/tgos"
            # an empty line there is somebody's "none". The program that it names can be gone: Fcitx5 was part of Bazzite once
            if [ ! -e "$mark" ] && [ -e "$ibus" ] && { [ -z "$set" ] || { [ -n "$now" ] && [ ! -e "$now" ]; }; }; then
                timeout 10 kwriteconfig6 --file "$config/kwinrc" --group Wayland --key InputMethod "$ibus" && now=$ibus
            fi
            : > "$mark"
            ;;
    esac
    # programs of the older window system, Steam among them, ask for the input method by this name
    [ "$now" != "$ibus" ] || export XMODIFIERS="${XMODIFIERS:-@im=ibus}"
}
tgos_typing 2>/dev/null || :
unset -f tgos_typing
