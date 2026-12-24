# Two things that Plasma does not do by itself when TGOS's look is new or has changed. Plasma reads this file before it reads any setting.
tgos_config="${XDG_CONFIG_HOME:-$HOME/.config}"
# an account from before the look: its panel becomes the floating bar, once
if [ ! -e "$tgos_config/tgos/look-1" ] && [ -x /usr/libexec/tgos/look-for-this-account ]; then
    mkdir -p "$tgos_config/tgos" && : > "$tgos_config/tgos/look-1" && timeout 10 /usr/libexec/tgos/look-for-this-account "$tgos_config" || :
fi
# Plasma copies the settings of a look into the account, and again only when another look is chosen. An update that changes TGOS's look makes it copy
# them again. What a person chose is in other files and stays.
if [ -f "$tgos_config/kdedefaults/package" ]; then
    read -r tgos_name < "$tgos_config/kdedefaults/package" || :
    case $tgos_name in
        org.tgos.*.desktop)
            tgos_new="/usr/share/plasma/look-and-feel/$tgos_name/contents/defaults"
            if [ -f "$tgos_new" ] && ! cmp -s "$tgos_new" "$tgos_config/kdedefaults/tgos-look"; then
                cp -f "$tgos_new" "$tgos_config/kdedefaults/tgos-look" && rm -f "$tgos_config/kdedefaults/package"
            fi ;;
    esac
fi
unset tgos_config tgos_name tgos_new
