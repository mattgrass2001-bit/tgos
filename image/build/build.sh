#!/usr/bin/bash
# TGOS image build steps, executed by image/Containerfile inside the pinned Bazzite base.
# /ctx is a read-only bind mount of the build context (repo subset: image/, src/tgos, data/, packaging/).
# Every step fails the build on error. Nothing here touches the kernel, modules, shim or GRUB: the Universal Blue-signed
# kernel/akmods and Fedora-signed shim/GRUB stay byte-for-byte as in the base (D-002). The initramfs is TGOS's own since
# D-115 (section 7c): the base's dracut procedure plus the dracut module tgos-pin. bootupd's two records of which shim and GRUB
# the base carries are written again where the base has them wrong (section 0, D-230).
set -xeuo pipefail

CTX=${CTX:-/ctx}
TGOS_VERSION=${TGOS_VERSION:?}
TGOS_IMAGE_VERSION=${TGOS_IMAGE_VERSION:?}
TGOS_BUILD_ID=${TGOS_BUILD_ID:-dev}
BASE_IMAGE=${BASE_IMAGE:?}
TGOS_VARIANT=${TGOS_VARIANT:?}
REPORT_DIR=/usr/share/tgos/build
install -d -m 0755 "$REPORT_DIR"

# --- 0. bootupd's record of the boot loader (KI-275, D-230) ------------------------------------------------------------
# Fingerprint of the protected boot path BEFORE our changes (compared again at the end): every file, folder and link with its mode, owner and
# content. TGOS builds its own initramfs (D-115, section 7c), so the fingerprint leaves out initramfs.img; the kernel, modules, shim and GRUB
# must stay the base's. bootupd's two records are left out too: the program below may write them, and they are compared by themselves.
boot_path_digest() {
  local root=${1:-/} tops=(usr/lib/modules usr/lib/efi usr/lib/bootupd usr/lib/ostree-boot boot)
  local but=(! -name initramfs.img ! -path usr/lib/bootupd/updates/EFI.json ! -path usr/lib/bootupd/updates/BIOS.json)
  (cd "$root" && { find "${tops[@]}" -xdev "${but[@]}" -printf '%y %m %U:%G %p %l\n' &&
                   find "${tops[@]}" -xdev -type f "${but[@]}" -print0 | xargs -0r sha256sum; } | LC_ALL=C sort | sha256sum | cut -d' ' -f1)
}
records_digest() { (cd "${1:-/}" && stat -c '%F %a %u:%g %n' usr/lib/bootupd/updates/{EFI,BIOS}.json && sha256sum usr/lib/bootupd/updates/{EFI,BIOS}.json) | sha256sum | cut -d' ' -f1; }
BOOT_BEFORE=$(boot_path_digest)
# bootupd compares its record, and never the files, with what is on the PC: with a record older than the files, a new GRUB reaches no PC.
python3 "$CTX/image/build/bootupd-record.py"
RECORDS_BEFORE=$(records_digest)

# --- 1. runtime dependencies (present in the base today; installed only if missing) ----
# e2fsprogs (D-115): the initramfs's tgos-pin reads fs-verity with `lsattr` (its V flag) before it requires fs-verity for the
# deployment's files. The base has no `fsverity` program (E-231, VIRTUAL), and the build has no network (lab/image-build.sh).
NEED=(python3 python3-cryptography python3-pyyaml tpm2-tools mokutil grub2-tools grub2-tools-minimal util-linux systemd e2fsprogs)
MISSING=()
for p in "${NEED[@]}"; do rpm -q "$p" >/dev/null 2>&1 || MISSING+=("$p"); done
if ((${#MISSING[@]})); then dnf -y install "${MISSING[@]}"; dnf clean all; fi
{ echo "# runtime dependencies (missing from the base and installed by this build: ${MISSING[*]:-none})"
  rpm -q "${NEED[@]}"; } >"$REPORT_DIR/runtime-deps.txt"

# --- 2. the tgos package (Python, no third-party code beyond Fedora RPMs) ------------------------------------
install -d -m 0755 /usr/lib/tgos/src /usr/lib/tgos/data
(cd "$CTX/src" && find tgos -type d -name __pycache__ -prune -o -type d -print) | while read -r d; do
  install -d -m 0755 "/usr/lib/tgos/src/$d"; done
(cd "$CTX/src" && find tgos -type d -name __pycache__ -prune -o -type f ! -name '*.pyc' -print) | while read -r f; do
  install -m 0644 "$CTX/src/$f" "/usr/lib/tgos/src/$f"; done
(cd "$CTX/data" && find . -type d) | while read -r d; do install -d -m 0755 "/usr/lib/tgos/data/$d"; done
(cd "$CTX/data" && find . -type f) | while read -r f; do install -m 0644 "$CTX/data/$f" "/usr/lib/tgos/data/$f"; done
# Deterministic bytecode (no source mtimes embedded): /usr is read-only at runtime, so precompile now.
python3 -m compileall -q -j0 --invalidation-mode checked-hash /usr/lib/tgos/src

# --- 3. system files (units, helpers, polkit action) -------------------------------------------------------
# (Python bytecode caches that a test run may leave next to the helpers are never installed.)
# A folder that the base has keeps its owner and mode; only a missing one is made. (polkit's rules.d, for one, may be polkitd's with mode 0700.)
(cd "$CTX/image/files" && find . -type d -name __pycache__ -prune -o -type d -print) | while read -r d; do
  [[ -d "/$d" ]] || install -d -m 0755 "/$d"; done
(cd "$CTX/image/files" && find . -type d -name __pycache__ -prune -o -type f ! -name '*.pyc' -print) | while read -r f; do
  # A stand-in must never replace the real program: if a later base ships its own gamemoderun (GameMode back in Bazzite) or game-performance, ours is left out. An older one of
  # TGOS's own is replaced: the lab builds on a finished TGOS image, and tested the old one there (E-965).
  if [[ ( $f == ./usr/bin/gamemoderun || $f == ./usr/bin/game-performance ) && -e "/${f#./}" ]] && ! grep -q '^# TGOS: ' "/${f#./}"; then
    echo "NOTE: the base ships /${f#./}; TGOS's stand-in is not installed"; continue
  fi
  # greenboot (0.16.4 to 0.16.7) runs a green.d entry only if it is executable or ends in .sh: without 0755 the hook never ran
  # (final review B-1). tests/test_failed_updates.py checks that every file kept executable in git is installed executable.
  case "$f" in
    ./usr/bin/*|./usr/libexec/*) mode=0755 ;;
    ./usr/lib/greenboot/green.d/*) mode=0755 ;;
    ./usr/lib/NetworkManager/dispatcher.d/*) mode=0755 ;;       # NetworkManager passes over a script that is not executable
    ./usr/lib/systemd/system-sleep/*) mode=0755 ;;              # systemd-sleep starts them as programs
    ./usr/lib/tuned/profiles/*/script.sh) mode=0755 ;;          # TuneD starts it as a program
    ./usr/lib/systemd/user-environment-generators/*) mode=0755 ;; # systemd starts them as programs at a sign-in
    *) mode=0644 ;;
  esac
  install -m "$mode" "$CTX/image/files/$f" "/${f#./}"
done
install -D -m 0644 "$CTX/image/README.md" /usr/share/doc/tgos/image-README.md

# A boot menu made by grub2-mkconfig can have lines for other systems, Windows for example. GRUB takes one off greenboot's count of starts each time its menu comes up,
# whatever is picked there, so four Windows starts in a row made the PC leave a good version of TGOS. The script that writes those lines gets a step that puts the one
# back (KI-492, D-431). The build stops when the script no longer has the places for it, or when Fedora's part of greenboot counts in another way.
op=/etc/grub.d/30_os-prober
[[ "$(grep -cx '\. "$pkgdatadir/grub-mkconfig_lib"' "$op")" == 1 && "$(grep -cE "menuentry ['\"]" "$op")" == "$(grep -c '^[[:space:]]*save_default_entry | ' "$op")" ]] \
  || { echo "$op writes its lines in another way: read it for os-prober-count.sh (KI-492)" >&2; exit 1; }
grep -qxF '    decrement boot_counter' /etc/grub.d/08_fallback_counting || { echo "08_fallback_counting counts in another way: read it for os-prober-count.sh (KI-492)" >&2; exit 1; }
grep -q '^  increment boot_counter$' "$op" || sed -i "/^\. \"\$pkgdatadir\/grub-mkconfig_lib\"$/r $CTX/image/build/os-prober-count.sh" "$op"
sh -n "$op"
[[ "$(grep -c '^  increment boot_counter$' "$op")" == 1 ]] || { echo "$op did not get TGOS's step (KI-492)" >&2; exit 1; }
# --- 4. Protected Gaming Mode kernel parameters (bootc kargs.d), from the kernel actually in this image -------
python3 "$CTX/image/build/gen-kargs.py" --conf /usr/lib/tgos/data/protected-kargs.conf --modules /usr/lib/modules \
  --out /usr/lib/bootc/kargs.d/10-tgos-protected.toml --report "$REPORT_DIR/kargs-report.json"

# --- 5. activate units: static units (no [Install] section) linked into *.target.wants under /usr/lib ---------
# The links are part of the immutable /usr of every deployment: they cannot drift with /etc, and `systemctl
# disable` cannot switch the protected-mode hardening off (only an explicit mask can). `systemctl is-enabled`
# reports these units as "static".
install -d -m 0755 /usr/lib/systemd/system/multi-user.target.wants /usr/lib/systemd/system/sysinit.target.wants
for u in tgos-bootentries.service tgos-bootentries-finalize.service tgos-count-next-starts.service tgos-keep-version.service tgos-kernel-guards.service tgos-mainboard-bus.service tgos-mok-check.service tgos-ostree-setting.service tgos-update-rule.service; do
  ln -sfn "../$u" "/usr/lib/systemd/system/multi-user.target.wants/$u"; done
# It runs again before each program that can load an update, for a start that could not write the setting: on a full disk (D-320).
for u in uupd uupd-manual rpm-ostreed bootc-fetch-apply-updates; do
  install -d -m 0755 "/usr/lib/systemd/system/$u.service.wants"
  ln -sfn ../tgos-ostree-setting.service "/usr/lib/systemd/system/$u.service.wants/tgos-ostree-setting.service"; done
# The fs-verity migration starts two minutes into the start, after greenboot's check (E-263), by its timer, and again when an
# update is loaded, by its path unit, so that the update's first start is pinned already (D-214).
install -d -m 0755 /usr/lib/systemd/system/timers.target.wants /usr/lib/systemd/system/paths.target.wants
ln -sfn ../tgos-verity-migrate.timer /usr/lib/systemd/system/timers.target.wants/tgos-verity-migrate.timer
ln -sfn ../tgos-verity-migrate.path /usr/lib/systemd/system/paths.target.wants/tgos-verity-migrate.path
# A quarter of an hour into each start: whether the version that starts by itself is in use again, where updates have waited for it (D-430).
ln -sfn ../tgos-in-use.timer /usr/lib/systemd/system/timers.target.wants/tgos-in-use.timer
# An hour into each start: whether uupd had put the last update off, in the start before (KI-495).
ln -sfn ../tgos-update-retry.timer /usr/lib/systemd/system/timers.target.wants/tgos-update-retry.timer
# Once greenboot's check has passed, a kernel panic restarts the PC only if a report of it is kept, else it stops the PC (D-130, D-250). The report is
# made at the next start, and that start also counts the ends without a shutdown; a unit of its own notes that a shutdown began.
ln -sfn ../tgos-crash-report.service /usr/lib/systemd/system/sysinit.target.wants/tgos-crash-report.service
ln -sfn ../tgos-crash-shutdown.service /usr/lib/systemd/system/sysinit.target.wants/tgos-crash-shutdown.service
# That the disk stopped saving files can't be noted on that disk: this looks every few minutes and notes it on /boot, for a PC that is switched off with its button.
ln -sfn ../tgos-disk-watch.timer /usr/lib/systemd/system/timers.target.wants/tgos-disk-watch.timer
install -d -m 0755 /usr/lib/systemd/system/greenboot-success.target.wants
ln -sfn ../tgos-panic-restart-end.service /usr/lib/systemd/system/greenboot-success.target.wants/tgos-panic-restart-end.service
# ... and the next starts are counted from then on, so that a power loss leaves none uncounted (D-176).
ln -sfn ../tgos-count-after-check.service /usr/lib/systemd/system/greenboot-success.target.wants/tgos-count-after-check.service
for t in hibernate hybrid-sleep suspend-then-hibernate; do   # each wake-up from a hibernation passes GRUB and takes one off the count
  install -d "/usr/lib/systemd/system/$t.target.wants"
  ln -sfn ../tgos-count-after-check.service "/usr/lib/systemd/system/$t.target.wants/tgos-count-after-check.service"
done
ln -sfn ../tgos-protected-hardening.service /usr/lib/systemd/system/sysinit.target.wants/tgos-protected-hardening.service
ln -sfn ../tgos-protected-sysctl.service /usr/lib/systemd/system/sysinit.target.wants/tgos-protected-sysctl.service
ln -sfn ../tgos-disk-health.service /usr/lib/systemd/system/sysinit.target.wants/tgos-disk-health.service
# The keys that restart a PC with a dead screen (D-290). The kernel of the base has them built in; without them the unit would do nothing, in silence.
grep -qxF CONFIG_MAGIC_SYSRQ=y /usr/lib/modules/*/config || { echo "the base's kernel has no SysRq keys: tgos-restart-keys.service cannot work (D-290)" >&2; exit 1; }
ln -sfn ../tgos-restart-keys.service /usr/lib/systemd/system/sysinit.target.wants/tgos-restart-keys.service
# New devices wait while the PC is locked (D-273 to D-275). It belongs to a PC with a screen.
install -d -m 0755 /usr/lib/systemd/system/graphical.target.wants
ln -sfn ../tgos-devices-while-locked.service /usr/lib/systemd/system/graphical.target.wants/tgos-devices-while-locked.service
install -d -m 0755 /usr/lib/systemd/user/graphical-session.target.wants
ln -sfn ../tgos-disk-health-notify.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-disk-health-notify.service
ln -sfn ../tgos-disk-errors.timer /usr/lib/systemd/user/graphical-session.target.wants/tgos-disk-errors.timer
ln -sfn ../tgos-twin-disk.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-twin-disk.service
ln -sfn ../tgos-controller-activity.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-controller-activity.service
ln -sfn ../tgos-stay-awake.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-stay-awake.service
ln -sfn ../tgos-desktop-vram.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-desktop-vram.service
ln -sfn ../tgos-game-watch.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-game-watch.service
ln -sfn ../tgos-crash-notice.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-crash-notice.service
ln -sfn ../tgos-keyboard-notice.path /usr/lib/systemd/user/graphical-session.target.wants/tgos-keyboard-notice.path
ln -sfn ../tgos-keyboard-notice.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-keyboard-notice.service
# Steam also starts from Bazzite's entry "Steam Big Picture Mode", and KDE names an app's unit after its desktop file. The file name has a backslash, which a checkout on Windows cannot hold.
install -D -m 0644 /usr/lib/systemd/user/app-steam@.service.d/50-tgos-memory.conf '/usr/lib/systemd/user/app-bazzite\x2dsteam\x2dbpm@.service.d/50-tgos-memory.conf'
# Unit syntax check: fail only on diagnostics about our own unit files. (/run is a tmpfs during this RUN step, so
# the state systemd-analyze leaves in /run never reaches the image; bootc lint: nonempty-run-tmp.)
systemd-analyze verify --man=no /usr/lib/systemd/system/tgos-*.service /usr/lib/systemd/system/tgos-*.{timer,path} >"$REPORT_DIR/systemd-analyze-verify.txt" 2>&1 \
  || echo "systemd-analyze verify exit $? (see report)" >>"$REPORT_DIR/systemd-analyze-verify.txt"
cat "$REPORT_DIR/systemd-analyze-verify.txt"
# --user needs a runtime directory, which a build step does not have; without one it checks nothing ("Failed to initialize manager").
XDG_RUNTIME_DIR=$(mktemp -d) systemd-analyze verify --user --man=no /usr/lib/systemd/user/tgos-*.service /usr/lib/systemd/user/tgos-*.timer /usr/lib/systemd/user/tgos-*.path >>"$REPORT_DIR/systemd-analyze-verify.txt" 2>&1 \
  || echo "systemd-analyze verify --user exit $? (see report)" >>"$REPORT_DIR/systemd-analyze-verify.txt"
if grep -E 'Failed to initialize manager' "$REPORT_DIR/systemd-analyze-verify.txt"; then
  echo "systemd-analyze could not check the TGOS units" >&2; exit 1
fi
if grep -E '^/usr/lib/systemd/(system|user)/tgos-[^:]+:[0-9]+:' "$REPORT_DIR/systemd-analyze-verify.txt"; then
  echo "systemd-analyze reported problems in TGOS units" >&2; exit 1
fi
for u in /usr/lib/systemd/system/tgos-*.service; do
  [[ "$(systemctl is-enabled "${u##*/}" 2>&1)" =~ ^(static|enabled)$ ]] || { echo "unexpected unit state for $u" >&2; exit 1; }
done

# --- 6. branding (os-release) ---------------------------------------------------------------------------------
python3 "$CTX/image/build/branding.py" --tgos-version "$TGOS_VERSION" --image-version "$TGOS_IMAGE_VERSION" \
  --base-image "$BASE_IMAGE" --build-id "$TGOS_BUILD_ID"

# --- 6b. where updates come from, and the rule that they must be signed --------------------------------------
python3 "$CTX/image/build/update-source.py" --source /usr/lib/tgos/data/update-source.json --variant "$TGOS_VARIANT"

# --- 6c. sound: Bazzite's TuneD profiles for "Balanced" and "Performance" also keep the sound chip awake on AC power (D-145) -----
python3 "$CTX/image/build/sound-profiles.py"

# --- 6d. Waydroid: its service of root waits until the owner has set it up; the menu entry says how (KI-267, D-240) --------------------------
python3 "$CTX/image/build/waydroid-menu.py"

# --- 6e. Passim: no program shares files with the other computers of a network by itself (KI-269, D-242). fwupd would hand it its lists, and it answers on port 27500 of every network -----
if [[ -e /usr/lib/systemd/system/passim.service ]]; then
  [[ "$(grep -vE '^(#|$)' /etc/fwupd/fwupd.conf)" == "[fwupd]" && ! -e /etc/systemd/system/passim.service ]] || { echo "the base sets something for fwupd or Passim itself: read it for D-242" >&2; exit 1; }
  echo "P2pPolicy=nothing" >>/etc/fwupd/fwupd.conf
  ln -s /dev/null /etc/systemd/system/passim.service
fi

# --- 6f. Bazzite's fix for the keyboard of Framework laptops with an Intel processor refuses a driver by `module_blacklist=`. The kernel keeps only the last word of that name, and TGOS's
# is one too (D-243). `modprobe.blacklist=` does the same for this driver, which nothing asks for by its name, and all words of that name count. A laptop that has the old word goes through
# Bazzite's setup once more, which puts the new one in its place and restarts the PC, as it does after a new installation.
setup=/usr/libexec/bazzite-hardware-setup
if grep -q module_blacklist "$setup"; then
  sed -i -e 's|"--append-if-missing=module_blacklist=hid_sensor_hub"|"--append-if-missing=modprobe.blacklist=hid_sensor_hub" "--delete-if-present=module_blacklist=hid_sensor_hub"|' \
    -e 's|! $KARGS =~ "hid_sensor_hub"|! $KARGS =~ "modprobe.blacklist=hid_sensor_hub"|' \
    -e '/^HWS_VER_RAN=/a if grep -q GenuineIntel /proc/cpuinfo && [[ "$(cat /sys/devices/virtual/dmi/id/chassis_vendor)" == Framework && " $(cat /proc/cmdline) " == *" module_blacklist=hid_sensor_hub "* ]]; then HWS_VER_RAN=; fi' "$setup"
  [[ "$(grep -c '"--append-if-missing=modprobe.blacklist=hid_sensor_hub" "--delete-if-present=module_blacklist=hid_sensor_hub"' "$setup") $(grep -cF '! $KARGS =~ "modprobe.blacklist=hid_sensor_hub"' "$setup") $(grep -c '^if grep -q GenuineIntel' "$setup") $(grep -c module_blacklist "$setup")" == "1 1 1 2" ]] && bash -n "$setup" ||
    { echo "$setup uses module_blacklist= in another way than the one that was read for D-243" >&2; exit 1; }
fi

# --- 6g. a Wi-Fi network without a password gets the firewall's zone "public" (KI-310, D-262): pre-up.d/90-tgos-open-wifi needs this usual zone, this other zone, and NetworkManager's dispatcher ---
grep -qx "DefaultZone=FedoraWorkstation" /etc/firewalld/firewalld.conf && [[ -e /usr/lib/firewalld/zones/public.xml && -e /etc/systemd/system/dbus-org.freedesktop.nm-dispatcher.service ]] ||
  { echo "the base's firewall or NetworkManager's dispatcher has changed: read them for D-262" >&2; exit 1; }
[[ -x /usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi ]] || { echo "90-tgos-open-wifi is not executable, so NetworkManager would pass over it" >&2; exit 1; }

# --- 7. packaging hooks: every packaging/*/install.sh (e.g. the security dashboard) ---------------------------
shopt -s nullglob
for inst in "$CTX"/packaging/*/install.sh; do
  echo "running packaging hook $inst"
  DESTDIR=/ TGOS_PYTHONPATH=/usr/lib/tgos/src TGOS_BIN=/usr/bin/tgos bash "$inst" /
done
shopt -u nullglob
# The list of the icons in this folder, once more, now with TGOS's own. Since KDE Frameworks 6.33 Plasma looks an icon up only in that list, and in an image it always counts as
# current, because every file has the same time. The base's list does not know TGOS's icon: the notices, the task bar and the menu showed a blank sheet (E-522).
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor
grep -aqF org.tgos.Dashboard /usr/share/icons/hicolor/icon-theme.cache || { echo "TGOS's icon is not in the list of icons" >&2; exit 1; }
python3 -m compileall -q -j0 --invalidation-mode checked-hash /usr/lib/tgos/src

# --- 7a. the files of /etc that a PC writes again by itself, as it writes them (E-650, D-335) ------------------------------------
# systemd-hwdb-update.service and ldconfig.service do so at the first start of each version, and what they write is not what
# the base ships. Written here already, the two files stay the same on every PC, and a changed one is a local setting that
# tgos-read-settings counts.
systemd-hwdb update
ldconfig -X
# ostree builds SELinux's policy again on the PC at every update (`semodule -N --refresh` in the new version). The rules stay the
# same, but not their order in the file, so every updated PC had another file than the version (E-652). The file is therefore shipped as ostree
# builds it, and the second run shows that it stays so.
semodule -N --refresh
policy=$(sha256sum /etc/selinux/targeted/policy/policy.* /etc/selinux/targeted/active/policy.kern)
semodule -N --refresh
[ "$policy" = "$(sha256sum /etc/selinux/targeted/policy/policy.* /etc/selinux/targeted/active/policy.kern)" ] || { echo "SELinux's policy differs each time it is built" >&2; exit 1; }

# --- 7b. checks of the whole image, after the packaging hooks: what they install is judged too (tester of 0.1.8, F3) ------
# Nothing but TGOS's helper may take a PC back or over to another image: the Bazzite Portal, brh and bruh reach TGOS's replacement
# (image/files/usr/bin/bazzite-rollback-helper), and a base in which anything else rolls back, rebases or switches stops the build
# (third review of 0.1.6, F1 and F2; fourth review, BUILD-CHECK-NARROW).
python3 "$CTX/image/build/rollback-check.py"
# The base's rule for HORI's truck wheel opens the driver's file `keymap`, which says what key a button types, to every account (KI-83, D-231). Only that word goes: the file
# then keeps the mode that the driver gives it, 0644, and the wheel's other settings stay open. udev-check.py stops the build if one of the rules still names it.
horis_rule=/usr/lib/udev/rules.d/99-hori-wheel.rules
if [[ -f $horis_rule ]]; then sed -i -e "s|, RUN+=\"/bin/sh -c 'cd /sys%p && chmod 666 keymap'\"||" -e "/chmod 666 /s/ keymap\b//" "$horis_rule"; fi
# Some SanDisk SD cards show up as "SD032" with 30.6 MB, until the reader is started again. The base has a program for that, but its rule names a folder that is not there (KI-346).
rescan_rule=/usr/lib/udev/rules.d/99-sdcard-rescan.rules
if [[ -f $rescan_rule && -x /usr/libexec/hwsupport/sdcard-rescan.sh ]]; then sed -i 's|/usr/lib/hwsupport/sdcard-rescan|/usr/libexec/hwsupport/sdcard-rescan|' "$rescan_rule"; fi
# Bazzite's recipe for OpenTabletDriver installs that program's rules under a name that udev reads before 72-tgos-input-access.rules, which then takes the USB node of many tablets away
# again, and the program does not find the tablet (KI-557). They get a name between that file and 73-seat-late.rules; a file with the old name goes.
# Only the recipe's lines about rules.d are compared with what was read: the rest of it changes for reasons of its own.
tablets=/usr/share/ublue-os/just/82-bazzite-apps.just
sed -i -e 's|\(/70-opentabletdriver\.rules \)\(/etc/udev/rules\.d/71-opentabletdriver\.rules &&\)|\1/etc/udev/rules.d/72-zz-opentabletdriver.rules \&\& sudo rm -f \2|' \
  -e 's|sudo rm \(/etc/udev/rules\.d/\)71-\(opentabletdriver\.rules\)|sudo rm -f \1{71,72-zz}-\2|' "$tablets"
[[ "$(just --justfile "$tablets" --show opentabletdriver | grep -F rules.d | sed 's/^ *//')" == \
   'sudo cp /tmp/OpenTabletDriver/etc/udev/rules.d/70-opentabletdriver.rules /etc/udev/rules.d/72-zz-opentabletdriver.rules && sudo rm -f /etc/udev/rules.d/71-opentabletdriver.rules && \'$'\n''sudo rm -f /etc/udev/rules.d/{71,72-zz}-opentabletdriver.rules && \' ]] ||
  { echo "ujust opentabletdriver installs its udev rules in another way than the one that was read: read it again (KI-557)" >&2; exit 1; }
# The base has root mount an SD card, and a disk with the name "steamgames", as soon as it is plugged in. They wait until the PC is unlocked (KI-318, D-271).
python3 "$CTX/image/build/card-wait.py"
# input-remapper's helper of root opens only pipes that belong to the person, and writes no file (KI-110, D-277).
python3 "$CTX/image/build/remapper-pipes.py"
# What lies in Homebrew's folder runs by itself only for the folder's owner (KI-324, D-278). The daily update leaves Homebrew to a service that is never root (D-279); uupd itself is asked
# whether it understood that.
python3 "$CTX/image/build/homebrew-owner.py"
visudo -cf /etc/sudoers
sh -n /usr/libexec/tgos/tgos-own-homebrew; bash -n /usr/libexec/tgos/tgos-homebrew-update
[[ $(uupd config-dump | jq .modules.brew.disable) == true ]] || { echo "uupd still updates Homebrew as root: read how it is told what to update now (KI-324)" >&2; exit 1; }
# uupd starts bootc and rpm-ostree through two programs that ask first which version the address names (KI-351, D-305). A uupd that takes the names of its tools from elsewhere would
# download a version that is removed again right after, each day; and one of the two that cannot run would end the updates. (The question comes only before the word `upgrade`, which
# uupd 1.5.10 uses with both. After another word, such as `update`, the version would be loaded and removed, as before D-305.)
for t in bootc rpm-ostree; do
  f=/usr/libexec/tgos/tgos-ask-first-$t; bash -n "$f"
  v=$("/usr/bin/$t" --version) && [[ -n $v ]] || { echo "the base has no $t: updates, the list of skipped versions and the way back need it (KI-493)" >&2; exit 1; }
  [[ -x $f && "$("$f" --version)" == "$v" ]] || { echo "$f does not hand on to $t" >&2; exit 1; }
  grep -qx "Environment=UUPD_[A-Z]*_BINARY=$f" /usr/lib/systemd/system/uupd.service.d/20-tgos-failed-updates.conf
done
[[ $(env $(sed -n 's/^Environment=\(UUPD_.*\)/\1/p' /usr/lib/systemd/system/uupd-manual.service.d/20-tgos-failed-updates.conf) uupd config-dump | jq -r '.modules.system | .["bootc-binary"], .["rpm-ostree-binary"]' | xargs) == \
   "/usr/libexec/tgos/tgos-ask-first-bootc /usr/libexec/tgos/tgos-ask-first-rpm-ostree" ]] || { echo "uupd no longer takes its tools from UUPD_BOOTC_BINARY and UUPD_RPMOSTREE_BINARY: read it again (KI-351)" >&2; exit 1; }
[[ $(env $(sed -n 's/^Environment=\(UUPD_.*\)/\1/p' /usr/lib/systemd/system/uupd.service.d/60-tgos-update-ready.conf) uupd config-dump | jq -r '.modules.system."notify-staged"') == true ]] || \
  { echo "uupd no longer takes UUPD_NOTIFY_STAGED: nobody hears that an update waits for a restart (60-tgos-update-ready.conf)" >&2; exit 1; }
type skopeo systemd-cat timeout >/dev/null
bash -n /usr/libexec/tgos/tgos-screen-open; bash -n /usr/libexec/tgos/tgos-wait-for-unlock; bash -n /usr/libexec/hwsupport/block-device-event.sh; type loginctl pgrep gdbus >/dev/null
# tgos-screen-open asks logind for these, and looks for the lock screen by the first 15 letters of its program. With other names new devices would wait at an open PC, or work at a locked one
# (KI-559). logind says itself what it has: in its file LockedHint is only the end of the word SetLockedHint. KDE's library has its words with a zero after each letter.
logind=$(for at in seat session; do /usr/lib/systemd/systemd-logind --bus-introspect=/org/freedesktop/login1/$at; done)
for w in 'property name="ActiveSession"' 'property name="Class"' 'property name="State"' 'property name="LockedHint"' 'property name="User"' 'method name="SetLockedHint"'; do
  grep -qF "<$w" <<<"$logind" || { echo "systemd-logind has no $w anymore: read tgos-screen-open again (KI-559)" >&2; exit 1; }
done
for w in SetLockedHint /usr/libexec/kscreenlocker_greet; do
  grep -qaF "$w" <(cat /usr/lib64/libKScreenLocker.so.* | tr -d '\0') || { echo "KDE's libKScreenLocker no longer has $w: read tgos-screen-open again (KI-559)" >&2; exit 1; }
done
[[ -x /usr/libexec/kscreenlocker_greet ]] || { echo "KDE's lock screen is no longer /usr/libexec/kscreenlocker_greet: read tgos-screen-open again (KI-559)" >&2; exit 1; }
# The base's virtual display for Sunshine stays off the network (KI-347, D-301).
python3 "$CTX/image/build/virtual-monitor.py"
bash -n /usr/libexec/sunshine-start-vmon; bash -n /usr/libexec/sunshine-stop-vmon; type unshare krfb-virtualmonitor >/dev/null
# After the mount the same script of the base makes Steam's folders on the card. TGOS's program does that in its place (KI-345, D-300).
python3 "$CTX/image/build/card-folders.py"
bash -n /usr/libexec/hwsupport/steamos-automount.sh; python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' /usr/libexec/tgos/tgos-card-folders
# Lines of the base that can only fail here, and say so in the log of every start (D-384).
python3 "$CTX/image/build/quiet-start.py"
# A desktop does not end with a late signal of the console, and the next sign-in screen waits until the last one is gone (KI-638, D-513).
python3 "$CTX/image/build/sign-in-session.py"
sh -n /etc/plasmalogin/wayland-session; sh -n /usr/libexec/tgos/tgos-clear-sign-in; type pgrep timeout >/dev/null
# No udev rule may give input devices to everybody, or run a program as root for a device that any program can make up (Bazzite 45.20261207 opened /dev/uhid).
python3 "$CTX/image/build/udev-check.py"
# 72-tgos-input-access.rules takes the tag "uaccess" from keyboards and mice. udev 260 and older still find a tag that a rule took away when the device has no database entry
# yet (a new device, every device at boot), so the rule would do nothing there (KI-83, D-075, E-154).
udev_version=$(udevadm --version || true)
[ "${udev_version%%[!0-9]*}" -ge 261 ] 2>/dev/null || { echo "udev '$udev_version' is older than 261: 72-tgos-input-access.rules would not work (D-075)" >&2; exit 1; }
# Only root and the group wheel may call or own the services of input-remapper, ratbagd and (but for reading) cardwired, which run as root and ask nobody (KI-84, D-076; KI-267,
# D-240), and no other name on the bus may be open to programs that nobody has read.
python3 "$CTX/image/build/dbus-check.py"
# No polkit rule may decide on rpm-ostree's actions before TGOS's, which asks for an administrator's password before rpm-ostree changes what the next
# start runs (KI-96, D-071: the base's own rule answers yes for rollback, cleanup, cancel and install without one), nor on the firewall, USB devices and the daily update's
# units; and the base may answer yes to nothing that nobody has read (KI-266, D-239).
python3 "$CTX/image/build/polkit-check.py"
# Only root may ask systemd's services for containers, virtual machines, images and disks (KI-264, D-236; KI-311, D-263) and sshd's local door, and no other socket unit of the image may be open to programs that nobody has read.
python3 "$CTX/image/build/sockets-check.py"
# The limits of wpa_supplicant and avahi-daemon (KI-352, D-306): the build stops when the base starts them in another way, or with a setting that would keep them in systemd's own SELinux domain.
python3 "$CTX/image/build/network-services.py"
# No program may make the kernel load the modules that TGOS closes: `tls`, whose flaw in kernel 7.3.6 makes any program root (CVE-2026-145930), and four protocols that no game
# uses (KI-261, D-220).
python3 "$CTX/image/build/modules-check.py"
# No file of the base comes after TGOS's kernel settings with another value (D-221, D-222, D-244).
python3 "$CTX/image/build/sysctl-check.py"
# --- the devices of virtual machines (KI-214, D-260). udev-check.py has read the rules and lines about them. For two `z` lines with one path systemd-tmpfiles does not do what
# tmpfiles.d(5) says, so ask the program itself, below a folder with files of these names.
t=$(mktemp -d)
mkdir -p "$t/dev" "$t/etc" "$t/usr/lib"
touch "$t/dev/vhost-net" "$t/dev/vhost-vsock"
cp -r /usr/lib/tmpfiles.d "$t/usr/lib/"
grep -h '^kvm:' /etc/group /usr/lib/group | head -1 > "$t/etc/group"
g=$(cut -d: -f3 "$t/etc/group")
systemd-tmpfiles --root="$t" --create --prefix=/dev/vhost-net --prefix=/dev/vhost-vsock || echo "systemd-tmpfiles ended with $?"
r=$(stat -c '%n %a %g' "$t/dev/vhost-net" "$t/dev/vhost-vsock" | sed 's|.*/||' | paste -sd,)
rm -rf "$t"
[ "$r" = "vhost-net 660 $g,vhost-vsock 660 $g" ] && [ "$g" -gt 0 ] || { echo "systemd-tmpfiles gives the devices of virtual machines other rights than TGOS wants (660 for the group kvm, $g): $r (D-260)" >&2; exit 1; }
# --- end of the devices
# tgos-kernel-guards keeps programs away from parts of the kernel that are no modules (KI-268, D-241; KI-313, D-264). It needs these three of the kernel.
for c in /usr/lib/modules/*/config; do
  grep -qx 'CONFIG_BPF_LSM=y' "$c" && grep -qx 'CONFIG_DEBUG_INFO_BTF=y' "$c" && grep -qE '^CONFIG_LSM="([a-z]+,)*bpf[,"]' "$c" ||
    { echo "$c: tgos-kernel-guards cannot work with this kernel (KI-313): CONFIG_BPF_LSM, CONFIG_DEBUG_INFO_BTF, bpf in CONFIG_LSM" >&2; exit 1; }
done
# Each guard has to fit this kernel, the memory guard finds Yama's list by its name, and each parameter of Protected Gaming Mode has to be known. A PC would start without them (KI-558).
python3 "$CTX/image/build/kernel-check.py"
# Programs of the base that need no right of root here lose it (D-231, D-268), and the build stops at any other one that nobody has read.
python3 "$CTX/image/build/root-programs.py"
# FSR 4 is on by default for a Radeon RX 9000 card, and an "off" of Bazzite's switch stays off (D-550).
for g in 20-tgos-upscaling 30-systemd-environment-d-generator; do [[ -x /usr/lib/systemd/user-environment-generators/$g ]]; done
bash -n /usr/lib/systemd/user-environment-generators/20-tgos-upscaling
python3 "$CTX/image/build/fsr4-default.py"
just --justfile /usr/share/ublue-os/just/99-bazzite-fsr4.just --show global-fsr4 >/dev/null
# Three rules of udev load a driver that the base keeps from loading: for Broadcom Wi-Fi, USB Wi-Fi by MediaTek and older Logitech wheels (D-552). They stand on these lines of the base. When one is gone, its rule is
# superfluous or meets another driver: read it again. The recipe is the one with which somebody chooses Broadcom's own driver.
while read -r list line; do
  grep -qx "$line" "$list" || { echo "$list no longer has the line '$line': read the rules of D-552 again"; exit 1; }
done <<'LINES'
/usr/lib/modprobe.d/broadcom-wl-blacklist.conf blacklist brcmfmac
/etc/modprobe.d/default-disable-broadcom-wl.conf blacklist wl
/usr/lib/modprobe.d/xone.conf blacklist mt76x2u
/usr/lib/modprobe.d/new-lg4ff.conf blacklist hid_logitech
/etc/modprobe.d/hid-logitech-dd.conf blacklist hid-logitech-new
/usr/share/ublue-os/just/50-akmods.just .*rm -f /etc/modprobe.d/default-disable-broadcom-wl.conf
LINES
# TGOS's own name in what people see, and Bazzite's where it is the credit (D-420). After every check above, because some of them compare a file with the one that was read.
python3 "$CTX/image/build/own-name.py"

# No start may hold an ordering cycle. systemd breaks one by leaving jobs out of the start, says so only in the journal, and chooses the jobs itself: with one wrong
# After= planted in a TGOS unit it left out NetworkManager, tuned and greenboot's check (E-321). `systemd-analyze verify` names a cycle and still exits with 0. The
# mounts of an installed PC come from /etc/fstab, so three made-up ones take part, as systemd-fstab-generator writes them. (The generator itself writes none while
# /sys is read-only, as in this build, and `verify` does not read its folder.) Then a second look with a planted cycle, a unit that needs /boot before the local file
# systems: if that one is not named, the first look proved nothing. The units of the initramfs and of a login are not looked at.
units=/tmp/tgos-start-order
install -d -m 0755 $units/local-fs.target.requires
while read -r unit where type; do
  fsck=''; [[ $type == btrfs ]] || fsck=$'Requires=systemd-fsck@dev-tgos.service\nAfter=systemd-fsck@dev-tgos.service\n'
  printf '[Unit]\nBefore=local-fs.target\n%s[Mount]\nWhat=/dev/tgos\nWhere=%s\nType=%s\n' "$fsck" "$where" "$type" >"$units/$unit"
  ln -s "../$unit" $units/local-fs.target.requires/
done <<'MOUNTS'
boot.mount /boot ext4
boot-efi.mount /boot/efi vfat
var.mount /var btrfs
MOUNTS
start_order() { SYSTEMD_UNIT_PATH=$units: systemd-analyze verify --man=no graphical.target reboot.target poweroff.target suspend.target rescue.target emergency.target 2>&1 || true; }
order=$(start_order)
printf '[Unit]\nDefaultDependencies=no\nRequiresMountsFor=/boot\nBefore=local-fs-pre.target\n[Service]\nExecStart=/usr/bin/true\n' >$units/tgos-planted.service
ln -s ../tgos-planted.service $units/local-fs.target.requires/
planted=$(start_order)
rm -r $units
echo "$order"                              # in the log only: the text depends on the build machine (IPv6), and the image must not
if grep -E 'ordering cycle|Failed to initialize manager' <<<"$order" >&2; then
  echo "the start of this image has an ordering cycle, or systemd-analyze could not look for one" >&2; exit 1
fi
if ! grep -q 'ordering cycle.*tgos-planted.service' <<<"$planted"; then
  echo "$planted" >&2; echo "systemd-analyze did not name the planted ordering cycle: the check of the start's order does not work here" >&2; exit 1
fi

# An hour after a failed daily update TGOS tries it again if uupd had refused to run (KI-188, D-163). tgos-update-retry.service knows that by
# uupd's own words in the journal, so a base whose uupd words it otherwise must stop the build. (Its command `hw-check` has the same words, so
# this does not see a change in the update's own line alone.)
grep -qF 'Hardware checks failed' /usr/bin/uupd || { echo "uupd no longer says \"Hardware checks failed\": adapt tgos-update-retry.service" >&2; exit 1; }
# Why an update did not come is read from its words too (D-387; `judged` in tgos-failed-updates). Without them a metered connection would count as an update that worked, and would not
# be tried again within the hour (KI-495).
for w in 'network is metered' 'network not online' 'battery percent below' module_fail exit_code; do
  grep -qF "$w" /usr/bin/uupd || { echo "uupd no longer says \"$w\": adapt \"judged\" in tgos-failed-updates" >&2; exit 1; }
done

# --- 8. self-checks ------------------------------------------------------------------------------------------
/usr/bin/tgos --version
/usr/bin/tgos bootentries --help >/dev/null
/usr/bin/tgos mode --help >/dev/null
bash -n /usr/libexec/tgos/tgos-protected-hardening
bash -n /usr/libexec/tgos/tgos-panic-restart-end
python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' /usr/libexec/tgos/tgos-update-may-start
# Reports of kernel panics (D-250) were written for a kernel that can keep a dump in the firmware's variables, leaves that off until somebody switches it on, and does not
# restart after a panic by itself, and for systemd-pstore.service, which keeps the dump where tgos-crash-report could not. A base with others stops the build.
python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' /usr/libexec/tgos/tgos-crash-report
type mount stat sync >/dev/null
for c in /usr/lib/modules/*/config; do
  for o in CONFIG_EFI_VARS_PSTORE=y CONFIG_EFI_VARS_PSTORE_DEFAULT_DISABLE=y CONFIG_PANIC_TIMEOUT=0; do
    grep -qx "$o" "$c" || { echo "$c has no $o: read tgos-panic-restart-end and tgos-crash-report again (D-250)" >&2; exit 1; }; done; done
u=/usr/lib/systemd/system/systemd-pstore.service
[[ "$(systemctl --root=/ is-enabled systemd-pstore.service 2>&1)" == enabled ]] && grep -qx 'ConditionDirectoryNotEmpty=/sys/fs/pstore' "$u" && grep -qx 'Before=sysinit.target shutdown.target' "$u" \
  || { echo "$u is not enabled, or has other conditions or another order: read it for tgos-crash-report.service (D-250)" >&2; exit 1; }
# bootloader-update.service runs tgos-boot-loader-update in place of `bootupctl update` (KI-260, D-217). 30-tgos-update.conf empties ExecStart=
# and adds that program: the base's unit must still run `bootupctl update` alone, no drop-in before TGOS's may add a command (the empty
# ExecStart= would drop it without a word), and none after it may empty ExecStart= again. The program needs these tools.
bash -n /usr/libexec/tgos/tgos-boot-loader-update
type cmp cut find grep mountpoint python3 sha512sum stat >/dev/null
u=/usr/lib/systemd/system/bootloader-update.service
[[ "$(grep -c '^ExecStart=' "$u")" == 1 ]] && grep -qx 'ExecStart=/usr/bin/bootupctl update' "$u" || { echo "$u no longer runs \`bootupctl update\` alone: read it again for 30-tgos-update.conf (D-217)" >&2; exit 1; }
for d in "$u.d"/*.conf; do
  if [[ "${d##*/}" < 30-tgos-update.conf ]] && grep -q '^ExecStart=' "$d"; then
    echo "$d adds a command before 30-tgos-update.conf, whose empty ExecStart= would drop it (D-217)" >&2; exit 1
  fi
  if [[ "${d##*/}" > 30-tgos-update.conf ]] && grep -qx 'ExecStart=' "$d"; then
    echo "$d empties ExecStart= after 30-tgos-update.conf: tgos-boot-loader-update would not run (D-217)" >&2; exit 1
  fi
done
grep -q -- '--skip-ms-2023-cert-check' <<< "$(/usr/bin/bootupctl update --help)" || { echo "bootupctl update has no --skip-ms-2023-cert-check: tgos-boot-loader-update would never update GRUB where db lacks Microsoft UEFI CA 2023 (KI-260, D-217)" >&2; exit 1; }
# KDE's compositors get tgos-desktop-cache before they start (KI-229). A drop-in for a unit that KDE renamed would do nothing, in silence.
bash -n /usr/libexec/tgos/tgos-desktop-cache; type chattr lsattr >/dev/null
for u in plasma-kwin_wayland plasma-login-kwin_wayland; do [[ -f /usr/lib/systemd/user/$u.service ]] || { echo "KDE has no user unit $u.service anymore: find the compositor's new name (KI-229)" >&2; exit 1; }; done
# Waydroid's menu entry runs this where Waydroid is not set up (D-240).
bash -n /usr/libexec/tgos/tgos-waydroid; type kdialog >/dev/null
# With a full disk the journal stays in memory (KI-235). A drop-in for another unit, or for one that does more than the move to the disk, would be wrong in silence.
bash -n /usr/libexec/tgos/tgos-journal-room; type df stat tail >/dev/null
u=/usr/lib/systemd/system/systemd-journal-flush.service
[[ "$(grep '^Exec' "$u" | sort | tr '\n' ' ')" == "ExecStart=journalctl --flush ExecStop=journalctl --smart-relinquish-var " ]] || { echo "$u no longer only moves the journal to the disk: read it again for tgos-journal-room (KI-235, D-198)" >&2; exit 1; }
# greenboot's line for the login goes to memory, or a full disk ends its check before it began (tmpfiles.d/tgos-greenboot-motd.conf, KI-252). For another
# path that link would do nothing, in silence, and without /run/motd.d greenboot could not write at all.
grep -qaF '/etc/motd.d/boot-status' /usr/libexec/greenboot/greenboot || { echo "greenboot writes its line for the login somewhere else: adapt tgos-greenboot-motd.conf (KI-252)" >&2; exit 1; }
grep -rqsE '^d!?[[:space:]]+/run/motd\.d([[:space:]]|$)' /usr/lib/tmpfiles.d || { echo "nothing makes /run/motd.d anymore: tgos-greenboot-motd.conf needs it (KI-252)" >&2; exit 1; }
for f in /usr/libexec/tgos/tgos-mode /usr/libexec/tgos/tgos-mok-check /usr/libexec/tgos/tgos-protected-sysctl /usr/libexec/tgos/tgos-update-rule /usr/libexec/tgos/tgos-verity-migrate /usr/libexec/tgos/tgos-kernel-guards \
         /usr/libexec/tgos/tgos-update-kargs /usr/libexec/tgos/tgos-failed-updates /usr/bin/tgos; do
  python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$f"; done
# The helpers of the everyday fixes (`ujust tgos-tweaks`, `ujust check-game-drives`, the user units controller-activity, stay-awake and desktop-vram)
for f in /usr/libexec/tgos/tgos-tweak /usr/libexec/tgos/tgos-game-drives /usr/libexec/tgos/tgos-controller-activity /usr/libexec/tgos/tgos-stay-awake /usr/libexec/tgos/tgos-desktop-vram /usr/libexec/tgos/tgos-game-memory; do
  python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$f"; done
# The settings for Steam's own unit (KI-327) go by the names that KDE makes from its desktop files. Under another name they would do nothing, in silence.
[[ -f /usr/share/applications/steam.desktop ]] || { echo "steam.desktop is gone: Steam's unit has another name now, adapt app-steam@.service.d (KI-327)" >&2; exit 1; }
[[ -f /usr/share/applications/bazzite-steam-bpm.desktop ]] || echo "note: bazzite-steam-bpm.desktop is gone, its copy of app-steam@.service.d has no use anymore (KI-327)"
f=$(grep -rlE --include='*.desktop' '^Exec=(.*[ /"])?(bazzite-)?steam(-bpm)?([ "]|$)' /usr/share/applications | grep -vE '/(steam|bazzite-steam-bpm)\.desktop$' || true)
[[ -z $f ]] || echo "note: $f starts Steam too, and its unit does not get the settings of app-steam@.service.d (KI-327)"
for u in plasma-kwin_wayland plasma-plasmashell; do [[ -f /usr/lib/systemd/user/$u.service ]] || { echo "KDE has no user unit $u.service anymore: find its new name, or the kernel may end it before a game (D-280)" >&2; exit 1; }; done
bash -n /usr/lib/systemd/system-sleep/tgos-game-memory; [[ -x /usr/lib/systemd/system-sleep/tgos-game-memory ]]
# tgos-update-kargs must be able to read this image's own kargs.d (TGOS's file and the base's): a word it refuses would make it change
# nothing at every update to this version (D-060).
python3 -I -B - <<'PY'
import importlib.machinery, importlib.util, pathlib
spec = importlib.util.spec_from_loader("k", importlib.machinery.SourceFileLoader("k", "/usr/libexec/tgos/tgos-update-kargs"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
words = m.kargs_d(pathlib.Path("/"))
assert "tgos.mode=protected" in words, words
assert {"lockdown", "lsm", "tgos.mode"} <= m.protected_keys(), m.protected_keys()     # it never takes these away (rollback-check.py, KNOWN_WORDS)
print("tgos-update-kargs reads", len(words), "kernel parameters from /usr/lib/bootc/kargs.d")
PY
/usr/libexec/tgos/tgos-mode --bogus >/dev/null 2>&1 && { echo "tgos-mode accepted an unknown option" >&2; exit 1; }
# The dashboard's trigger (D-073) runs as root for the active user without a password: it must refuse a job mode with its usage error.
rc=0; /usr/libexec/tgos/tgos-dashboard-trigger status --job-mode=flush >/dev/null 2>&1 || rc=$?
[[ $rc == 2 ]] || { echo "tgos-dashboard-trigger did not refuse a job mode (exit $rc)" >&2; exit 1; }
bash -n /usr/lib/greenboot/green.d/50-tgos-failed-updates
[[ -x /usr/lib/greenboot/green.d/50-tgos-failed-updates ]] || { echo "greenboot would not run 50-tgos-failed-updates: not executable" >&2; exit 1; }
# tgos-failed-updates notices that greenboot took a failed version back by greenboot's own line in the journal of the next start
# ("FALLBACK BOOT DETECTED!", logged before greenboot runs /usr/lib/greenboot/green.d, and only after its way back from failed health
# checks). That was read in the source of greenboot 0.16.4 to 0.16.7 (E-087, evidence/fixes/failed-updates/greenboot-source.py). A base
# with another greenboot stops the build until a person has read it the same way and added it here.
gb=$(rpm -q --qf '%{VERSION}' greenboot)
[[ " 0.16.4 0.16.5 0.16.6 0.16.7 " == *" $gb "* ]] || { echo "greenboot $gb has not been read for tgos-failed-updates (image/build/build.sh)" >&2; exit 1; }
# `tgos-failed-updates unfinalized` (KI-116, D-089) runs as ExecStartPre= of greenboot's health check and writes greenboot's update
# trigger with grub2-editenv. It makes /boot writable for a moment as greenboot does, in greenboot's unit, which has PrivateMounts=yes.
grep -qx 'PrivateMounts=yes' /usr/lib/systemd/system/greenboot-healthcheck.service || { echo "greenboot-healthcheck.service has no PrivateMounts=yes: 20-tgos-unfinalized.conf was written for greenboot's unit with it (D-089)" >&2; exit 1; }
command -v grub2-editenv >/dev/null || { echo "grub2-editenv is missing: tgos-failed-updates unfinalized cannot clear greenboot's trigger" >&2; exit 1; }
# greenboot's check starts after TuneD (D-234). systemd ignores an After= on a unit that is not there, so a base that names it otherwise has to be read again.
[[ -f /usr/lib/systemd/system/tuned.service ]] || { echo "the base has no tuned.service: read 30-tgos-after-tuned.conf again (KI-281, D-234)" >&2; exit 1; }
# The help page's steps for a forgotten login password add `rescue` at the boot menu (IN-32). Root is locked in the base, so the rescue shell opens only because this generator of the base
# acts on that word and tells sulogin to go on without root's password.
g=/usr/lib/systemd/system-generators/coreos-sulogin-force-generator
[[ -x $g ]] && grep -qE '^[^#]*have_some_karg .*[[:space:]]rescue[[:space:];]' "$g" && grep -qx 'Environment=SYSTEMD_SULOGIN_FORCE=1' "$g" ||
  { echo "the base no longer opens rescue mode while root is locked: the help page's steps for a forgotten login password would fail (IN-32)" >&2; exit 1; }
# `tgos-failed-updates arm` (KI-10, D-112) runs as a second ExecStop= of greenboot's trigger unit, after greenboot's own one (which writes
# the trigger that it reads), and writes GRUB's environment in that unit's mount namespace. It also relies on that unit stopping before
# ostree-finalize-staged.service.
u=/usr/lib/systemd/system/greenboot-set-rollback-trigger.service
grep -qx 'PrivateMounts=yes' "$u" || { echo "$u has no PrivateMounts=yes: 20-tgos-count-starts.conf was written for greenboot's unit with it (D-112)" >&2; exit 1; }
grep -qx 'ExecStop=/usr/libexec/greenboot/greenboot set-rollback-trigger' "$u" || { echo "$u does not stop with greenboot's set-rollback-trigger: 20-tgos-count-starts.conf runs after it (D-112)" >&2; exit 1; }
grep -qx 'After=ostree-finalize-staged.service rpm-ostreed.service' "$u" || { echo "$u is no longer ordered after ostree-finalize-staged.service: read it again for 20-tgos-count-starts.conf (D-112)" >&2; exit 1; }
# Only TGOS's drop-in may change that unit: another one with an empty ExecStop= would drop `arm` without a word.
[[ "$(ls -A "$u.d")" == "20-tgos-count-starts.conf" && ! -e "/etc/systemd/system/${u##*/}.d" ]] || { echo "another drop-in changes ${u##*/}: read it for 20-tgos-count-starts.conf (D-112)" >&2; exit 1; }
# `tgos-failed-updates arm-next` (KI-151, D-135) runs as the ExecStop= of TGOS's own tgos-count-next-starts.service. No drop-in may
# change that unit either (review R-4 of E-273). It stops before ostree's and bootc's finalizing units because it is ordered After=
# them, which holds without a cycle only while they have no default dependencies, as in the sources read (ostree v2026.4, bootc v1.17.1).
for n in tgos-count-after-check.service tgos-count-next-starts.service; do
  [[ ! -e "/usr/lib/systemd/system/$n.d" && ! -e "/etc/systemd/system/$n.d" ]] || { echo "a drop-in changes $n: read it for D-135 and D-176" >&2; exit 1; }
done
# TGOS's drop-in for tracefs (KI-228) resets the conditions of systemd's unit and names them again, so it has to be read again when systemd changes them.
u=/usr/lib/systemd/system/sys-kernel-tracing.mount
[[ "$(grep ^Condition "$u" | sort)" == $'ConditionCapability=CAP_SYS_RAWIO\nConditionPathExists=/sys/kernel/tracing\nConditionVirtualization=!lxc' ]] || { echo "$u has other conditions: read it for 20-tgos-protected.conf (KI-228)" >&2; exit 1; }
# tgos-keep-version.service (D-157) is ordered the same way, and its program reads ostree's list of versions as JSON.
k=tgos-keep-version.service
[[ ! -e "/usr/lib/systemd/system/$k.d" && ! -e "/etc/systemd/system/$k.d" ]] || { echo "a drop-in changes $k: read it for D-157" >&2; exit 1; }
grep -q -- --json <<<"$(ostree admin status --help)" || { echo "ostree admin status has no --json: tgos-keep-version cannot read the versions (D-157)" >&2; exit 1; }
grep -qx 'DefaultDependencies=no' /usr/lib/systemd/system/ostree-finalize-staged.service || { echo "ostree-finalize-staged.service has default dependencies now: read it again for $n (D-135)" >&2; exit 1; }
f=/usr/lib/systemd/system/bootc-finalize-staged.service
[[ ! -e "$f" ]] || grep -qx 'DefaultDependencies=no' "$f" || { echo "$f has default dependencies now: read it again for $n (D-135)" >&2; exit 1; }
# Bazzite's `ujust regenerate-grub` and `ujust grub-timeout` write a new boot menu with grub2-mkconfig. Without a setting it takes GRUB's graphical terminal, whose
# name in PCR 8 makes K-10 fail (D-124), so TGOS ships /etc/default/grub (KI-185, D-161). Checked with the base's own scripts: they read the file, and the part of the
# menu that sets the terminal comes out without the words that K-10 refuses.
grep -qx '  . ${sysconfdir}/default/grub' /usr/bin/grub2-mkconfig || { echo "grub2-mkconfig no longer reads /etc/default/grub (D-161)" >&2; exit 1; }
menu=$(set -a; . /etc/default/grub; pkgdatadir=/usr/share/grub bash /etc/grub.d/00_header)
grep -qx 'terminal_output console' <<<"$menu" || { echo "with TGOS's /etc/default/grub, grub2-mkconfig does not choose the console (D-161)" >&2; exit 1; }
if grep -nwE 'gfxterm|normal_exit' <<<"$menu" >&2 || grep -lwE '^[^#]*(gfxterm|normal_exit)' /etc/grub.d/* | grep -vx /etc/grub.d/00_header >&2; then
  echo "a boot menu made by grub2-mkconfig would name a GRUB command that K-10 refuses (D-124, D-161)" >&2; exit 1
fi
# Only greenboot's check may end its count of starts (KI-117, D-113). Fedora's grub-boot-success.service (grub2-tools; its timer is enabled
# for every user) writes boot_success=1 two minutes into a login, also before greenboot's check has passed (read in the units' text). TGOS's
# drop-in keeps it from running where greenboot's program is. The build fails if that program is not where the drop-in looks, if greenboot's
# check is not enabled (no start would pass, and every count would end at the fifth start), if a unit file other than Fedora's names
# grub2-set-bootflag on a line that is not a comment, or if another drop-in for Fedora's unit is in the image. (Helper scripts that a unit runs,
# and drop-ins that a person adds later, in /etc, /run or a home directory, are not looked at.)
[[ -x /usr/libexec/greenboot/greenboot ]] || { echo "greenboot's program is not /usr/libexec/greenboot/greenboot: 20-tgos-greenboot.conf would let grub-boot-success.service end greenboot's count (D-113)" >&2; exit 1; }
[[ "$(systemctl --root=/ is-enabled greenboot-healthcheck.service 2>&1)" == enabled ]] || { echo "greenboot's health check is not enabled: with 20-tgos-greenboot.conf nothing would end a count (D-113)" >&2; exit 1; }
bf=$( { grep -rlsIE '^[[:space:]]*([^#;[:space:]].*)?grub2-set-bootflag' /usr/lib/systemd /usr/local/lib/systemd /etc/systemd || true; } | sort | tr '\n' ' ')
[[ -z "$bf" || "$bf" == "/usr/lib/systemd/user/grub-boot-success.service " ]] || { echo "files that run grub2-set-bootflag: $bf- only grub-boot-success.service has TGOS's drop-in (D-113)" >&2; exit 1; }
u=/usr/lib/systemd/user/grub-boot-success.service
[[ "$(ls -A "$u.d")" == "20-tgos-greenboot.conf" && ! -e "/etc/systemd/user/${u##*/}.d" ]] || { echo "another drop-in changes ${u##*/}: read it for 20-tgos-greenboot.conf (D-113)" >&2; exit 1; }
# Updates come by themselves only because the base switches uupd.timer on: one link in /etc. A base without that link, or with a timer of another name, would take it
# off every installed PC on which nobody changed it (ostree's merge of /etc). No notice would come, because TGOS takes "off" for the person's own choice, and the
# repair could not come by itself either (KI-491). So the build stops unless the timer is on, has a time, starts uupd.service, and that runs the updater with its part
# for the system; and at every file beside TGOS's own that changes one of the two units, until a person has read it.
[[ "$(systemctl --root=/ is-enabled uupd.timer 2>&1)" == enabled ]] || { echo "the base's daily update timer uupd.timer is not enabled: PCs with this image would get no more updates (KI-491)" >&2; exit 1; }
o=$(find /usr/lib/systemd/system/uupd.timer.d /usr/lib/systemd/system/uupd.service.d /etc/systemd/system -path '*/uupd.*' ! -path '*.wants/*' ! -type d ! -name '[1-7]0-tgos-*.conf' 2>/dev/null || true)
[[ -z "$o" ]] || { echo "the base changes the daily update's units in another place: $o: read it (KI-491)" >&2; exit 1; }
t=$(cat /usr/lib/systemd/system/uupd.timer)
{ [[ "$(grep '^On' <<<"$t")" == 'OnCalendar=*-*-* 04:00:00' ]] && grep -qx 'Persistent=true' <<<"$t" && ! grep -E '^Unit=' <<<"$t" | grep -qvx 'Unit=uupd.service'; } || { echo "the base's uupd.timer does not run once a day at 4 a.m., does not make up for that when the PC was off then, or starts something other than uupd.service: read it for the daily update, and for the days that tgos-failed-updates counts by D-430 (KI-491)" >&2; exit 1; }
grep -qE '^ExecStart=/usr/bin/uupd( |$)' /usr/lib/systemd/system/uupd.service || { echo "uupd.service does not run /usr/bin/uupd: read it for the daily update (KI-491)" >&2; exit 1; }
{ ! grep -q -e '--disable-module-system' /usr/lib/systemd/system/uupd.service && [[ $(uupd config-dump | jq .modules.system.disable) == false ]]; } || { echo "uupd's part for the system is switched off: PCs with this image would get no more updates (KI-491)" >&2; exit 1; }
# What a later base could change without a word, and TGOS's updates and its way back rely on (KI-493). Each line stops the build until a person has read the change.
# A second updater that the base switches on would load the versions that updates skip, and bootc's own one restarts the PC by itself.
on=$(find /etc/systemd/system /usr/lib/systemd/system -path '*.wants/*' \( -name 'bootc-fetch-apply-updates.*' -o -name 'rpm-ostreed-automatic.*' \))
[[ -z "$on" ]] || { echo "the base switches on another updater: $on" >&2; exit 1; }
# The checks that greenboot runs at a start, by name: one more that has to pass, or one that the base no longer switches off, could send many PCs back to the version before.
checks=$(cd /usr/lib/greenboot/check && find . /etc/greenboot/check ! -type d | sort | xargs)
[[ "$checks" == "./required.d/01_repository_dns_check.sh ./required.d/02_watchdog.sh ./wanted.d/01_update_platforms_check.sh" ]] || { echo "greenboot runs other checks: $checks" >&2; exit 1; }
grep -qxF 'DISABLED_HEALTHCHECKS=("01_repository_dns_check.sh" "01_update_platforms_check.sh")' /etc/greenboot/greenboot.conf || { echo "greenboot.conf switches off other checks than those of the network" >&2; exit 1; }
# Words of other programs that TGOS's own look for: ostree's for an update that could not be written into the boot menu (KI-250), bootupd's for a newer boot loader (KI-230).
grep -qaF 'ostree-finalize-staged.service failed on previous boot' /usr/lib64/libostree-1.so.1 || { echo "ostree words a failed update in another way: read not_written() in tgos-failed-updates" >&2; exit 1; }
LC_ALL=C grep -qaP 'Updates available: (?!`)' /usr/libexec/bootupd || { echo "bootupd words its news in another way: read tgos-boot-loader-room" >&2; exit 1; }
# One more part of the boot loader would keep GRUB's repairs from PCs without Microsoft's certificate of 2023 (tgos-boot-loader-update, D-217).
[[ "$(ls /usr/lib/efi | xargs)" == "grub2 shim" ]] || { echo "/usr/lib/efi has other parts than GRUB and shim: read D-217 again" >&2; exit 1; }
# Of the two recipes check-anticheat TGOS's must be the one that runs: Bazzite's can take protected kernel parameters away. And Bazzite's check, which TGOS's recipe starts, must be there.
[[ "$(ujust --show check-anticheat)" == *"ujust tgos-mode general"* ]] || { echo "ujust check-anticheat is not TGOS's recipe" >&2; exit 1; }
just --justfile /usr/share/ublue-os/just/96-bazzite-anticheat.just --show check-anticheat >/dev/null
python3 -I -c 'import sys; sys.path.insert(0, "/usr/lib/tgos/src"); from tgos.policy.wellknown import WellKnownKeys; print(len(WellKnownKeys.load().keys), "well-known keys")'
# --- 7c. TGOS's own initramfs, with the dracut module tgos-pin (D-115) ---------------------------------------------
# dracut's log stays out of the image: it names dracut's random temporary folder, so an image that kept it would not
# reproduce (E-231, two lab builds: the initramfs was the same, the image was not). On failure its end is printed here,
# since only the end of the build log is shown. The image keeps one line, the initramfs's SHA-256 (initramfs-tgos.txt),
# which lab/image-build.sh compares with the image's file (lab/release_judge.py judge_build).
install -d -m 0700 /var/tmp/tgos-initramfs
{ echo "# programs the pin uses (absent ones are named)"
  for b in lsattr readlink sha256sum smartctl /usr/lib/systemd/systemd-pcrextend; do command -v "$b" || echo "absent: $b"; done
  rpm -q dracut e2fsprogs composefs ostree || true; } >/var/tmp/tgos-initramfs/programs.txt 2>&1
if ! bash "$CTX/image/build/build-initramfs.sh" 2>/var/tmp/tgos-initramfs/dracut.log >"$REPORT_DIR/initramfs-tgos.txt"; then
  set +x
  echo "## TGOS initramfs build FAILED"
  cat /var/tmp/tgos-initramfs/programs.txt
  grep -E 'dracut\[(E|F|W)\]|rror|cannot|No such' /var/tmp/tgos-initramfs/dracut.log | head -n 20 | cut -c1-300
  echo "## end of the dracut log"; tail -n 25 /var/tmp/tgos-initramfs/dracut.log | cut -c1-300
  exit 1
fi
cat /var/tmp/tgos-initramfs/programs.txt
echo "TGOS initramfs (D-115): $(cat "$REPORT_DIR/initramfs-tgos.txt")"
# E-268: when dracut cannot install one of tgos-pin's files or links, it writes a line to its log and goes on. So the new
# initramfs is read back: each of the module's files byte for byte, its start links and programs, that no other unit or
# drop-in changes its units or the base's units it needs, and the crash restart as the initrd's systemd will read it
# (tgos.policy.initramfs.pin_problems). It also has what opens an encrypted disk with the TPM, so that no PC has to build its own (D-269). Nothing in the initramfs is run.
if ! python3 -I -B - "$(tail -n 1 "$REPORT_DIR/initramfs-tgos.txt" | awk '{print $2}')" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.policy import initramfs
entries, parts = initramfs.read(Path(sys.argv[1]))
problems = initramfs.pin_problems(entries, Path("/") / initramfs.MODULE) + initramfs.disk_unlock_problems(entries)
print(f"TGOS initramfs: {len(entries)} entries in {len(parts)} parts ({', '.join(parts)}); tgos-pin: {len(initramfs.FILES)}",
      f"files, {len(initramfs.WANTS)} start links, {len(initramfs.PROGRAMS)} programs, {len(problems)} problems")
for line in initramfs.manager_settings(entries)[1]:
    print("TGOS initramfs, systemd reads:", line)
for p in problems:
    print("TGOS initramfs:", p, file=sys.stderr)
sys.exit(1 if problems else 0)
PY
then
  set +x
  echo "## the TGOS initramfs could not be read, or lacks part of tgos-pin; dracut's errors and warnings:"
  grep -E 'dracut\[(E|F|W)\]|rror|cannot|No such' /var/tmp/tgos-initramfs/dracut.log | head -n 20 | cut -c1-300
  exit 1
fi
# The same for the picture of the start (D-525): with the theme in the image, the build stops when it did not get into the initramfs, or when nothing is there to look.
if [[ -e /usr/share/plymouth/themes/tgos ]] &&
   ! python3 -I -B "$CTX/packaging/look/check.py" initramfs / "$(tail -n 1 "$REPORT_DIR/initramfs-tgos.txt" | awk '{print $2}')"; then
  set +x
  echo "## the TGOS initramfs lacks part of the start's picture; dracut's errors and warnings:"
  grep -E 'dracut\[(E|F|W)\]|rror|cannot|No such' /var/tmp/tgos-initramfs/dracut.log | head -n 20 | cut -c1-300
  exit 1
fi
rm -rf /var/tmp/tgos-initramfs

BOOT_AFTER=$(boot_path_digest)
echo "boot path digest before=$BOOT_BEFORE after=$BOOT_AFTER" | tee "$REPORT_DIR/boot-path-digest.txt"
[[ "$BOOT_BEFORE" == "$BOOT_AFTER" ]] || { echo "boot payload changed by the TGOS build - refusing" >&2; exit 1; }
[[ "$RECORDS_BEFORE" == "$(records_digest)" ]] || { echo "bootupd's records changed after bootupd-record.py - refusing" >&2; exit 1; }

# --- 8b. the kernel and the initramfs are a published pair (K-10, D-106) -------------------------------------
# The image's own list (data/reference/boot-files.json) must name this variant's kernel and initramfs as they are here, by their PCR 4 and
# PCR 9 digests: an image whose files it does not list would boot to K-10 FAIL. At a change of base, add the new base's values first
# (tools/bootfiles.py add, docs/build-and-test.md "Changing the base").
# D-115: this build's initramfs is new, so the repository's list cannot hold it yet. The image's own copy gets it, named
# "image build VERSION", for a kernel that the list already holds for this variant (bootfiles.own_initramfs_entries); any
# other kernel gets no entry, and the check below stops the build. A remote verifier learns the initramfs at release step 4
# (docs/build-and-test.md "Publishing a version"), read from the published image by its tested digest.
TGOS_VARIANT="$TGOS_VARIANT" BASE_IMAGE="$BASE_IMAGE" TGOS_IMAGE_VERSION="$TGOS_IMAGE_VERSION" python3 -I -B - <<'PY'
import json, os, sys
from pathlib import Path
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.policy.bootfiles import IMAGES, BootFilesList, own_initramfs_entries
path = Path("/usr/lib/tgos/data/reference/boot-files.json")
data = json.loads(path.read_text())
new = own_initramfs_entries(Path("/"), IMAGES[os.environ["TGOS_VARIANT"]], BootFilesList.load(path), os.environ["BASE_IMAGE"],
                            os.environ["TGOS_IMAGE_VERSION"])
for e in new:
    print("boot files: the image's own list gets", e["kernel_version"], "initramfs", e["initrd"][0]["sha256"], "as", e["releases"][0])
if new:
    data["entries"] += new
    path.write_text(json.dumps(data, indent=2) + "\n")
PY
TGOS_VARIANT="$TGOS_VARIANT" python3 -I -B - <<'PY' | tee "$REPORT_DIR/boot-files.txt"
import os, sys
from pathlib import Path
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.policy.bootfiles import IMAGES, BootFilesList, check_image_root, image_boot_files
from tgos.policy.deployment import init_link_problems
listed = BootFilesList.load("/usr/lib/tgos/data/reference/boot-files.json")
image = IMAGES[os.environ["TGOS_VARIANT"]]
for b in image_boot_files(Path("/")):
    print(image, b["kernel_version"], "vmlinuz", b["vmlinuz_sha256"], "authenticode", b["vmlinuz_authenticode_sha256"],
          "initramfs", b["initrd"][0]["sha256"])
# KI-152: the initrd opens the system's init before it measures a pinned word; that is the file systemd runs only while the
# links stay relative (in the initrd the system is at /sysroot).
problems = list(listed.skipped) + check_image_root(Path("/"), image, listed) + init_link_problems(Path("/"))
for p in problems:
    print("boot files:", p, file=sys.stderr)
print(f"{len(listed)} entries in {listed.source}; {len(problems)} problems")
sys.exit(1 if problems else 0)
PY

# --- 9. cleanup (bootc lint: no leftovers in /var, /tmp) ------------------------------------------------------
rm -rf /var/tmp/* /var/cache/dnf /var/log/dnf* /var/lib/dnf/history* 2>/dev/null || true
