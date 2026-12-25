# The menu has the entry for choosing a graphics card only on a PC with more than one. The program's own entry is hidden (packaging/look/names.py), and a second one, which is
# visible, lies in a folder that is read only when this adds it. A card counts by its place in the PC (class 03 of PCI), so one whose driver sleeps or was not loaded counts too.
tgos_cards=0
for tgos_card in /sys/bus/pci/devices/*/class; do
    [ -r "$tgos_card" ] && read -r tgos_class < "$tgos_card" || continue
    case $tgos_class in 0x03*) tgos_cards=$((tgos_cards + 1)) ;; esac
done
case ":${XDG_DATA_DIRS:=/usr/local/share:/usr/share}:" in
    *:/usr/share/tgos/graphics-cards:*) ;;                          # from an earlier sign-in of this start
    *) [ "$tgos_cards" -lt 2 ] || XDG_DATA_DIRS="/usr/share/tgos/graphics-cards:$XDG_DATA_DIRS" ;;
esac
export XDG_DATA_DIRS
unset tgos_cards tgos_card tgos_class
