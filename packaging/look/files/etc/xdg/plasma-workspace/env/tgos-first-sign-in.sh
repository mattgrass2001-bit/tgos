# Decides once for each account whether it gets the welcome (/usr/libexec/tgos/welcome), before the desktop starts. That is the one moment when the answer is certain: a
# new account has none of the files that Plasma and its window manager write at their first start, and every account that has ever seen a desktop has them, whichever version
# made it. An account from before the welcome gets "done" and keeps what it has: its own autostart file for Steam too. All of it runs in a shell of its own, as in tgos-look.sh.
(
config="$HOME/.config" state="$HOME/.local/state"
case ${XDG_CONFIG_HOME:-} in /*) config="$XDG_CONFIG_HOME" ;; esac
case ${XDG_STATE_HOME:-} in /*) state="$XDG_STATE_HOME" ;; esac
if [ ! -e "$state/tgos/welcome" ] && mkdir -p "$state/tgos"; then
    word=waiting
    for file in plasma-org.kde.plasma.desktop-appletsrc plasmashellrc kwinoutputconfig.json; do
        [ ! -e "$config/$file" ] || word=done
    done
    echo "$word" > "$state/tgos/welcome"
    # made by an older version and never used: Steam waits for the welcome here too
    [ "$word" = done ] || ! cmp -s "$config/autostart/steam.desktop" /usr/share/tgos/steam-at-sign-in.desktop || rm -f "$config/autostart/steam.desktop"
fi
# Setup Portal opens from the menu, and by itself only for somebody who switched that on in the window of Bazzite's own Portal: that wrote a file with other words. These two are what new accounts
# got from Bazzite, and from TGOS with its own name in it
portal="$config/autostart/bazzite-portal.desktop"
if [ -f "$portal" ]; then
    case $(sha256sum < "$portal") in afc113c4752f735694a1d9d9c8184b81cd8bbb6e3fca7240cbb632e9f80a7f76* | 756365a6c4aee1120f931d7895697c916c96370eb4d2045b76852d104c6427f7*) rm -f "$portal" ;; esac
fi
) >/dev/null 2>&1 || :
