# TGOS recipes. Bazzite's justfile imports this file as its optional "60-custom.just" (the Universal Blue slot for
# derived images). Bazzite's own recipes stay available, including `ujust enroll-secure-boot-key`. Of two recipes with
# one name the one in this file runs: that is how `ujust check-anticheat` loses Bazzite's options that change the
# protected kernel parameters (image/build/rollback-check.py relies on it, and build.sh looks).

# Check this PC: does it meet the security requirements of Easy Anti-Cheat for Linux, and if not, what to do
[group("tgos")]
[no-exit-message]
tgos-status:
    #!/usr/bin/bash
    # pkexec refuses to run for somebody whose login shell is not in /etc/shells (Homebrew's zsh, for example), hence SHELL.
    # The exit status of `tgos status` is the verdict (0 met, 1 not met, 3 met on a virtual TPM): 1 and 3 are no error of this recipe.
    # [no-exit-message], here and below: just's "error: recipe ... failed" is no news to a player. So each way out that isn't a success says what happened itself.
    SHELL=/usr/bin/bash pkexec /usr/bin/tgos status
    rc=$?
    case $rc in
        1|3) exit 0 ;;
        126) echo "You closed the password window, so this PC wasn't checked." >&2 ;;
        127) echo "The system didn't allow it, so this PC wasn't checked. It needs the password of an administrator on this PC." >&2 ;;
    esac
    exit $rc

# Which of your installed games have a Linux path, and which need Windows: "all" also lists every game TGOS knows (reads the lists of Steam, the Epic Games Launcher, Heroic, Lutris and other launchers; no password, sends nothing)
[group("tgos")]
[no-exit-message]
tgos-games *WHAT:
    #!/usr/bin/bash
    # Not through pkexec: the command reads the libraries of the user who runs it, and refuses root. Exit 1 (no game library found) is an
    # answer, not an error of this recipe. *WHAT and quote(): all words reach bash as one quoted string, never as code.
    what={{ quote(WHAT) }}
    case "$what" in
        "") args=() ;;
        all) args=(--all) ;;
        details) args=(--details) ;;
        *) args=(--find="$what") ;;
    esac
    /usr/bin/tgos games "${args[@]}"
    rc=$?
    [[ $rc == 1 ]] || exit $rc

# Why did my game or program close? What the system, the launcher and the anti-cheat wrote, and for a game the security checks this PC passed and failed. Add a word of the name, or: list, notices-off, notices-on
[group("tgos")]
[no-exit-message]
tgos-why *WHAT:
    #!/usr/bin/bash
    # Not through pkexec: the command reads the logs of the user who runs it, and refuses root. Exit 1 (no such game in the logs) is an
    # answer, not an error of this recipe. *WHAT and quote(): all words reach bash as one quoted string, never as code.
    what={{ quote(WHAT) }}
    case "$what" in
        "") args=() ;;
        list) args=(--list) ;;
        notices-off|"notices off") args=(--notices off) ;;
        notices-on|"notices on") args=(--notices on) ;;
        *) args=(-- "$what") ;;
    esac
    /usr/bin/tgos why "${args[@]}"
    rc=$?
    [[ $rc == 1 ]] || exit $rc

# Restart into Protected Gaming Mode or General (developer) mode
[group("tgos")]
[no-exit-message]
tgos-mode MODE="":
    #!/usr/bin/bash
    mode={{ quote(MODE) }}
    case "${mode,,}" in
        ""|status)
            /usr/bin/tgos mode status || exit
            echo
            echo "To change it: ujust tgos-mode protected, or: ujust tgos-mode general. Both restart the PC."
            exit 0 ;;
        protected|general) ;;
        *) echo "There's no mode called '$mode'. Use: ujust tgos-mode protected, or: ujust tgos-mode general" >&2; exit 2 ;;
    esac
    # The restart ends everybody's programs. If somebody else is still logged in, this says so and asks; it changes nothing itself.
    /usr/bin/tgos mode --ask-first || exit
    SHELL=/usr/bin/bash pkexec /usr/bin/tgos mode "${mode,,}" --reboot
    rc=$?
    case $rc in
        126) echo "You closed the password window, so nothing was changed." >&2 ;;
        127) echo "The system didn't allow it, so nothing was changed. It needs the password of an administrator on this PC." >&2 ;;
    esac
    exit $rc

# Put back the kernel parameters of Protected Gaming Mode on the default boot entry, if some were removed
[group("tgos")]
[no-exit-message]
tgos-restore-parameters:
    #!/usr/bin/bash
    list=/usr/lib/bootc/kargs.d/10-tgos-protected.toml
    mapfile -t args < <(sed -nE 's/^ *"([^"]+)",?$/--append-if-missing=\1/p' "$list")
    (( ${#args[@]} > 5 )) || { echo "This system has no list of TGOS's parameters ($list), so nothing was changed."; exit 1; }
    SHELL=/usr/bin/bash pkexec rpm-ostree kargs --unchanged-exit-77 "${args[@]}"
    rc=$?
    case $rc in
        0) echo "The protection settings are back. Restart the PC now, then check with: ujust tgos-status" ;;
        77) echo "No protection setting is missing, so nothing was changed. If you put some back just now, restart the PC to use them."; exit 0 ;;
        126) echo "You closed the password window, so nothing was changed." >&2 ;;
        127) echo "The system didn't allow it, so nothing was changed. It needs the password of an administrator on this PC." >&2 ;;
        *) echo "Nothing was changed. The message above says why. Try again in a minute." >&2 ;;
    esac
    exit $rc

# Bazzite's own readiness check for Easy Anti-Cheat Linux v2: an independent second opinion beside tgos-status
[group("gaming")]
[no-exit-message]
check-anticheat ACTION="":
    #!/usr/bin/bash
    # Bazzite's recipe can also change the boot entry (--set-kargs, --unset-kargs). On TGOS these parameters belong to Protected Gaming Mode: without them
    # the next start is no longer that mode, and nothing would say so. So its check runs here, and the two options only explain TGOS's way.
    case "{{ ACTION }}" in
        "")
            echo "Before you change a BIOS setting or delete a key: have the passphrase of an encrypted disk ready, and the BitLocker recovery key if this PC has Windows. The next start may ask for them."
            echo
            SHELL=/usr/bin/bash exec /usr/bin/just --justfile /usr/share/ublue-os/just/96-bazzite-anticheat.just check-anticheat ;;
        --unset-kargs)
            echo "Nothing changed. On TGOS these kernel parameters belong to Protected Gaming Mode. To run without them, change the mode; that takes one restart,"
            echo "and Protected Gaming Mode stays as it is for the next time:"
            echo "  ujust tgos-mode general      restart into General mode (games with Easy Anti-Cheat for Linux may refuse to start there)"
            echo "  ujust tgos-mode protected    restart into Protected Gaming Mode" ;;
        --set-kargs)
            echo "Nothing changed. Protected Gaming Mode has these kernel parameters already, and more of them."
            echo "  ujust tgos-mode protected         restart into Protected Gaming Mode, if this is General mode"
            echo "  ujust tgos-restore-parameters     put the parameters back, if something removed them from the boot entry" ;;
        *)
            echo "usage: ujust check-anticheat"
            exit 2 ;;
    esac
    exit 1

# Fixes for everyday annoyances that you turn on yourself (a Bluetooth headset that drops to call quality, sound that pops after a pause, a cursor that flickers). They change only your own settings
[group("gaming")]
[no-exit-message]
tgos-tweaks $NAME="" $ACTION="":
    #!/usr/bin/bash
    set -euo pipefail
    # The files go into the settings of the person who plays: as root they would land in root's.
    (( EUID != 0 )) || { echo "Run this as the person who plays, not as root: the files go into that person's own settings."; exit 1; }
    args=()
    [[ -z $NAME ]] || args+=("$NAME")
    [[ -z $ACTION ]] || args+=("$ACTION")
    exec /usr/libexec/tgos/tgos-tweak "${args[@]}"

# Let OpenRGB light memory modules and the mainboard: gives every program of yours the mainboard's bus (on), or takes it back (off)
[group("hardware")]
tgos-mainboard-bus ACTION="status":
    #!/usr/bin/bash
    case {{ quote(ACTION) }} in
        status) exec /usr/libexec/tgos/tgos-mainboard-bus status ;;
        on|off)
            SHELL=/usr/bin/bash exec pkexec /usr/libexec/tgos/tgos-mainboard-bus {{ quote(ACTION) }} ;;
        *) echo "usage: ujust tgos-mainboard-bus [on|off]"; exit 2 ;;
    esac

# Check, without changing anything, the folders where Steam keeps games: a drive that is not mounted, a Windows (NTFS) drive, read-only, no permission to write, little space
[group("gaming")]
[no-exit-message]
check-game-drives:
    #!/usr/bin/bash
    exec /usr/libexec/tgos/tgos-game-drives

# Updates of TGOS: see what updates do on this PC ("status", changes nothing), follow all new tested versions, go "back" from a version that causes trouble (updates then skip only that one), "hold" this version, follow the untested builds of the developer branch ("dev"), or change to the image for "nvidia" graphics or back to "desktop"
[group("tgos")]
[no-exit-message]
tgos-updates WHAT="":
    #!/usr/bin/bash
    set -euo pipefail
    trap 'echo "This stopped before it was done. To see what updates do now, run: ujust tgos-updates status"' ERR
    what="{{ WHAT }}"
    # "back": the previous version starts next (or the older one started from the boot menu stays), and the daily update skips the version
    # left, by the list of tgos-failed-updates; later versions come as usual (E-170, D-085). The program names both versions and asks first.
    [[ $what != back ]] || exec /usr/libexec/tgos/tgos-failed-updates back
    # "status": what updates do on this PC, read only, without a password (E-223, D-111). No word at all follows the tested versions.
    [[ $what != status ]] || exec /usr/libexec/tgos/tgos-failed-updates status
    info=/usr/share/tgos/image-info.json
    data=/usr/lib/tgos/data/update-source.json
    image=$(jq -er .variant "$info")
    status=$(rpm-ostree status --json) || {
        echo "The state of updates can't be read right now (the message above says why), so nothing was changed. Try again in a minute. If it's the same then, restart the PC."
        exit 1
    }
    # The question is printed also when the answer comes from a pipe, and the answer after it, so that a log shows what was asked (fifth review, HARN-11).
    reply() { printf '%s [y/N] ' "$1"; read -r answer || answer=""; [[ -t 0 ]] || echo "$answer"; [[ ${answer,,} == y* ]]; }
    ask() { reply "$1" || { echo "Nothing changed."; exit 1; }; }
    # What pkexec's own exit status means. Any other is the program's.
    allowed() {
        case $1 in
            126) echo "You closed the password window, so nothing was changed." ;;
            127) echo "The system didn't allow it, so nothing was changed. It needs the password of an administrator on this PC." ;;
            *) return 0 ;;
        esac
        exit "$1"
    }
    # Two channels: the tested versions, and the builds that GitHub makes from every change of the developer branch before any test has run
    # on them ("dev", in repositories of their own). A PC stays in its channel for "hold", "nvidia" and "desktop"; no word means the tested versions.
    running=$(jq -r 'first(.deployments[] | select(.booted)) | ."container-image-reference" // ""' <<<"$status")
    channel=tested
    for r in $(jq -er '.dev.desktop, .dev."nvidia-open"' "$data"); do
        case "$running" in *"docker://$r:"*|*"docker://$r@"*) channel=dev ;; esac
    done
    was=$channel; tag=""; pin=""
    case "$what" in
        "") channel=tested ;;
        dev) channel=dev ;;
        hold) if [[ $channel == dev ]]; then          # a developer build has no version tag of its own: it is held by its digest
                  pin=$(jq -er 'first(.deployments[] | select(.booted)) | ."container-image-reference-digest"' <<<"$status") \
                      || { echo "rpm-ostree does not name the digest of the running build: it cannot be held."; exit 1; }
              else tag=$(jq -er .tgos_version "$info"); fi ;;
        nvidia|desktop)
            [[ $what == nvidia ]] && image=nvidia-open || image=desktop
            # A PC that is held on a tested version stays on that version of the other image (both images are published under every version number).
            # A held developer build has no such twin: there the hold ends, and the helper says so.
            held=$(sed -nE 's|.*:([0-9]+\.[0-9]+\.[0-9]+)$|\1|p' <<<"$running")
            [[ $channel != tested || -z $held ]] || tag=$held
            [[ $channel != dev || $running != *@sha256:* ]] || echo "The developer build you run was held. The other image has no build under the same name, so the hold ends: this PC will follow its newest developer build." ;;
        *) echo "usage: ujust tgos-updates [status|back|hold|dev|nvidia|desktop]"; exit 2 ;;
    esac
    if [[ $channel == dev ]]; then
        src=$(jq -er --arg v "$image" --arg p "$pin" '.dev[$v] + (if $p == "" then ":" + .dev.tag else "@" + $p end)' "$data")
    else
        src=$(jq -er --arg v "$image" --arg t "$tag" '.[$v] + ":" + (if $t == "" then .tag else $t end)' "$data")
    fi
    hold="$tag$pin"
    if [[ $channel == dev && $was != dev ]]; then
        echo "Developer builds are made from every change, before any test has run on them. One of them can break this PC."
        echo "The version you run now stays in the boot menu, and 'ujust tgos-updates' brings the tested versions back."
        ask "Follow the developer builds?"
    fi
    # The first deployment starts next: a loaded (staged) update, a version that `bootc rollback` queued, or the default entry when the
    # running one was started once from the boot menu. Versions are named with their image, so desktop and NVIDIA can be told apart, and
    # developer builds also with the start of their digest: every build of the developer branch has the same version number (fifth review, HARN-2).
    q() { jq -r --arg o "ostree-image-signed:docker://$src" --argjson hold "$([[ -n $hold ]] && echo true || echo false)" 'def ref: ."container-image-reference" // "";
        def name: (.version // "unknown") + " (" + ((."container-image-reference" // .origin // "no container image") | sub("^ostree-[a-z-]+:(docker://)?"; ""))
            + (if (ref | test("-dev:")) then ", build " + ((."container-image-reference-digest" // "sha256:unknown") | .[7:19]) else "" end) + ")";
        first(.deployments[] | select(.booted)) as $b | .deployments[0] as $n | '"$1" <<<"$status"; }
    now=$(q '$b | name')
    if [[ $(q 'if ($b | ref) == $o and ($n | ref) == $o and ($n.booted or $n.staged == true) then "done" else "" end') == done ]]; then
        # `bootc switch` changes nothing then, but on a PC with an added package it loads the version again without the package (E-862): greenboot had made the held version, picked in the
        # boot menu, the next start already, and `hold` there asked whether to go on without the packages.
        echo "Nothing to change: version $now runs and follows $src already."
        loaded=$(q '$n.staged == true')
    elif [[ $(q 'if ($n.booted | not) and $n.staged != true and ($b | ref) == $o and ($hold or ($n | ref) != $o) then "same" else "" end') == same ]]; then
        # The running version already follows that address (it was held before, or it is the image or channel asked for), so `bootc switch`
        # would change nothing, and the other version would start again. Make the running one the next start: that lasts, because
        # the updater finds the running image at that address. The other version stays as the previous one. Without "hold" only if the
        # other one follows another address (the other image, a developer build, a held version): two versions at one address are the
        # updater's business, and "hold" is the way to keep one. Also with no word (fifth review, R5M-01): the tested version started from
        # the boot menu after a bad developer build, or the newer version started from the boot menu on a held PC.
        other=$(q '$n | name')
        echo "You run version $now, which already follows $src. The next start would run version $other."
        [[ -z $hold ]] || ask "Make $now the next start, and keep it?"
        # ostree itself puts the running entry first. `bootc rollback` refuses when the other version has changes from rpm-ostree, and `rpm-ostree rollback` would
        # put the entry AFTER the running one first, which is a third version if there is one (fourth review, with the real programs). Judge by the order.
        # The place is read behind the password (D-376): an update that was loaded meanwhile moves it.
        SHELL=/usr/bin/bash pkexec /usr/libexec/tgos/tgos-failed-updates put-first && rc=0 || rc=$?
        if [[ $(rpm-ostree status --json | jq -r '.deployments[0].booted') != true ]]; then
            allowed $rc
            echo "The order did not change (see the message above). Run this again."
            exit 1
        fi
        echo "$now starts next; $other stays as the previous version."
        loaded=false
    else
        # A change of this same version that is loaded for the next start (a kernel parameter from `rpm-ostree kargs` or from
        # `ujust tgos-restore-parameters`) would be replaced by the switch without a trace: it has to start first.
        if [[ $(q 'if $n.staged == true and $n.checksum == $b.checksum and ($n | ref) == ($b | ref) and ($b | ref) != $o then "local" else "" end') == local ]]; then
            echo "A change of this version is loaded for the next start (a kernel parameter, for example). This command would drop it."
            echo "Restart the computer first, then run this again. (To drop that change instead: sudo rpm-ostree cleanup -p)"
            exit 1
        fi
        # `bootc switch` writes a new origin with nothing but the image: every local rpm-ostree change, also one loaded for the next start, is dropped.
        added=$(q '[.deployments[] | select(.booted or .staged == true) | (."requested-packages" // [])[], (."requested-local-packages" // [])[],
            (."requested-local-fileoverride-packages" // [])[], ((."requested-base-removals" // [])[] | "removed: \(.)"),
            ((."requested-base-local-replacements" // [])[] | "replaced: \(.)"),
            ((."requested-base-remote-replacements" // [])[] | if type == "array" then "replaced from \(.[0]): \(.[1] | join(" "))" else "replaced: \(.)" end),
            (if ."regenerate-initramfs" then "initramfs settings" else empty end),
            (if (."initramfs-etc" // []) != [] then "initramfs files" else empty end)] | map(tostring) | unique | join(", ")')
        # The first line can be the running image once more, with a kernel parameter and with the settings since then: the same checksum, but another entry.
        next=$(q 'if $n.booted or ($n.staged == true and $n.checksum == $b.checksum) then "" elif $n.staged == true then "the loaded update " + ($n | name)
            else "version " + ($n | name) + (if $n.checksum == $b.checksum then " with other kernel parameters" else "" end) end')
        # "hold" keeps the running version, and the next restart removes every other one that is not pinned: never without a question, if another version goes.
        # tgos-keep-version (D-157) keeps the next one after the running one if there is room, when it has another image: so that one only may go.
        may_go='def kept: .deployments | map(select(."container-image-reference-digest" != $b."container-image-reference-digest")) as $o
            | if any($o[]; .pinned == true) then empty else .[([.[] | .booted] | index(true)):] | map(select(IN($o[]))) | first // empty | name end; '
        gone=$(q "$may_go"'([.deployments[] | select((.booted or .pinned == true) | not) | select(.checksum != $b.checksum or (. == $n and .staged != true))
            | name + (if .checksum == $b.checksum then " with other kernel parameters" else "" end)] | unique) - [kept] | join(", ")')
        kept=$(q "$may_go"'kept')
        if [[ -n $hold && ( -n $next || -n $gone || -n $kept ) ]]; then
            [[ -z $next ]] || echo "You run version $now. Without hold, the next start would run $next."
            if [[ -n $tag ]]; then this="TGOS $tag"; way="back. That goes back and skips only this version."
            else this="the developer build that runs now"; way="(that brings the tested versions back)."; fi
            echo "This keeps $this and stops all updates."
            [[ -z $gone ]] || echo "The next restart removes: $gone."
            [[ -z $kept ]] || echo "The next restart may${gone:+ also} remove: $kept."
            [[ -n $next || $what != hold ]] || echo "Did $this cause the trouble? Answer no and run: ujust tgos-updates $way"
            ask "Keep $now?"
        fi
        # A version that was picked in the boot menu, and another one starts next: what is loaded from here takes that one's place, with the settings of this one (KI-490).
        # Not where `bootc switch` loads nothing, because this version follows that address already. With an added package it loads the version again without the package (E-862).
        if [[ -z $hold && -n $next && $(q '($n.booted or $n.staged == true or $n.pinned == true) | not') == true && ( -n $added || $(q '($b | ref) == $o') != true ) ]]; then
            echo "You run version $now. The next start would run $next."
            echo "The restart removes $next with the settings that you changed there. To keep them, answer no, restart the PC, and run this again there."
            ask "Go on without them?"
        fi
        if [[ -n $added ]]; then
            echo "This PC has local changes made with rpm-ostree: $added"
            echo "They are not taken along. Make them again after the restart."
            reply "Continue?" || { echo "Nothing changed."; exit 0; }
        fi
        echo "Updates come from $src and must be signed with TGOS's key."
        # The rule is the one in /etc, which tgos-update-rule.service keeps right, also if root has a policy.json of its own in its home.
        SHELL=/usr/bin/bash pkexec env CONTAINERS_POLICY_JSON=/etc/containers/policy.json bootc switch --enforce-container-sigpolicy "$src" || {
            rc=$?
            allowed $rc
            echo "Nothing changed. The message above says why. Usual reasons: no internet connection; \"unauthorized\" or \"manifest unknown\""
            echo "(this version isn't published, or not anymore); a signature that TGOS's rule refuses."
            exit "$rc"
        }
        loaded=$(rpm-ostree status --json | jq -r '.deployments[0].staged == true')
    fi
    [[ -z $tag ]] || echo "This PC stays on version $tag until you run: ujust tgos-updates"
    [[ -z $pin ]] || echo "This PC stays on this developer build until you run: ujust tgos-updates dev"
    if [[ $loaded == true ]]; then echo "Restart the computer now."; else echo "Nothing had to be loaded, and no restart is needed."; fi

# Download Epic's official Epic Games Launcher AppImage (Fortnite on Linux uses EAC Linux v2) into ~/Applications
[group("gaming")]
[no-exit-message]
install-epic-games-launcher:
    #!/usr/bin/bash
    set -euo pipefail
    trap 'echo "This stopped before it was done. The message above says why."' ERR
    URL="https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage"
    DEST="${HOME}/Applications/EpicGamesLauncher-x86_64.AppImage"
    echo "This downloads the Epic Games Launcher for Linux (Preview) from Epic Games:"
    echo "  ${URL}"
    echo "Epic supports the AppImage on Fedora-family systems. You get Epic's own file, unchanged."
    echo "You can skip the kernel parameters in Epic's guide for Bazzite: Protected Gaming Mode already has them."
    read -rp "Continue? [y/N] " answer || answer=""
    [[ ${answer,,} == y* ]] || exit 0
    mkdir -p "${HOME}/Applications" "${HOME}/.local/share/applications"
    tmp=$(mktemp "${DEST}.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    curl --fail --location --proto '=https' --proto-redir '=https' --tlsv1.2 --output "$tmp" "$URL" || {
        case $? in
            22) echo "Epic's server didn't hand out the file, so nothing was installed. Try again later." ;;
            23) echo "There wasn't enough room to save the file, so nothing was installed. Free some space, then run this again." ;;
            *) echo "The download didn't work, so nothing was installed. The message above says why. Most often it's the internet connection. Check it and run this again." ;;
        esac
        exit 1
    }
    # An AppImage is an ELF executable carrying the AppImage magic "AI" at offset 8.
    if [[ $(head -c 4 "$tmp" | od -An -tx1 | tr -d ' \n') != 7f454c46 || $(dd if="$tmp" bs=1 skip=8 count=2 status=none) != AI ]]; then
        echo "The download is not an AppImage; nothing was installed."
        exit 1
    fi
    chmod 0755 "$tmp"
    mv -f "$tmp" "$DEST"
    trap - EXIT
    echo "Saved ${DEST}"
    echo "SHA-256: $(sha256sum "$DEST" | cut -d' ' -f1)"
    printf '%s\n' "[Desktop Entry]" "Type=Application" "Name=Epic Games Launcher" \
        "Comment=Epic Games Launcher for Linux (Preview), downloaded from Epic Games" \
        "Exec=\"${DEST}\" %U" "Terminal=false" "Categories=Game;" \
        > "${HOME}/.local/share/applications/tgos-epic-games-launcher.desktop"
    echo "Added 'Epic Games Launcher' to the application menu."
    echo "On the first Fortnite launch, the launcher asks to install Epic's anti-cheat service (administrator password)."

# Install Epic's Easy Anti-Cheat helper service, needed only by launchers that run inside a Flatpak sandbox
[group("gaming")]
[no-exit-message]
install-eac-helper:
    #!/usr/bin/bash
    set -euo pipefail
    trap 'echo "This stopped before it was done. The message above says why."' ERR
    URL="https://modules-cdn.eac-prod.on.epicgames.com/service/linux_x64/easyanticheat_eos_setup"
    echo "Epic's player guide: launchers inside a sandbox (Flatpak) need the EAC helper service on the host."
    echo "The Epic Games Launcher AppImage does not; it installs the anti-cheat service itself."
    echo "This downloads Epic's installer from ${URL}"
    echo "and runs it as root: easyanticheat_eos_setup install standalone"
    echo "To undo later: sudo easyanticheat_eos_setup uninstall standalone"
    read -rp "Continue? [y/N] " answer || answer=""
    [[ ${answer,,} == y* ]] || exit 0
    dir=$(mktemp -d)
    trap 'rm -rf "$dir"' EXIT
    curl --fail --location --proto '=https' --proto-redir '=https' --tlsv1.2 --output "$dir/easyanticheat_eos_setup" "$URL" || {
        case $? in
            22) echo "Epic's server didn't hand out the file, so nothing was installed. Try again later." ;;
            23) echo "There wasn't enough room to save the file, so nothing was installed. Restart the PC, then run this again." ;;
            *) echo "The download didn't work, so nothing was installed. The message above says why. Most often it's the internet connection. Check it and run this again." ;;
        esac
        exit 1
    }
    chmod 0755 "$dir/easyanticheat_eos_setup"
    echo "SHA-256: $(sha256sum "$dir/easyanticheat_eos_setup" | cut -d' ' -f1)"
    cd "$dir"
    # Exactly Epic's documented command (player guide, "If using Flatpak").
    sudo ./easyanticheat_eos_setup install standalone
