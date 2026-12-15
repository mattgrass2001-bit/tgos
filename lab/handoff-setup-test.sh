#!/usr/bin/env bash
# The hand-off setup (tools/set-up-this-pc.sh) on an installed TGOS, the way the project lead runs it on the new PC (VIRTUAL lab):
# the USB stick's data partition attached as a USB stick and mounted the way the desktop mounts it, the script run as the normal
# user, then what it left (Claude Code verified against Anthropic's signature and waiting for the sign-in, a browser, the project,
# Claude's notes, the launcher and its first-start logic, gh, TGOS's own check), a second run, that the system itself and the stick
# are unchanged, and at the end the questions answered by hand with a sudo that asks for a password, as on the lead's PC.
#
#   lab/handoff-setup-test.sh DATA_DIR [VM]      DATA_DIR: a copy of the stick's TGOS-DATA partition; VM default tgos-iso
#
# The VM tgos-iso is as lab/github-nvidia-test.sh leaves it: installed from the lab's unattended 0.1.6 ISO (German, a lab user whose sudo
# needs no password), updated to 0.1.7 by its daily update, switched to the NVIDIA image and back (E-059). It is not a fresh install of
# the 0.1.7 ISO. The user's files from an earlier run of this test are removed first, so the setup meets a home folder without them
# (Firefox is downloaded again each time). Needs internet in the VM (Anthropic, GitHub, Flathub, Homebrew). The main runs use --yes:
# no questions, steps 9 and 11 left out, step 10 because the lab user's sudo needs no password. The last step answers the questions
# through a terminal (lab/pty-drive.py) with the lab's password-free sudo rule set aside and restored afterwards. Not testable here:
# the Claude and GitHub sign-ins, and windows on a real screen. Evidence: evidence/handoff/setup-test.txt, ending in RESULT: PASS or FAIL.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need qemu-system-x86_64 mkfs.vfat mcopy python3
DATA="${1:?usage: handoff-setup-test.sh DATA_DIR [VM]}"; VM="${2:-tgos-iso}"
[[ -f "$DATA/SHA256SUMS" && -f "$DATA/set-up-this-pc.sh" ]] || die "$DATA is not a copy of the stick's data partition"
EV="$REPO/evidence/handoff"; mkdir -p "$EV"
W=$(mktemp -d /var/tmp/handoff-test.XXXXXX)
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
expect() { if grep -qE -- "$2" <<<"$1"; then echo "+++ ok: $3"; else echo "+++ FAILED: $3"; fi; }
refuse() { if grep -qE -- "$2" <<<"$1"; then echo "+++ FAILED: $3"; else echo "+++ ok: $3"; fi; }
H='/(var/)?home/[^/ ]+'   # a home folder: /home/USER as the system reports it, or /var/home/USER, where /home points
system_state() {  # what must not change: the verdict, /etc (which files differ from the image, and their contents), layered packages,
                  # the booted image, the system's Flatpaks
  gssh 'set +e
    sudo tgos status >/dev/null 2>&1; echo "verdict exit: $? (3 = met on a virtual TPM)"
    echo "files in /etc that differ from the image: $(sudo ostree admin config-diff 2>/dev/null | wc -l), names hash $(sudo ostree admin config-diff 2>/dev/null | sort | sha256sum | cut -c1-16), contents hash $(sudo ostree admin config-diff 2>/dev/null | awk "{print \$2}" | sed "s#^#/etc/#" | sort | sudo xargs -r sha256sum 2>/dev/null | sha256sum | cut -c1-16)"
    echo "layered packages: $(rpm-ostree status --json | python3 -c "import json, sys; d = json.load(sys.stdin)[\"deployments\"][0]; print(d.get(\"requested-packages\", []) + d.get(\"requested-local-packages\", []))")"
    echo "booted: $(sudo bootc status --format=json | python3 -c "import json, sys; b = json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"]; print(b[\"version\"], b[\"imageDigest\"][:19])")"
    echo "system flatpaks: $(flatpak list --system --columns=application 2>/dev/null | wc -l)"' 2>&1
}
{
step "the stick's data partition as a FAT32 image labelled TGOS-DATA (copy of $DATA)"
truncate -s 512M "$W/data.img"
mkfs.vfat -F 32 -n TGOS-DATA "$W/data.img" >/dev/null
mcopy -s -i "$W/data.img" "$DATA"/* ::/
( cd "$DATA" && sha256sum set-up-this-pc.sh START-HERE.md repo/tgos.bundle && echo "$(wc -l <SHA256SUMS) files in SHA256SUMS" )

step "the installed TGOS (see the header: not a fresh 0.1.7 install), with the image attached as a removable USB stick; the user's files of earlier runs removed"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 \
  --extra "-device qemu-xhci,id=hxhci -drive if=none,id=hstick,format=raw,file=$W/data.img -device usb-storage,bus=hxhci.0,drive=hstick,removable=on" 2>&1 | tail -1
for p in $(pgrep -f "process=tgos-$VM"); do echo -900 >"/proc/$p/oom_score_adj"; done
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1 || true
gssh 'cat > /tmp/pty-screen.py' <"$REPO/lab/pty-screen.py"
gssh 'cat > /tmp/pty-drive.py' <"$REPO/lab/pty-drive.py"
gssh 'cat > /tmp/stub-claude; chmod 755 /tmp/stub-claude' <<'STUB'
#!/bin/bash
# A stand-in for claude: records its arguments; with STUB_SESSION=1 it leaves a session file as Claude Code does after the first message.
printf 'called with [%s]\n' "$*" >>/tmp/stub.log
if [ "${STUB_SESSION:-0}" = 1 ]; then k=$(pwd -P | sed 's/[^A-Za-z0-9]/-/g'); mkdir -p "$HOME/.claude/projects/$k"; : >"$HOME/.claude/projects/$k/stub.jsonl"; fi
exit "${STUB_RC:-0}"
STUB
o=$(gssh 'set +e
  rm -rf ~/.local/bin/claude ~/.local/share/claude ~/.local/state/claude ~/.cache/claude ~/.claude ~/.claude.json ~/tgos ~/tgos-handoff \
    ~/.local/bin/tgos-claude ~/.local/share/applications/tgos-claude.desktop "$(xdg-user-dir DESKTOP)/tgos-claude.desktop" ~/.config/tgos \
    ~/.local/share/flatpak ~/.var/app/org.mozilla.firefox ~/.config/mimeapps.list ~/Downloads/tgos-firefox-test.png
  git config --global --unset user.name; git config --global --unset user.email
  /home/linuxbrew/.linuxbrew/bin/brew uninstall -q gh >/dev/null 2>&1
  echo "home folder now: $(ls -A ~ | tr "\n" " ")"
  grep -E "^(PRETTY_NAME|IMAGE_VERSION|VARIANT_ID)=" /etc/os-release
  echo "user: $(id -un) (uid $(id -u)), home $HOME -> $(readlink -f "$HOME")"
  for c in konsole desktop-file-validate xdg-user-dir xdg-mime lspci git curl gpg flock flatpak efibootmgr script; do printf "%s: %s\n" "$c" "$(command -v $c || echo missing)"; done
  echo "homebrew: $(/home/linuxbrew/.linuxbrew/bin/brew --version 2>&1 | head -1)"
  echo "web browser before: [$(xdg-mime query default x-scheme-handler/https 2>/dev/null)] | flatpak apps: [$(flatpak list --app --columns=application 2>/dev/null | tr "\n" " ")]"
  echo "Homebrew packages before: $(ls /home/linuxbrew/.linuxbrew/Cellar 2>/dev/null | tr "\n" " ")"' 2>&1); echo "$o"
expect "$o" "user: [a-z_][a-z0-9_-]* \(uid 1000\)" "the test user is the PC's first normal user"
expect "$o" "web browser before: \[\] \| flatpak apps: \[\]" "the system has no web browser and no Flatpak app (TGOS's installer adds none; review RP-1)"
cellar_before=$(sed -n 's/^Homebrew packages before: //p' <<<"$o")
before=$(system_state); echo "$before"
expect "$before" "verdict exit: 3" "before: the verdict is met on a virtual TPM"

step "the stick, mounted as the desktop mounts it (udisks; over ssh polkit refuses, so sudo mount with the options udisks uses for FAT)"
o=$(gssh 'set +e; dev=/dev/disk/by-label/TGOS-DATA
  for i in $(seq 1 30); do [ -e $dev ] && break; sleep 1; done; ls -l $dev
  udisksctl mount -b $dev --no-user-interaction 2>&1 || { sudo mkdir -p /run/media/$USER/TGOS-DATA && sudo mount -o rw,nosuid,nodev,relatime,uid=$(id -u),gid=$(id -g),fmask=0022,dmask=0022,shortname=mixed,showexec,utf8,flush $dev /run/media/$USER/TGOS-DATA && echo "mounted with sudo"; }
  findmnt -no TARGET,FSTYPE,OPTIONS $dev; ls -l /run/media/$USER/TGOS-DATA' 2>&1); echo "$o"
expect "$o" "/run/media/[^ ]+/TGOS-DATA +vfat" "the stick is at /run/media/USER/TGOS-DATA, as on the desktop"
expect "$o" "^-rw-r--r--\.? .* set-up-this-pc\.sh$" "the script on the stick is not executable (FAT with showexec), so it is started with bash"

step "first run: bash set-up-this-pc.sh --yes, as the normal user, in the stick's folder"
o=$(gssh 'cd /run/media/$USER/TGOS-DATA && bash set-up-this-pc.sh --yes 2>&1; echo "setup exit: $?"' 2>&1); echo "$o"
expect "$o" "^setup exit: 0$" "the setup ends without an error"
expect "$o" "No NVIDIA card: the desktop image" "it names the right image for a PC without NVIDIA"
expect "$o" "files copied and checked" "the stick's files are checked and copied"
expect "$o" "up to date with GitHub \(main\)" "the project is brought up to date from GitHub"
expect "$o" "the list of checksums is signed by Anthropic's release key \(31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE\)" "Claude Code's release list is verified against Anthropic's pinned release key (review SEC-5; refusals: tests/test_setup_verify.py)"
expect "$o" "the program matches the signed checksum" "the downloaded program matches the signed checksum"
expect "$o" "[0-9]+\.[0-9]+\.[0-9]+ \(Claude Code\)" "Claude Code is installed and reports its version"
expect "$o" "user names of the old PC, for tools/redact.py: [1-9]" "the old PC's user names are kept for tools/redact.py (review SEC-7)"
expect "$o" "Firefox is installed; web links open in: org\.mozilla\.firefox\.desktop" "Firefox from Flathub, into the home folder, set as the default for web links (review RP-1)"
expect "$o" "installing gh with Homebrew" "gh comes from Homebrew"
expect "$o" "MET ON A VIRTUAL TPM: expected in a virtual machine" "TGOS's check runs and is read from its verdict line (review RP-3)"

step "what the setup left"
o=$(gssh 'set +e; export PATH="$HOME/.local/bin:$PATH"
  echo "claude: $(command -v claude) -> $(readlink -f "$(command -v claude)")"
  echo "claude --version: $(claude --version 2>&1 | head -1)"
  helpers=0; for p in $(pgrep -u "$(id -u)" -x "gpg-agent|keyboxd|dirmngr"); do tr "\0" " " </proc/$p/cmdline | grep -q "/tmp/tmp\." && helpers=$((helpers + 1)); done
  echo "downloads left: $(ls -A ~/.claude/downloads 2>/dev/null | wc -l) | gpg helpers left: $helpers | error report: $(ls ~/tgos-handoff/claude-install-error.txt 2>/dev/null | wc -l)"
  echo "project: $(git -C ~/tgos log --oneline -1) | branch $(git -C ~/tgos rev-parse --abbrev-ref HEAD) | origin $(git -C ~/tgos remote get-url origin)"
  echo "same as GitHub main: $([ "$(git -C ~/tgos rev-parse HEAD)" = "$(git ls-remote https://github.com/mattgrass2001-bit/tgos refs/heads/main | cut -f1)" ] && echo yes || echo no)"
  echo "tags: $(git -C ~/tgos tag | tr "\n" " ")"
  echo "work tree: $(git -C ~/tgos status --porcelain | tr "\n" " ")"
  echo "CLAUDE.md: $(head -c 80 ~/tgos/CLAUDE.md)"
  echo "git identity: $(git config --global user.name) <$(git config --global user.email)>"
  real=$(cd ~/tgos && pwd -P | sed "s/[^A-Za-z0-9]/-/g"); shown=$(cd ~/tgos && pwd -L | sed "s/[^A-Za-z0-9]/-/g")
  echo "notes folder (real path): $real/memory, $(ls ~/.claude/projects/$real/memory | wc -l) files, index: $(head -c 50 ~/.claude/projects/$real/memory/MEMORY.md)"
  echo "notes folder (path as shown): $shown -> $(readlink ~/.claude/projects/$shown), index there: $(head -c 50 ~/.claude/projects/$shown/memory/MEMORY.md)"
  echo "settings keys: $(python3 -c "import json, os; print(sorted(json.load(open(os.path.expanduser(\"~/.claude/settings.json\")))))")"
  echo "modes: ~/.claude $(stat -c %a ~/.claude), ~/tgos-handoff $(stat -c %a ~/tgos-handoff), memory file $(stat -c %a ~/tgos-handoff/claude/memory/MEMORY.md), redact-names $(stat -c %a ~/.config/tgos/redact-names), first-status $(stat -c %a ~/tgos-handoff/first-status.txt)"
  echo "first-status verdict: $(grep -o "^EAC Linux v2 platform requirements: [A-Z_]*" ~/tgos-handoff/first-status.txt)"
  echo "handoff copy: $(cd ~/tgos-handoff && sha256sum -c --quiet SHA256SUMS && echo checksums ok)"
  echo "https handler (xdg-mime): $(xdg-mime query default x-scheme-handler/https) | user flatpaks: $(flatpak list --user --app --columns=application | tr "\n" " ")"
  d=~/.local/share/applications/tgos-claude.desktop
  echo "launcher: $(desktop-file-validate $d && echo valid) | $(grep ^Exec= $d) | desktop copy: $(ls "$(xdg-user-dir DESKTOP)"/tgos-claude.desktop 2>&1)"
  echo "wrapper: $(bash -n ~/.local/bin/tgos-claude && echo syntax ok) | lines with the first prompt: $(grep -c "Read ~/tgos-handoff/START-HERE.md and continue the project." ~/.local/bin/tgos-claude)"
  echo "gh: $(/home/linuxbrew/.linuxbrew/bin/gh --version 2>&1 | head -1)"
  echo "Homebrew packages after: $(ls /home/linuxbrew/.linuxbrew/Cellar 2>/dev/null | tr "\n" " ")"' 2>&1); echo "$o"
expect "$o" "claude --version: [0-9]+\.[0-9]+\.[0-9]+" "claude runs and reports its version"
expect "$o" "claude: $H/\.local/bin/claude -> $H/\.local/share/claude/versions/[0-9.]+$" "Claude Code is the native install in the home folder"
expect "$o" "downloads left: 0 \| gpg helpers left: 0 \| error report: 0" "the download, the temporary gpg folder and its helpers are gone, and no error was reported"
expect "$o" "branch main \| origin https://github.com/mattgrass2001-bit/tgos$" "the project is on main and follows GitHub"
expect "$o" "same as GitHub main: yes" "the project is at GitHub's main"
expect "$o" "tags: .*v0\.1\.7" "the release tags are there"
expect "$o" "work tree: \?\? CLAUDE.md $" "the only file outside git is the project's CLAUDE.md"
expect "$o" "notes folder \(real path\): -var-home-[^ ]+-tgos/memory, [0-9]+ files, index: - \[" "Claude's notes are in the memory folder of the project's real path"
expect "$o" "notes folder \(path as shown\): -home-[^ ]+-tgos -> -var-home-[^ ]+-tgos, index there: - \[" "the path as the shell shows it leads to the same notes"
expect "$o" "modes: ~/.claude 700, ~/tgos-handoff 700, memory file 600, redact-names 600, first-status 600" "notes, names and the TGOS result are readable by the user only"
expect "$o" "first-status verdict: EAC Linux v2 platform requirements: MET_ON_VIRTUAL_TPM" "the saved result is TGOS's own output"
expect "$o" "handoff copy: checksums ok" "the copy in ~/tgos-handoff is complete"
expect "$o" "https handler \(xdg-mime\): org\.mozilla\.firefox\.desktop \| user flatpaks: .*org\.mozilla\.firefox" "Firefox is a Flatpak of the user and the default for https links (read with xdg-mime over ssh; no link was opened)"
expect "$o" "launcher: valid \| Exec=konsole --workdir $H/tgos -e $H/\.local/bin/tgos-claude \| desktop copy: /" "the launcher is valid, on the desktop and in the menu"
expect "$o" "wrapper: syntax ok \| lines with the first prompt: [1-9]" "the launcher's script is valid and passes the first prompt"
expect "$o" "gh: gh version" "gh is installed"
cellar_after=$(sed -n 's/^Homebrew packages after: //p' <<<"$o")
echo "Homebrew packages added in /home/linuxbrew: $(comm -13 <(tr ' ' '\n' <<<"$cellar_before" | sort) <(tr ' ' '\n' <<<"$cellar_after" | sort) | tr '\n' ' ')"

step "Firefox itself starts on this TGOS (from its Flatpak, headless: it draws a page into a picture in its own data folder)"
# Its own data folder, because the sandbox may write there whatever the desktop's folder settings are: the lab user never logged into a
# desktop, so there is no Downloads setting for the sandbox to map. Inside the Flatpak, Firefox's own sandbox cannot make user namespaces
# ("clone() failure: EPERM"); Flatpak's sandbox takes its place, as on every Flatpak system.
o=$(gssh 'set +e; [ -S /run/user/$(id -u)/bus ] && export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
  pic=$HOME/.var/app/org.mozilla.firefox/tgos-firefox-test.png; rm -f "$pic"
  echo "firefox: $(timeout 60 flatpak run --user org.mozilla.firefox --version 2>/dev/null | tail -1)"
  timeout 180 flatpak run --user org.mozilla.firefox --headless --screenshot "$pic" "data:text/html,<h1>TGOS</h1>" >/tmp/ff.out 2>&1; echo "firefox exit: $?"
  echo "picture: $(file -b "$pic" 2>&1 | cut -c1-60)"; rm -f "$pic"' 2>&1); echo "$o"
expect "$o" "picture: PNG image data" "Firefox runs and draws a page"

step "Konsole with the launcher's options (Qt's offscreen platform: there is no screen over ssh)"
o=$(gssh 'set +e; rm -f /tmp/konsole-ran.txt
  [ -S /run/user/$(id -u)/bus ] && export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
  QT_QPA_PLATFORM=offscreen timeout 40 konsole --workdir ~/tgos -e sh -c "pwd > /tmp/konsole-ran.txt" >/dev/null 2>&1
  echo "konsole ran the command in: $(cat /tmp/konsole-ran.txt 2>&1)"' 2>&1); echo "$o"
expect "$o" "konsole ran the command in: $H/tgos$" "Konsole starts the command of -e in the folder of --workdir"

step "the first start through the launcher's script: Claude Code waits for the setup and the sign-in (25 s in a 120x40 terminal)"
o=$(gssh 'cd ~/tgos && python3 /tmp/pty-screen.py 25 ~/.local/bin/tgos-claude
  key=$(pwd -P | sed "s/[^A-Za-z0-9]/-/g")
  echo "after the stop: marker $([ -e ~/.config/tgos/claude-first-start-done ] && echo present || echo absent), session files $(ls ~/.claude/projects/$key/*.jsonl 2>/dev/null | wc -l)"
  : >/tmp/stub.log; sed "s#$HOME/.local/bin/claude#/tmp/stub-claude#" ~/.local/bin/tgos-claude >/tmp/w.sh
  bash /tmp/w.sh </dev/null >/dev/null 2>&1; echo "the next start passes: $(cat /tmp/stub.log)"' 2>&1); echo "$o"
expect "$o" "Welcome to Claude Code" "Claude Code shows its welcome (the screen it leaves; the script's hint lines above it are drawn over)"
expect "$o" "Choose the text style" "and waits for the first setup question, before the sign-in"
expect "$o" "after the stop: marker absent, session files 0" "a first start that is broken off leaves neither a marker nor a session file (review CL-08)"
expect "$o" "the next start passes: called with \[Read ~/tgos-handoff/START-HERE.md and continue the project.\]" "so the next start passes the hand-off prompt again"

step "the launcher's first-start logic, with the stand-in for claude, in separate home folders (review RP-2, FX-03, FX-05)"
o=$(gssh 'set +e
  sed "s#$HOME/.local/bin/claude#/tmp/stub-claude#" ~/.local/bin/tgos-claude >/tmp/w.sh
  key=$(cd ~/tgos && pwd -P | sed "s/[^A-Za-z0-9]/-/g"); rm -rf /tmp/wh-*
  t() { echo "--- $1"; : >/tmp/stub.log; HOME=$2 STUB_RC=${3:-0} STUB_SESSION=${4:-0} bash /tmp/w.sh </dev/null >/tmp/w.out 2>&1; cat /tmp/stub.log; grep -E "already starting|not needed|has ended" /tmp/w.out; }
  mkdir -p /tmp/wh-a; t "no session yet: Claude starts and the first message makes a session" /tmp/wh-a 0 1
  echo "marker: $([ -e /tmp/wh-a/.config/tgos/claude-first-start-done ] && echo present || echo absent)"
  t "the next start" /tmp/wh-a
  rm -f /tmp/wh-a/.claude/projects/$key/*.jsonl; t "Claude tidied the session files away later (the marker stays)" /tmp/wh-a
  mkdir -p /tmp/wh-b/.claude/projects/$key; : >/tmp/wh-b/.claude/projects/$key/0001.jsonl; t "a session exists, no marker (window closed)" /tmp/wh-b
  mkdir -p /tmp/wh-c; t "a first start that ended normally without a session (sign-in given up)" /tmp/wh-c 0 0
  echo "marker: $([ -e /tmp/wh-c/.config/tgos/claude-first-start-done ] && echo present || echo absent)"
  t "the next start" /tmp/wh-c
  mkdir -p /tmp/wh-d/.config/tgos; (flock -x /tmp/wh-d/.config/tgos/claude-first-start.lock -c "sleep 6") & sleep 1; t "a second click while the first start runs" /tmp/wh-d; wait
  rm -rf /tmp/wh-* /tmp/w.sh /tmp/w.out /tmp/stub.log' 2>&1); echo "$o"
expect "$(sed -n '/--- no session yet/,/--- the next start/p' <<<"$o")" "called with \[Read ~/tgos-handoff/START-HERE.md and continue the project.\]" "the first start passes the hand-off prompt"
expect "$(sed -n '/--- no session yet/,/--- the next start/p' <<<"$o")" "marker: present" "and after a session exists, the marker is written"
expect "$(sed -n '/--- the next start/,/--- Claude tidied/p' <<<"$o")" "called with \[\]" "the next start is plain"
expect "$(sed -n '/--- Claude tidied/,/--- a session exists/p' <<<"$o")" "called with \[\]" "still plain when Claude has tidied old session files away"
expect "$(sed -n '/--- a session exists/,/--- a first start that ended/p' <<<"$o")" "called with \[\]" "a project with a session starts plainly, even without the marker"
expect "$(sed -n '/--- a first start that ended/,/^marker/p' <<<"$o")" "marker: absent" "a first start without a session writes no marker (review FX-03)"
expect "$(sed -n '/--- a first start that ended/,/--- a second click/p' <<<"$o" | sed -n '/--- the next start/,$p')" "called with \[Read ~/tgos-handoff/START-HERE.md" "so the next start passes the prompt again"
c=$(sed -n '/--- a second click/,$p' <<<"$o")
expect "$c" "already starting in another window" "a second click during the first start starts no second first session"
expect "$c" "This window is not needed" "and says that its window is not needed"
refuse "$c" "has ended|called with" "and neither starts claude nor claims that Claude has ended (review FX-05)"

step "second run (the script can be run again: it keeps what is there), then a run from ~/tgos-handoff (review RP-4)"
o=$(gssh 'cd /run/media/$USER/TGOS-DATA && bash set-up-this-pc.sh --yes 2>&1 | grep -E "left as it is|exists|up to date|Claude Code\)|notes:|files copied|installing|downloading|web links open|Saved in|first-status"; echo "setup exit: ${PIPESTATUS[0]}"
  bash ~/tgos-handoff/set-up-this-pc.sh --yes >/tmp/again.txt 2>&1; echo "run from ~/tgos-handoff: exit $? | $(grep -c "files copied and checked" /tmp/again.txt) copy line"' 2>&1); echo "$o"
expect "$o" "^setup exit: 0$" "the second run ends without an error"
expect "$o" "settings.json exists: left as it is" "it keeps the settings that are there"
expect "$o" "web links open in: org\.mozilla\.firefox\.desktop" "it finds the browser and does not install it again"
if grep -qE "installing|downloading" <<<"$o"; then echo "+++ FAILED: the second run installs again"; else echo "+++ ok: the second run installs nothing again"; fi
expect "$o" "Saved in ~/tgos-handoff/status-[0-9-]+\.txt" "a second check is saved under its own name: the first result stays (review RP-3)"
expect "$o" "run from ~/tgos-handoff: exit 0 \| 1 copy line" "the script also runs from its copy in ~/tgos-handoff"

step "the stick and the system are unchanged by the setup"
o=$(gssh 'cd /run/media/$USER/TGOS-DATA && sha256sum -c --quiet SHA256SUMS && echo "stick: checksums ok, $(find . -type f | wc -l) files"' 2>&1); echo "$o"
expect "$o" "stick: checksums ok, $(( $(wc -l <"$DATA/SHA256SUMS") + 1 )) files" "the setup wrote nothing to the stick"
after=$(system_state); echo "$after"
if [[ "$before" == "$after" ]]; then echo "+++ ok: verdict, /etc (the same files, the same contents), packages, booted image and system Flatpaks are as before the setup"; else echo "+++ FAILED: the system changed (before: $before)"; fi

step "the questions answered through a terminal, with a sudo that asks for a password (as on the lead's PC; review CL-04)"
PW="lab-$(head -c 12 /dev/urandom | base64 | tr -dc A-Za-z0-9)"
gssh 'umask 077; cat > /tmp/pw' <<<"$PW"
o=$(gssh 'set +e
  rule=$(sudo grep -rlE "^[^#]*NOPASSWD" /etc/sudoers.d/ | head -1); echo "the lab password-free rule: ${rule:-none}"
  sudo cp -a /etc/shadow /root/shadow.before; echo "$rule" | sudo tee /root/nopasswd.path >/dev/null
  echo "$(id -un):$(cat /tmp/pw)" | sudo chpasswd && sudo mv "$rule" /root/nopasswd.off && echo "password-free sudo set aside: $(sudo -n true 2>&1 | grep -c "password\|Passwort")"' 2>&1); echo "$o"
for attempt in wrong right; do
  if [[ $attempt == wrong ]]; then answer='not-the-password'; else answer='$PW'; fi
  o=$(gssh "export PW=\$(cat /tmp/pw); cd /run/media/\$USER/TGOS-DATA && python3 /tmp/pty-drive.py 240 \
    'Start\\? \\[Y/n\\]=>' 'Sign in to GitHub now\\? \\[Y/n\\]=>n' \"Run TGOS's own check of this PC now\\?[^\\n]*\\[Y/n\\]=>\" \
    '\\[sudo\\][^\\n]*:=>$answer' 'Start Claude Code now, in a new window\\? \\[Y/n\\]=>n' -- bash set-up-this-pc.sh" 2>&1)
  echo "--- answers: Enter, n (GitHub), Enter (the check), the $attempt password, n (Claude)"
  grep -E "Start\?|GitHub|Sign in|Run TGOS|\[sudo\]|accepted|nothing was checked|MET|Saved in|Start Claude|exit:" <<<"$o"
  if [[ $attempt == wrong ]]; then
    expect "$o" "No administrator password was accepted: nothing was checked" "three wrong passwords: nothing is checked and it says so (review RP-3)"
    refuse "$o" "Saved in" "and no result is saved"
  else
    expect "$o" "GitHub: signing in lets Claude publish the project.*" "the GitHub question explains what a sign-in allows (review SEC-2)"
    expect "$o" "later: gh auth login" "answering no to GitHub leaves it for later"
    expect "$o" "MET ON A VIRTUAL TPM" "with the password, TGOS's check runs (sudo -v, then sudo tgos status)"
    expect "$o" "Saved in ~/tgos-handoff/status-[0-9-]+\.txt" "and is saved next to the first result"
  fi
  expect "$o" "^exit: 0$" "the setup ends normally ($attempt password)"
  refuse "$o" "$(gssh 'cat /tmp/pw')" "the password does not appear in the output"
done
o=$(gssh 'set +e; PW=$(cat /tmp/pw)
  echo "$PW" | sudo -S -p "" mv /root/nopasswd.off "$(echo "$PW" | sudo -S -p "" cat /root/nopasswd.path)"
  sudo -n cp -a /root/shadow.before /etc/shadow && sudo -n rm -f /root/shadow.before /root/nopasswd.path; rm -f /tmp/pw
  echo "restored: password-free sudo $(sudo -n true 2>/dev/null && echo works || echo MISSING)"' 2>&1); echo "$o"
expect "$o" "restored: password-free sudo works" "the lab's sudo rule and password are restored"
after2=$(system_state); echo "$after2"
if [[ "$before" == "$after2" ]]; then echo "+++ ok: the system is as before (the lab's sudo rule and /etc/shadow restored)"; else echo "+++ FAILED: the system differs after the terminal runs"; fi
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$EV/setup-test.txt" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$EV/setup-test.txt"
rm -rf "$W"
if grep -q "^+++ FAILED" "$EV/setup-test.txt"; then echo "RESULT: FAIL" | tee -a "$EV/setup-test.txt"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$EV/setup-test.txt") checks)" | tee -a "$EV/setup-test.txt"
