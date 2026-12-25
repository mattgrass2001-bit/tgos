#!/usr/bin/bash
# The letters of the start picture (D-525). Before the disk is open Plymouth knows one font, the file /usr/share/fonts/Plymouth.ttf, and
# plymouth-populate-initrd makes that a link to the font that fontconfig names when it is asked for nothing in particular. Here it becomes a link
# to the font of the rest of TGOS. The other font stays: another of Plymouth's links can lead to it, and Plymouth ends without the font of its text.
# The file for plymouth-start.service brings a disk's question as text when Plymouth has crashed.

check() {
    # shellcheck disable=SC2154  # dracut's own variables
    [[ -f "${dracutsysrootdir-}/usr/share/plymouth/themes/tgos/tgos.plymouth" ]] || return 1
    return 0
}

depends() {
    echo plymouth
}

install() {
    local font=/usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf link=/usr/share/fonts/Plymouth.ttf unit=/usr/lib/systemd/system/plymouth-start.service.d/50-tgos-question.conf
    # shellcheck disable=SC2154
    [[ -L "$initdir$link" ]] || { derror "tgos-look: Plymouth's font is not at $link any more"; return 1; }
    inst_simple "$font" || { derror "tgos-look: $font is missing"; return 1; }
    inst_simple "$unit" || { derror "tgos-look: $unit is missing"; return 1; }
    ln -sfn "$font" "$initdir$link"
}
