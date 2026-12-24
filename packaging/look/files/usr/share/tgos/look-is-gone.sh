# TGOS writes this file into an account that uses its look. In a version of the system without that look, Plasma then takes the one that is there.
(
config="$HOME/.config"
case ${XDG_CONFIG_HOME:-} in /*) config="$XDG_CONFIG_HOME" ;; esac
gone() { case $1 in org.tgos.*) [ ! -d "/usr/share/plasma/look-and-feel/$1" ] ;; *) false ;; esac }
if [ -f "$config/kdedefaults/package" ] && read -r name < "$config/kdedefaults/package" && gone "$name"; then
    rm -f "$config/kdedefaults/package"
fi
if name=$(sed -n 's/^LookAndFeelPackage=//p' "$config/kdeglobals" | head -n 1) && gone "$name"; then
    sed -i --follow-symlinks '/^LookAndFeelPackage=org\.tgos\./d' "$config/kdeglobals"
fi
) >/dev/null 2>&1 || :
