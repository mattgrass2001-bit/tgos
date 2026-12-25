#!/usr/bin/env bash
# Set up a fresh TGOS installation for TGOS development with Claude Code. Run it once, after the first login, with the USB stick
# plugged in, as your normal user (NOT with sudo):
#
#   in the file manager (Dolphin): click TGOS-DATA on the left, press F4, type   bash set-up-this-pc.sh   and press Enter
#   or in a terminal (Konsole):    bash /run/media/$USER/TGOS-DATA/set-up-this-pc.sh
#
# Steps (each one only if it is not done yet, so the script can be run again, also as bash ~/tgos-handoff/set-up-this-pc.sh):
#    1. this system and its hardware (on a PC without an NVIDIA card the desktop image, the one the stick installs, is right)
#    2. the stick's files, checked against SHA256SUMS and copied to ~/tgos-handoff (readable by you only). SHA256SUMS lives on the
#       same stick, so it finds damaged files, not deliberate changes
#    3. the project: ~/tgos from the stick's git bundle, brought up to date from GitHub; the project's CLAUDE.md; git's name and
#       e-mail for commits (the GitHub no-reply address the project uses)
#    4. Claude Code: the release's list of checksums is checked against Anthropic's release signing key (fingerprint pinned below,
#       as published at code.claude.com/docs/en/setup), the program against that list, then it installs itself into ~/.local
#       (no root; it updates itself)
#    5. Claude's settings (~/.claude/settings.json) and its notes on this project (~/.claude/projects/<the project folder>/memory);
#       the old PC's user names for tools/redact.py (~/.config/tgos/redact-names)
#    6. a web browser for the sign-ins: if there is none, Firefox from Flathub, into your home folder (a fresh TGOS has none)
#    7. GitHub's command-line tool gh, with Homebrew
#    8. a launcher "TGOS development (Claude Code)" on the desktop and in the menu
#    9. if you want: the GitHub sign-in
#   10. if you want: TGOS's own check of this PC (sudo tgos status), saved in ~/tgos-handoff (the first one as first-status.txt)
#   11. if you want: Claude Code starts in a new window, and you sign in to your Claude account in the browser
# The system itself (the image, /etc, the installed packages) is not changed. Everything goes into your home folder, except gh,
# which Homebrew puts into its own folder /home/linuxbrew. Nothing signs in by itself, and step 10 only reads.
# Option --yes: no questions, for tests. Steps 9 and 11 are left out then, and step 10 runs only where sudo needs no password.
set -euo pipefail
CLAUDE_RELEASES=https://downloads.claude.ai/claude-code-releases
CLAUDE_KEY_URL=https://downloads.claude.ai/keys/claude-code.asc
CLAUDE_KEY_FPR=31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE   # Anthropic Claude Code Release Signing <security@anthropic.com>

# The release check of step 4 (tests/test_setup_verify.py calls these two with keys of its own).
# claude_manifest_signed KEYFILE MANIFEST SIGNATURE FINGERPRINT: true only if the detached signature is good and was made by the key whose
# primary fingerprint is FINGERPRINT (gpg's VALIDSIG line ends with it), and gpg reports nothing bad, expired or revoked. It prints gpg's
# status lines, for the record of a failure. The key is read into a temporary GnuPG folder, whose helpers are stopped afterwards.
claude_manifest_signed() {
  local key=$1 manifest=$2 sig=$3 fpr=$4 g status
  [[ "$fpr" =~ ^[0-9A-F]{40}$ ]] || return 1
  g=$(mktemp -d); chmod 700 "$g"
  GNUPGHOME="$g" gpg --batch --quiet --import "$key" >/dev/null 2>&1 || true
  status=$(GNUPGHOME="$g" gpg --batch --status-fd 1 --verify "$sig" "$manifest" 2>/dev/null || true)
  GNUPGHOME="$g" gpgconf --kill all >/dev/null 2>&1 || true
  rm -rf "$g"
  printf '%s\n' "$status"
  grep -qE "^\[GNUPG:\] VALIDSIG [0-9A-F]+ .* $fpr\$" <<<"$status" &&
    ! grep -qE "^\[GNUPG:\] (BADSIG|ERRSIG|EXPSIG|EXPKEYSIG|REVKEYSIG)" <<<"$status"
}
# claude_checksum MANIFEST PLATFORM: the platform's SHA-256 from the manifest (64 hex digits), or nothing.
claude_checksum() {
  python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["platforms"][sys.argv[2]]["checksum"])' "$1" "$2" 2>/dev/null |
    grep -xE '[a-f0-9]{64}' || true
}
if [[ "${TGOS_SETUP_LIB:-}" == 1 ]]; then return 0 2>/dev/null || exit 0; fi   # sourced by a test: the functions only

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YES=0
for a in "$@"; do
  case "$a" in
    --yes) YES=1 ;;
    -h|--help) sed -n '2,31p' "$0"; exit 0 ;;
    *) echo "unknown option: $a"; exit 2 ;;
  esac
done
REPO_URL=https://github.com/mattgrass2001-bit/tgos
HANDOFF="$HOME/tgos-handoff"; PROJECT="$HOME/tgos"; CLAUDE="$HOME/.local/bin/claude"
FIRST_PROMPT='Read ~/tgos-handoff/START-HERE.md and continue the project.'
bold() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
confirm() { (( YES )) && return 0; local r; read -r -p "$1 [Y/n] " r || r=n; [[ -z "$r" || "$r" =~ ^[Yy] ]]; }
offer() { (( YES )) && return 1; confirm "$1"; }

[[ $EUID -ne 0 ]] || { echo "Run this as your normal user, without sudo."; exit 1; }
[[ -f "$HERE/SHA256SUMS" && -f "$HERE/repo/tgos.bundle" ]] || { echo "Run this from the stick (TGOS-DATA): SHA256SUMS and repo/tgos.bundle must be next to it."; exit 1; }
echo "This sets up TGOS development with Claude Code for $USER: ~/tgos-handoff, ~/tgos, Claude Code, a browser, gh and a launcher."
confirm "Start?" || { echo "Nothing was changed."; exit 0; }

bold "1. this system"
# shellcheck disable=SC1091
. /etc/os-release
echo "   ${PRETTY_NAME:-?} | image ${IMAGE_VERSION:-${VERSION:-?}} | variant ${VARIANT_ID:-?}"
gpus=$(lspci -nn 2>/dev/null | grep -Ei 'vga|3d controller|display controller' || true)
sed 's/^[^ ]* [^:]*: /   graphics: /' <<<"$gpus"
if grep -qi nvidia <<<"$gpus"; then
  echo "   An NVIDIA card is present. TGOS has an image for it: 'ujust tgos-updates nvidia', then restart (guide section 6)."
else
  echo "   No NVIDIA card: the desktop image that runs now is the right one for this PC."
fi
command -v mokutil >/dev/null && echo "   Secure Boot: $(mokutil --sb-state 2>/dev/null | head -1)"
if [[ -e /dev/tpmrm0 ]]; then echo "   TPM 2.0: present"; else echo "   TPM 2.0: not found (firmware settings: Intel PTT or AMD fTPM)"; fi
if curl -fsS --max-time 15 -o /dev/null https://github.com; then
  echo "   internet: yes"
else
  echo "   No internet. Connect the network cable (or Wi-Fi: the network icon at the right end of the bar), then run this again."
  exit 1
fi

bold "2. the stick's files -> ~/tgos-handoff"
( cd "$HERE" && sha256sum -c --quiet SHA256SUMS ) || { echo "   The stick's files do not match SHA256SUMS. Stop."; exit 1; }
mkdir -p "$HANDOFF"
[[ "$HERE" -ef "$HANDOFF" ]] || cp -r "$HERE"/. "$HANDOFF"/   # run again from ~/tgos-handoff itself: nothing to copy
chmod -R u+rwX,go-rwx "$HANDOFF"
( cd "$HANDOFF" && sha256sum -c --quiet SHA256SUMS ) || { echo "   The copy in ~/tgos-handoff does not match SHA256SUMS. Stop."; exit 1; }
echo "   $(wc -l <"$HANDOFF/SHA256SUMS") files copied and checked"

bold "3. the project -> ~/tgos"
if [[ ! -d "$PROJECT/.git" ]]; then
  git clone -q "$HANDOFF/repo/tgos.bundle" "$PROJECT"
  git -C "$PROJECT" checkout -q main
  git -C "$PROJECT" remote set-url origin "$REPO_URL"
fi
if git -C "$PROJECT" fetch -q origin; then
  branch=$(git -C "$PROJECT" rev-parse --abbrev-ref HEAD)
  if git -C "$PROJECT" merge -q --ff-only "origin/$branch" 2>/dev/null; then
    echo "   up to date with GitHub ($branch)"
  else
    echo "   $branch has changes of its own: left as it is"
  fi
else
  echo "   GitHub cannot be reached now: the copy from the stick is used (later: git -C ~/tgos pull)"
fi
echo "   $(git -C "$PROJECT" log --oneline -1)"
[[ -f "$PROJECT/CLAUDE.md" ]] || cp "$HANDOFF/repo/CLAUDE.md" "$PROJECT/CLAUDE.md"
git config --global user.name >/dev/null || git config --global user.name mattgrass2001-bit
git config --global user.email >/dev/null || git config --global user.email 366790058+mattgrass2001-bit@users.noreply.github.com
echo "   commits as: $(git config --global user.name) <$(git config --global user.email)>"

bold "4. Claude Code"
# What Anthropic's installer (claude.ai/install.sh) does, plus the signature check that its documentation describes and the installer
# leaves out: Linux binaries carry no signature of their own; the release's manifest.json, which lists their checksums, is signed.
# Returns 2 for a download problem (try again later) and 3 for a failed check (a sign of a changed download: do not install another way).
install_claude() {
  local platform version t sum bin dl="$HOME/.claude/downloads" rc=0 report="$HANDOFF/claude-install-error.txt"
  case "$(uname -m)" in x86_64|amd64) platform=linux-x64 ;; aarch64|arm64) platform=linux-arm64 ;; *) echo "   unsupported CPU: $(uname -m)"; return 1 ;; esac
  version=$(curl -fsSL "$CLAUDE_RELEASES/latest") || { echo "   downloads.claude.ai cannot be reached"; return 2; }
  [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "   no valid version number from downloads.claude.ai"; return 2; }
  t=$(mktemp -d)
  if ! { curl -fsSL -o "$t/key.asc" "$CLAUDE_KEY_URL" && curl -fsSL -o "$t/manifest.json" "$CLAUDE_RELEASES/$version/manifest.json" &&
         curl -fsSL -o "$t/manifest.json.sig" "$CLAUDE_RELEASES/$version/manifest.json.sig"; }; then
    echo "   the release's files cannot be downloaded"; rm -rf "$t"; return 2
  fi
  if ! claude_manifest_signed "$t/key.asc" "$t/manifest.json" "$t/manifest.json.sig" "$CLAUDE_KEY_FPR" >"$t/gpg-status.txt"; then
    { echo "Claude Code $version: manifest.json is not signed by $CLAUDE_KEY_FPR ($(date -u +%FT%TZ)). gpg's status lines:"; cat "$t/gpg-status.txt"; } >"$report"
    chmod 600 "$report"; rm -rf "$t"
    echo "   The list of Claude Code $version is NOT signed by Anthropic's release key."; return 3
  fi
  echo "   Claude Code $version: the list of checksums is signed by Anthropic's release key ($CLAUDE_KEY_FPR)"
  sum=$(claude_checksum "$t/manifest.json" "$platform")
  [[ -n "$sum" ]] || { echo "   the signed list has no checksum for $platform"; rm -rf "$t"; return 3; }
  mkdir -p "$dl"; bin="$dl/claude-$version-$platform"
  echo "   downloading Claude Code $version ($platform) ..."
  if ! curl -fsSL -o "$bin" "$CLAUDE_RELEASES/$version/$platform/claude"; then
    echo "   the download failed"; rm -f "$bin"; rm -rf "$t"; return 2
  fi
  if [[ "$(sha256sum "$bin" | cut -d' ' -f1)" != "$sum" ]]; then
    echo "Claude Code $version ($platform): the download's SHA-256 is not the signed $sum ($(date -u +%FT%TZ))" >"$report"; chmod 600 "$report"
    echo "   The download does not match the signed checksum."; rm -f "$bin"; rm -rf "$t"; return 3
  fi
  echo "   the program matches the signed checksum"
  chmod +x "$bin"
  (cd "$dl" && exec "$bin" install) || rc=$?
  rm -f "$bin"; rm -rf "$t"
  return "$rc"
}
if [[ ! -x "$CLAUDE" ]]; then
  rc=0; install_claude || rc=$?
  case "$rc" in
    0) ;;
    2) echo "   Claude Code was not installed: a download failed. Run this script again later."; exit 1 ;;
    3) echo "   Claude Code was NOT installed: its download could not be verified against Anthropic's signature. Do not install"
       echo "   Claude Code another way now. Start Windows (F12) or use Claude on your phone, and show Claude this message"
       echo "   (the details are in ~/tgos-handoff/claude-install-error.txt)."; exit 1 ;;
    *) echo "   Claude Code's own installation step failed (exit code $rc). Run this script again later."; exit 1 ;;
  esac
fi
[[ -x "$CLAUDE" ]] || { echo "   Claude Code is not in ~/.local/bin after the installation: stop."; exit 1; }
echo "   $("$CLAUDE" --version 2>&1 | head -1) ($CLAUDE)"
# Fedora's ~/.bashrc puts ~/.local/bin on PATH already; add it only if this one does not.
grep -qs '\.local/bin' "$HOME/.bashrc" || echo 'export PATH="$HOME/.local/bin:$PATH"' >>"$HOME/.bashrc"

bold "5. Claude's settings and its notes on this project"
mkdir -p "$HOME/.claude"; chmod 700 "$HOME/.claude"
if [[ -f "$HOME/.claude/settings.json" ]]; then
  echo "   ~/.claude/settings.json exists: left as it is"
else
  cp "$HANDOFF/claude/settings.json" "$HOME/.claude/settings.json"; echo "   ~/.claude/settings.json: the settings of the old PC"
fi
# Claude Code keeps a project's notes in ~/.claude/projects/<the project's path, every character but letters and digits as '-'>.
# On TGOS /home is a link to /var/home, so the path has two spellings: the real one (/var/home/USER/tgos, what getcwd and git report)
# and the one the shell shows (/home/USER/tgos). The notes go into the folder of the real one, and the other name links to it.
key="$(cd "$PROJECT" && pwd -P | sed 's/[^A-Za-z0-9]/-/g')"
alt="$(cd "$PROJECT" && pwd -L | sed 's/[^A-Za-z0-9]/-/g')"
mem="$HOME/.claude/projects/$key/memory"
mkdir -p "$mem"
for f in "$HANDOFF"/claude/memory/*.md; do [[ -e "$mem/${f##*/}" ]] || cp "$f" "$mem/"; done
if [[ "$alt" != "$key" && ! -e "$HOME/.claude/projects/$alt" ]]; then ln -s -- "$key" "$HOME/.claude/projects/$alt"; fi  # names begin with '-'
echo "   notes: ~/.claude/projects/$key/memory ($(find "$mem" -name '*.md' | wc -l) files)$([[ "$alt" != "$key" ]] && echo "; also reached as $alt")"
# The old PC's user names appear in the notes and plans. tools/redact.py reads this file, so they do not reach a published file.
names_file="$HOME/.config/tgos/redact-names"
mkdir -p "$HOME/.config/tgos"
old_names=$( { grep -rhoE '([A-Za-z]:\\+Users\\+|/[a-z]/Users/|/mnt/[a-z]/Users/)[A-Za-z0-9._-]{3,}' "$HANDOFF/claude" "$HANDOFF/plans" "$HANDOFF/lab" 2>/dev/null || true; } |
  sed -E 's#.*[/\\]##' | { grep -viE '^(public|default|all users|administrator)$' || true; } )
have=$( { [[ -f "$names_file" ]] && grep -v '^#' "$names_file"; } || true )
{ echo "# user names of the PCs this project lived on (set-up-this-pc.sh): tools/redact.py replaces them before a commit"
  printf '%s\n%s\n' "$old_names" "$have" | { grep -v '^$' || true; } | sort -u; } >"$names_file.new"
mv "$names_file.new" "$names_file"; chmod 600 "$names_file"
echo "   user names of the old PC, for tools/redact.py: $(grep -vc '^#' "$names_file" || true) (in ~/.config/tgos/redact-names)"

bold "6. a web browser (both sign-ins open one)"
browser=$(xdg-mime query default x-scheme-handler/https 2>/dev/null || true)
if [[ -n "$browser" ]]; then
  echo "   web links open in: $browser"
elif confirm "   There is no web browser yet. Install Firefox now (from Flathub, into your home folder; a download of several hundred MB)?"; then
  if flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo &&
     flatpak install --user -y --noninteractive flathub org.mozilla.firefox; then
    xdg-mime default org.mozilla.firefox.desktop x-scheme-handler/http x-scheme-handler/https text/html || true
    xdg-settings set default-web-browser org.mozilla.firefox.desktop >/dev/null 2>&1 || true
    browser=$(xdg-mime query default x-scheme-handler/https 2>/dev/null || true)
    echo "   Firefox is installed; web links open in: ${browser:-?}"
  else
    echo "   Firefox could not be installed now."
  fi
fi
BAZAAR="Open the Store (Bazaar, the icon with a bag in the bar at the bottom), search for Firefox and install it"
[[ -n "$browser" ]] || echo "   No web browser, so the sign-ins cannot open: $BAZAAR, then run this script again."

bold "7. GitHub's command-line tool (gh)"
BREW=$(command -v brew || true)
[[ -n "$BREW" || ! -x /home/linuxbrew/.linuxbrew/bin/brew ]] || BREW=/home/linuxbrew/.linuxbrew/bin/brew
GH=$(command -v gh || true)
[[ -n "$GH" || -z "$BREW" ]] || GH="$(dirname "$BREW")/gh"
if [[ -n "$GH" && ! -x "$GH" && -n "$BREW" ]]; then
  echo "   installing gh with Homebrew (into /home/linuxbrew) ..."
  "$BREW" install -q gh >/dev/null 2>&1 || echo "   brew install gh failed: try it again later"
fi
if [[ -n "$GH" && -x "$GH" ]]; then
  echo "   $("$GH" --version | head -1)"
elif [[ -z "$BREW" ]]; then
  GH=""; echo "   Homebrew is not ready yet (it is set up at the first start): run this script again in a few minutes"
else
  GH=""; echo "   gh could not be installed now: run this script again later"
fi

bold "8. the launcher"
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
W="$HOME/.local/bin/tgos-claude"
cat >"$W" <<EOF
#!/usr/bin/env bash
# Claude Code in the TGOS project (made by set-up-this-pc.sh). While the project has no Claude session file (*.jsonl in Claude's folder
# for it) and no marker that a first start produced one, it starts Claude with the hand-off prompt, in one window at a time (a lock).
# Otherwise it starts Claude plainly (in Claude, /resume lists earlier sessions). The marker stays when Claude later tidies old sessions.
cd "$PROJECT" || exit 1
key=\$(pwd -P | sed 's/[^A-Za-z0-9]/-/g')
done_marker="\$HOME/.config/tgos/claude-first-start-done"
sessions() { compgen -G "\$HOME/.claude/projects/\$key/*.jsonl" >/dev/null; }
ended() { echo; echo "Claude Code has ended. This window stays open; type exit to close it."; exec bash -l; }
if [[ -e "\$done_marker" ]] || sessions; then
  "$CLAUDE" "\$@"
  ended
fi
mkdir -p "\$HOME/.config/tgos"
exec 9>"\$HOME/.config/tgos/claude-first-start.lock"
if ! flock -n 9; then
  echo "Claude Code is already starting in another window: use that one (look in the bar at the bottom)."
  echo "This window is not needed; type exit to close it."
  exec 9>&-
  exec bash -l
fi
echo "First start of Claude Code in the TGOS project: choose a look, then sign in to your Claude account in the browser."
echo "Then confirm that you trust the folder ~/tgos. Claude should begin with: $FIRST_PROMPT"
echo "(If it waits with an empty prompt instead, type that sentence.)"
"$CLAUDE" "$FIRST_PROMPT"
if sessions; then touch "\$done_marker"; fi
exec 9>&-
ended
EOF
chmod 755 "$W"
if command -v konsole >/dev/null; then TERM_CMD=(konsole --workdir "$PROJECT" -e "$W"); else TERM_CMD=(); fi
D="$HOME/.local/share/applications/tgos-claude.desktop"
{
  echo "[Desktop Entry]"
  echo "Type=Application"
  echo "Name=TGOS development (Claude Code)"
  echo "Comment=Claude Code in the TGOS project (~/tgos)"
  if (( ${#TERM_CMD[@]} )); then echo "Exec=${TERM_CMD[*]}"; echo "Terminal=false"; else echo "Exec=$W"; echo "Terminal=true"; fi
  echo "Icon=utilities-terminal"
  echo "Categories=Development;"
} >"$D"
chmod 755 "$D"
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$D"; fi
DESK=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop"); mkdir -p "$DESK"
install -m 755 "$D" "$DESK/tgos-claude.desktop"
command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
echo "   on the desktop and in the menu (Development): TGOS development (Claude Code)"

if [[ -n "$GH" ]] && ! (( YES )); then
  if "$GH" auth status >/dev/null 2>&1; then
    echo; echo "   GitHub: signed in already"
  else
    echo
    echo "   GitHub: signing in lets Claude publish the project. It also lets any program in this Linux account publish to it, and"
    echo "   whoever can publish can sign TGOS updates (DEVELOPMENT.md section 6). When gh asks whether to authenticate Git, answer Yes."
    echo "   If no browser opens: on your phone, open github.com/login/device and type the code that gh shows."
    if offer "9. Sign in to GitHub now?"; then
      "$GH" auth login --hostname github.com --git-protocol https --web || echo "   not signed in: later, gh auth login"
      if "$GH" auth status >/dev/null 2>&1 && ! git config --global --get-all credential.https://github.com.helper 2>/dev/null | grep -q gh; then
        echo "   Git was not given the GitHub sign-in. Claude will ask about it later (gh auth setup-git, gh auth refresh -s workflow)."
      fi
    else
      echo "   later: gh auth login"
    fi
  fi
fi

status_wanted=0
if (( YES )); then
  sudo -n true 2>/dev/null && status_wanted=1   # tests only: where sudo needs no password
elif offer "10. Run TGOS's own check of this PC now? It asks for your password; nothing is shown while you type it."; then
  status_wanted=1
fi
if (( status_wanted )); then
  bold "10. TGOS's check of this PC (sudo tgos status)"
  cur=$(efibootmgr 2>/dev/null | sed -n 's/^BootCurrent: //p' || true); first=$(efibootmgr 2>/dev/null | sed -n 's/^BootOrder: //p' | cut -d, -f1 || true)
  if [[ -n "$cur" && -n "$first" && "$cur" != "$first" ]]; then
    echo "   TGOS was not started by the first entry of the firmware's boot order (picked with F12?). That can fail the check MB-2."
    echo "   Make 'Bazzite' the first entry (Del at the GIGABYTE logo, then Boot), restart, let TGOS start by itself, run this again."
  elif ! { (( YES )) || sudo -v; }; then   # --yes got here only because sudo needs no password; sudo -v may still ask for one
    echo "   No administrator password was accepted: nothing was checked."
  else
    out="$HANDOFF/first-status.txt"; [[ -e "$out" ]] && out="$HANDOFF/status-$(date +%Y%m%d-%H%M%S).txt"
    set +e; sudo tgos status 2>&1 | tee "$out"; rc=${PIPESTATUS[0]}; set -e
    chmod 600 "$out"
    verdict=$(sed -n 's/^EAC Linux v2 platform requirements: \([A-Z_]*\).*/\1/p' "$out" | tail -1)
    case "$rc:$verdict" in
      0:MET) echo "   MET: this PC meets the requirements in Protected Gaming Mode." ;;
      1:NOT_MET) echo "   NOT MET: the failed checks and what to do are listed above (the arrows)." ;;
      3:MET_ON_VIRTUAL_TPM) echo "   MET ON A VIRTUAL TPM: expected in a virtual machine, not on a real PC; tell Claude." ;;
      *) echo "   tgos status ended with exit code $rc and verdict '${verdict:-none}': tell Claude." ;;
    esac
    echo "   Saved in ${out/#$HOME/\~} (readable by you only): TGOS's checks and its verdict. Claude reads it, and checks it for"
    echo "   anything that identifies this PC before any of it goes into the public repository."
  fi
fi

started=0
if [[ -n "$browser" ]] && offer "11. Start Claude Code now, in a new window?"; then
  if (( ${#TERM_CMD[@]} )); then setsid -f "${TERM_CMD[@]}" >/dev/null 2>&1 </dev/null; started=1; else "$W"; fi
fi

bold "done"
if [[ -z "$browser" ]]; then
  echo "There is no web browser yet, and the Claude sign-in needs one. $BAZAAR."
  echo "Then start Claude Code with the desktop icon 'TGOS development (Claude Code)'."
elif (( started )); then
  echo "Claude Code is opening in a new window (if you do not see it, look in the bar at the bottom). Sign in there."
  echo "Later, start it with the desktop icon 'TGOS development (Claude Code)'."
else
  echo "Start Claude Code with the desktop icon 'TGOS development (Claude Code)' (or in a terminal: tgos-claude)."
  echo "The first start asks you to sign in to your Claude account in the browser, then Claude should begin with:"
  echo "   $FIRST_PROMPT"
fi
