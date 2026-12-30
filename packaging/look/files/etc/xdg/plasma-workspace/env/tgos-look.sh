# What Plasma does not do by itself when TGOS's look is new or has changed. Plasma reads this file before it reads any setting. All of it runs in a shell of its
# own: an error in here must not cost the desktop the variables that the other files of this folder set.
(
config="$HOME/.config"
case ${XDG_CONFIG_HOME:-} in /*) config="$XDG_CONFIG_HOME" ;; esac
mark="$config/tgos/look-3"
looks=/usr/share/plasma/look-and-feel
bar="$config/plasma-org.kde.plasma.desktop-appletsrc"
put_down() { XDG_CONFIG_DIRS=/none kwriteconfig6 "$@"; }                  # KDE's program leaves out what the system's or the copied settings say as well, and those change

# An account from before the look: its panel becomes the floating bar, once. A try that fails or is cut off is made again at the next login, three times at most.
# Where nothing can be written, nothing is tried
if [ ! -e "$mark" ] && [ -x /usr/libexec/tgos/look-for-this-account ] && mkdir -p "$config/tgos" && echo try >> "$mark.tries"; then
    said=$(timeout 10 /usr/libexec/tgos/look-for-this-account "$config" 2>&1)
    code=$?
    logger -t tgos-look -- "$said (exit $code)"
    if [ "$code" = 0 ] || [ "$(grep -c try "$mark.tries")" -ge 3 ]; then
        : > "$mark" && rm -f "$mark.tries"
    fi
elif [ -e "$mark" ] && grep -qE '^plugin=org\.kde\.plasma\.(networkmanagement|bluetooth|battery|brightness)$' "$bar"; then
    # one of KDE's parts that the status panel replaces, which a theme's bar or restored settings brought since, would be an empty square. Inside a tray, where it does no harm, it stays
    timeout 10 /usr/libexec/tgos/look-for-this-account "$config"
fi

# An account that had no browser at its first login has lost the browser's place in the bar: Plasma saves only what it finds. It gets the place back once, as soon as something opens
# web pages, in a bar that nobody has arranged: this look's, or the one of the versions before it. With a browser at the first login, when there is no bar yet, it has its place already
games=applications:steam.desktop,applications:net.lutris.Lutris.desktop store=applications:io.github.kolunmi.Bazaar.desktop
ours="preferred://filemanager,$games,$store,applications:org.tgos.Dashboard.desktop,applications:systemsettings.desktop"
before="$games,applications:org.kde.konsole.desktop,$store,applications:io.github.ublue_os.yafti_gtk.desktop,preferred://filemanager"
if [ ! -e "$config/tgos/browser" ] && grep -qsE '^MimeType=(.*;)?x-scheme-handler/http(;|$)' \
        "${XDG_DATA_HOME:-$HOME/.local/share}"/applications/*.desktop "$HOME"/.local/share/flatpak/exports/share/applications/*.desktop \
        /var/lib/flatpak/exports/share/applications/*.desktop /usr/share/applications/*.desktop; then
    mkdir -p "$config/tgos" && : > "$config/tgos/browser" && [ -w "$bar" ] &&
        sed -i -E --follow-symlinks "s#^launchers=($ours|$before)\$#launchers=preferred://browser,\1#" "$bar"
fi

# back from a version without the look, which had to take another picture (see look-is-gone.sh): each screen gets its own again
if [ -s "$config/tgos/picture" ] && [ -w "$bar" ]; then
    grep -xE '[0-9]+ [A-Za-z0-9:/._-]+' "$config/tgos/picture" | while read -r screen picture; do
        sed -i --follow-symlinks "/^\[Containments\]\[$screen\]\[Wallpaper\]\[org\.kde\.image\]\[General\]\$/,/^\[/s|^Image=/usr/share/wallpapers/convergence.jxl\$|Image=$picture|" "$bar"
    done
    rm -f "$config/tgos/picture"
fi
# the names of TGOS's that such a version took out come back as well, where nobody has chosen another since
if [ -s "$config/tgos/names" ]; then
    while read -r file group key name; do
        sed -n "/^\[$group\]\$/,/^\[/p" "$config/$file" | grep -q "^$key=" || put_down --file "$config/$file" --group "$group" --key "$key" "$name"
    done < "$config/tgos/names"
    rm -f "$config/tgos/names"
fi

# Plasma copies the settings of a look into the account, and again only when another look is chosen. An update that changes TGOS's look makes it copy them
# again. What a person chose is in other files and stays. Each login keeps both looks as they are now: whoever chooses one during the day gets that one
kept="$config/kdedefaults"
name=$(sed -n 's/^LookAndFeelPackage=//p' "$config/kdeglobals" /etc/xdg/kdeglobals | head -n 1)
now=$(cat "$kept/package")
color() { sed -n 's/^ColorScheme=//p' "$1" | head -n 1; }
again() {
    # a color scheme that a person chose alone is in the file of their own until an update changes these colors; then Plasma moves the choice to the copied settings
    was="$config/tgos/$now.defaults"
    [ -f "$was" ] || was="$looks/$now/contents/defaults"
    mine=$(color "$kept/kdeglobals")
    if [ -n "$mine" ] && [ -n "$(color "$was")" ] && [ "$mine" != "$(color "$was")" ] && [ -z "$(color "$config/kdeglobals")" ]; then
        put_down --file "$config/kdeglobals" --group General --key ColorScheme "$mine"
    fi
}
case $name in org.tgos.*.desktop)
    if [ -f "$looks/$name/contents/defaults" ]; then
        if [ "$name" != "$now" ]; then
            [ -z "$now" ] || again                                     # Plasma is about to copy it
        elif [ -f "$config/tgos/$name.defaults" ] && ! cmp -s "$looks/$name/contents/defaults" "$config/tgos/$name.defaults"; then
            again
            rm -f "$kept/package"
        fi
    fi ;;
esac
# TGOS's looks name no window frame, no pictures for Alt+Tab, no pointer and no letters, so that somebody who chooses others keeps them. What the look before them named stays in the
# copied settings: out with it. With a look of KDE's, windows have KDE's frame and buttons
copied="$kept/kwinrc"
case $name in
org.tgos.*.desktop)
    if grep -qE '^(library|NoPlugin|ButtonsOn(Left|Right)|LayoutName)=' "$copied"; then
        sed -i --follow-symlinks -e '/^\[org\.kde\.kdecoration2\]$/,/^\[/{/^\(library\|theme\|NoPlugin\|ButtonsOnLeft\|ButtonsOnRight\)=/d}' -e '/^\[TabBox\]$/,/^\[/{/^LayoutName=/d}' "$copied"
    fi
    ! grep -q '^cursorTheme=' "$kept/kcminputrc" || sed -i --follow-symlinks '/^\[Mouse\]$/,/^\[/{/^cursorTheme=/d}' "$kept/kcminputrc"
    letters='^\(font\|fixed\|smallestReadableFont\|toolBarFont\|menuFont\|activeFont\)='
    ! grep -q "$letters" "$kept/kdeglobals" || sed -i --follow-symlinks -e "/^\[General\]\$/,/^\[/{/$letters/d}" -e "/^\[WM\]\$/,/^\[/{/$letters/d}" "$kept/kdeglobals" ;;
?*)
    if [ -d "$kept" ] && ! grep -q '^ButtonsOnLeft=' "$copied"; then
        frame() { put_down --file "$copied" --group org.kde.kdecoration2 --key "$1" "$2"; }
        grep -qE '^(library|NoPlugin)=' "$copied" || { frame library org.kde.breeze; frame theme Breeze; }
        frame ButtonsOnRight HIAX
        frame ButtonsOnLeft MSE
    fi ;;
esac
for one in org.tgos.dark.desktop org.tgos.light.desktop; do
    if [ -f "$looks/$one/contents/defaults" ] && ! cmp -s "$looks/$one/contents/defaults" "$config/tgos/$one.defaults" && mkdir -p "$config/tgos"; then
        cp -f "$looks/$one/contents/defaults" "$config/tgos/$one.defaults"
    fi
done
# for a version without the look, which somebody may go back to: without this the account would name a look or a window frame that is not there, and the bar would have no signs
leave="$config/plasma-workspace/env/tgos-look-is-gone.sh"
if { case $name in org.tgos.*.desktop) ;; *) grep -qE '^(library=org\.tgos\.frame|Theme=TGOS.*|name=tgos|widgetStyle=TGOS)$' "$config/kwinrc" "$config/kdeglobals" "$config/plasmarc" ;; esac } &&
        ! cmp -s "$leave" /usr/share/tgos/look-is-gone.sh; then
    mkdir -p "$config/plasma-workspace/env" && cp -f /usr/share/tgos/look-is-gone.sh "$leave"
fi
# programs made with GTK 4 read their colors in the account and nowhere else. With a look of TGOS's, Bazzite's file and an older one of TGOS are exchanged, one that somebody has changed
# stays. What isn't there is put there: an account that was made without /etc/skel has neither file, or a gtk.css with nothing but the one line that KDE writes for its own colors. With
# another look the account gets Bazzite's file, which has corners and no colors, in the place of TGOS's
skel=/etc/skel/.config/gtk-4.0 gtk="$config/gtk-4.0" colors=kde_window_geometry.css
put() { mkdir -p "$gtk" && cp --remove-destination "${2:-$skel/$1}" "$gtk/$1.new" && mv -fT "$gtk/$1.new" "$gtk/$1" || rm -f "$gtk/$1.new"; }
nothing() { [ ! -e "$gtk/$1" ] && [ ! -L "$gtk/$1" ]; }
own() { [ -f "$gtk/$1" ] && [ -w "$gtk/$1" ] && [ ! -L "$gtk/$1" ]; }                  # it can be exchanged: a link leads to a file that is kept somewhere else
drawn() { head -n 1 "$gtk/$colors" | grep -q "^/\* TGOS's look"; }
case $name in
org.tgos.*.desktop)
    if nothing gtk.css || { nothing $colors && own gtk.css && grep -q . "$gtk/gtk.css" && ! grep -qvE "^(@import '(colors|window_decorations)\.css';)?[[:space:]]*\$" "$gtk/gtk.css"; }; then
        put gtk.css
    fi
    if nothing $colors; then
        ! grep -qF "@import '$colors';" "$gtk/gtk.css" || put $colors
    elif own $colors && ! cmp -s "$gtk/$colors" $skel/$colors &&
            { drawn || [ "$(sha256sum < "$gtk/$colors")" = "37c0fd3a677ab26a28f68c9657120ea4f0ade6607e4fa51df1a84d0d489afe3b  -" ]; }; then
        put $colors
    fi ;;
?*)
    if [ -f /usr/share/tgos/bazzite-gtk-4.0.css ] && own $colors && drawn; then
        put $colors /usr/share/tgos/bazzite-gtk-4.0.css
    fi ;;
esac
) >/dev/null 2>&1 || :
