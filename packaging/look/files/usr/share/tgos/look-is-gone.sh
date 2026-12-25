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
# somebody who chose TGOS's window frame by hand. Windows get KDE's by themselves, but programs made with GTK would have buttons that nobody can see
if [ ! -e /usr/lib64/qt6/plugins/org.kde.kdecoration3/org.tgos.frame.so ] && grep -q '^library=org\.tgos\.frame$' "$config/kwinrc"; then
    sed -i --follow-symlinks -e '/^library=org\.tgos\.frame$/d' -e '/^theme=TGOS$/d' "$config/kwinrc"
fi
bar="$config/plasma-org.kde.plasma.desktop-appletsrc"
if [ ! -d /usr/share/wallpapers/TGOS ] && [ -e /usr/share/wallpapers/convergence.jxl ]; then
    # the number of each screen that shows a picture of TGOS's, and the picture
    pictures=$(awk -F '[][]' '/^\[/ { screen = /^\[Containments\]\[[0-9]+\]\[Wallpaper\]\[org\.kde\.image\]\[General\]$/ ? $4 : "" }
        screen != "" && $0 ~ "^Image=(file://)?/usr/share/wallpapers/TGOS[A-Za-z0-9/._-]*$" { print screen " " substr($0, 7) }' "$bar")
    if [ -n "$pictures" ] && mkdir -p "$config/tgos" && echo "$pictures" > "$config/tgos/picture"; then
        sed -i -E --follow-symlinks 's#^Image=(file://)?/usr/share/wallpapers/TGOS[A-Za-z0-9/._-]*$#Image=/usr/share/wallpapers/convergence.jxl#' "$bar"
    fi
fi
# the colors of programs made with GTK 4: this version's own file, or none
colors="$config/gtk-4.0/kde_window_geometry.css"
mark="^/\* TGOS's look"
if [ ! -L "$colors" ] && head -n 1 "$colors" | grep -q "$mark" && ! head -n 1 /etc/skel/.config/gtk-4.0/kde_window_geometry.css | grep -q "$mark"; then
    cp /etc/skel/.config/gtk-4.0/kde_window_geometry.css "$colors.new" && mv -f "$colors.new" "$colors" || rm -f "$colors.new" "$colors"
fi
) >/dev/null 2>&1 || :
