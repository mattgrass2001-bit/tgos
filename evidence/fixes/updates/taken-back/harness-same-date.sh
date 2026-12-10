#!/usr/bin/bash
# The helper `ujust tgos-updates` of an image, run against the REAL bootc, ostree and rpm-ostree daemon of that image, with judged results (VIRTUAL: a container).
# lab/image-helper-test.sh starts it in a throw-away container of the image, one scenario per container:
#
#   podman run --rm -i --network=none --memory=300m --cap-add=SYS_ADMIN --tmpfs /sysroot --tmpfs /boot --tmpfs /var/tmp IMAGE bash -s SCENARIO < lab/helper-harness.sh
#
# Inside, a small sysroot is laid out like on a PC (ostree-native test images with a fake kernel), the entry "started" is named by /run/ostree-booted, rpm-ostree's daemon
# runs on a private D-Bus system bus, and a tiny registry in Python serves the test images under ghcr.io/mattgrass2001-bit (registries.conf maps the namespace to it; the
# policy accepts these test images unsigned: signatures are tested by lab/image-update-test.sh, not here). Stand-ins only where a container has no service manager or no
# polkit: pkexec (we are root) and systemctl. Every "+++ ok" or "+++ FAILED" line is one judged fact; the scenario has run to its end if it prints "end of SCENARIO".
# The infrastructure was written by the reviewer of the helper in the fourth review of 0.1.6 (evidence/fixes/updates/review-0.1.6.md, REV4-R5), who found with it what
# three reviews by reading had missed.
set -u
exec 2>&1
SC="${1:-probe}"
say() { printf '\n##### %s\n' "$*"; }

unset container
mount -t tmpfs -o size=16m,mode=755 tmpfs /run || { echo "cannot mount /run"; exit 1; }
mkdir -p /run/ostree /run/dbus
W=/var/tmp/w; mkdir -p "$W/bin" "$W/reg"
NS=ghcr.io/mattgrass2001-bit
P=ostree-image-signed:docker://$NS
D=/ostree/deploy/default/deploy
V6=45.20261125-tgos.0.1.6; V7=45.20261207-tgos.0.1.7; V8=45.20261220-tgos.0.1.8; V9=45.20261220-tgos.0.1.9

say "scenario $SC; versions"
rpm -q bootc ostree rpm-ostree just skopeo dbus-daemon | tr '\n' ' '; echo
echo "recipe sha256: $(sha256sum /usr/share/ublue-os/just/60-custom.just | cut -c1-16)"

# ---------------------------------------------------------------- test images (ostree-native, fake kernel; desktop D*, NVIDIA N*)
ostree init --repo="$W/build" --mode=archive >/dev/null
ts() { echo 2026-11-25T15:40:35Z; }   # every version has the same date, like 0.1.5, 0.1.6 and every version on one Bazzite base (the image's date field carries the base's date)
mk() {  # mk NAME VERSION VARIANT
    local d="$W/tree-$1"
    mkdir -p "$d/usr/lib/modules/6.0.0-fake" "$d/usr/etc" "$d/usr/bin" "$d/usr/share/tgos"
    echo "fake kernel $1" > "$d/usr/lib/modules/6.0.0-fake/vmlinuz"
    echo "fake initramfs $1" > "$d/usr/lib/modules/6.0.0-fake/initramfs.img"
    printf 'NAME=fake\nID=fake\nVERSION_ID=%s\n' "$2" > "$d/usr/lib/os-release"
    ln -s ../lib/os-release "$d/usr/etc/os-release"
    echo "$3" > "$d/usr/share/tgos/variant"
    ostree commit --repo="$W/build" --branch="$1" --tree=dir="$d" --owner-uid=0 --owner-gid=0 --add-metadata-string=version="$2" --timestamp="$(ts $1)" >/dev/null || return 1
    ostree container encapsulate --repo="$W/build" -l ostree.bootable=1 -l containers.bootc=1 -l version="$2" -l org.opencontainers.image.version="$2" \
        "$1" "oci:$W/reg/oci-$1" >/dev/null || return 1
}
for x in "D6 $V6 desktop" "D7 $V7 desktop" "D8 $V8 desktop" "N6 $V6 nvidia-open" "N7 $V7 nvidia-open" "N8 $V8 nvidia-open" "X9 $V9 desktop" "Y9 $V9 nvidia-open"; do
    mk $x || { echo "image build failed: $x"; exit 1; }
done
tags() {  # tags STABLE NVSTABLE: what the registry serves at :stable (the developer builds are always X9 and Y9)
    local n=mattgrass2001-bit
    printf '{"%s/tgos:0.1.6":"oci-D6","%s/tgos:0.1.7":"oci-D7","%s/tgos:0.1.8":"oci-D8","%s/tgos:stable":"oci-%s","%s/tgos-nvidia:0.1.6":"oci-N6","%s/tgos-nvidia:0.1.7":"oci-N7",'\
'"%s/tgos-nvidia:0.1.8":"oci-N8","%s/tgos-nvidia:stable":"oci-%s","%s/tgos-dev:latest":"oci-X9","%s/tgos-nvidia-dev:latest":"oci-Y9"}\n' \
        $n $n $n $n "$1" $n $n $n $n "$2" $n $n > "$W/reg/tags.json"
    echo ">>> the registry serves tgos:stable = $1, tgos-nvidia:stable = $2"
}
tags D8 N8
cat > "$W/registry.py" <<'EOF'
import http.server, json, os, re, sys
ROOT = sys.argv[1]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        with open(os.path.join(ROOT, "registry.log"), "a") as f:
            f.write("%s %s\n" % (self.command, self.path))
    def reply(self, code, body=b"", ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Docker-Distribution-API-Version", "registry/2.0")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
    def blob(self, digest):
        algo, hexd = digest.split(":", 1)
        for d in os.listdir(ROOT):
            p = os.path.join(ROOT, d, "blobs", algo, hexd)
            if d.startswith("oci-") and os.path.exists(p):
                return open(p, "rb").read()
        return None
    def do_GET(self):
        if self.path in ("/v2/", "/v2"):
            return self.reply(200, b"{}")
        m = re.match(r"^/v2/(.+)/(manifests|blobs)/([^/?]+)", self.path)
        if not m:
            return self.reply(404, b'{"errors":[{"code":"NAME_UNKNOWN","message":"unknown"}]}')
        name, kind, ref = m.groups()
        if kind == "manifests":
            if ref.startswith("sha256:"):
                digest = ref
            else:
                layout = json.load(open(os.path.join(ROOT, "tags.json"))).get(name + ":" + ref)
                if not layout:
                    return self.reply(404, b'{"errors":[{"code":"MANIFEST_UNKNOWN","message":"manifest unknown"}]}')
                digest = json.load(open(os.path.join(ROOT, layout, "index.json")))["manifests"][0]["digest"]
            data = self.blob(digest)
            if data is None:
                return self.reply(404, b'{"errors":[{"code":"MANIFEST_UNKNOWN","message":"manifest unknown"}]}')
            mt = json.loads(data).get("mediaType", "application/vnd.oci.image.manifest.v1+json")
            return self.reply(200, data, mt, {"Docker-Content-Digest": digest})
        data = self.blob(ref)
        if data is None:
            return self.reply(404, b'{"errors":[{"code":"BLOB_UNKNOWN","message":"blob unknown"}]}')
        return self.reply(200, data, "application/octet-stream", {"Docker-Content-Digest": ref})
    do_HEAD = do_GET
http.server.ThreadingHTTPServer(("127.0.0.1", 5000), H).serve_forever()
EOF
python3 -I "$W/registry.py" "$W/reg" > "$W/registry.out" 2>&1 &
mkdir -p /etc/containers/registries.conf.d
printf '[[registry]]\nprefix = "ghcr.io/mattgrass2001-bit"\nlocation = "127.0.0.1:5000/mattgrass2001-bit"\ninsecure = true\n' > /etc/containers/registries.conf.d/99-helper-test.conf
jq '.transports.docker["ghcr.io/mattgrass2001-bit"] = [{"type": "insecureAcceptAnything"}]' /etc/containers/policy.json > "$W/policy.json" && cp "$W/policy.json" /etc/containers/policy.json
sleep 1
echo ">>> registry check: $(skopeo inspect --format '{{.Digest}} {{index .Labels "version"}}' docker://$NS/tgos:stable 2>&1 | tail -1)"

# ---------------------------------------------------------------- stand-ins and the real rpm-ostree daemon on a private system bus
cat > "$W/bin/pkexec" <<'EOF'
#!/usr/bin/bash
echo "[pkexec stand-in] runs as root: $*"
exec "$@"
EOF
cat > "$W/start-daemon" <<'EOF'
#!/usr/bin/bash
pgrep -f "rpm-ostree start-daemon" >/dev/null && exit 0
setsid /usr/bin/rpm-ostree start-daemon >> /var/tmp/w/rpm-ostreed.log 2>&1 < /dev/null &
for i in $(seq 1 100); do
    dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.projectatomic.rpmostree1 2>/dev/null | grep -q true && exit 0
    sleep 0.1
done
echo "rpm-ostreed did not start; its log:" >&2; tail -5 /var/tmp/w/rpm-ostreed.log >&2; exit 1
EOF
cat > "$W/bin/systemctl" <<'EOF'
#!/usr/bin/bash
echo "$*" >> /var/tmp/w/systemctl.log
case "$*" in
    "is-active rpm-ostreed") if pgrep -f "rpm-ostree start-daemon" >/dev/null; then echo active; else echo inactive; exit 3; fi ;;
    *"start rpm-ostreed.service") exec /var/tmp/w/start-daemon ;;
    *) exit 0 ;;
esac
EOF
chmod 0755 "$W/bin/pkexec" "$W/bin/systemctl" "$W/start-daemon"
export PATH="$W/bin:/usr/local/bin:/usr/bin:/usr/sbin" HOME=/root
dbus-daemon --system --fork --nopidfile || { echo "no system bus"; exit 1; }
stop_daemon() { pkill -f "rpm-ostree start-daemon"; for i in $(seq 1 50); do pgrep -f "rpm-ostree start-daemon" >/dev/null || return 0; sleep 0.1; done; }

# ---------------------------------------------------------------- the sysroot, like on a PC
mkdir -p /sysroot/ostree/deploy
ostree init --repo=/sysroot/ostree/repo --mode=bare >/dev/null
ostree admin stateroot-init --sysroot=/ default >/dev/null 2>&1 || ostree admin os-init --sysroot=/ default >/dev/null
dep() {  # dep IMAGE REF: deploy IMAGE as the new first entry, following ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/REF
    ostree container image deploy --sysroot / --stateroot default --imgref "ostree-unverified-image:oci:$W/reg/oci-$1" --target-imgref "$P/$2" > "$W/dep.out" 2>&1 \
        || { echo "deploy $1 failed:"; tail -5 "$W/dep.out"; exit 1; }
}
dirs() { ostree admin status --sysroot=/ | sed -nE "s|^[* ] *default ([0-9a-f]{64}\.[0-9]+).*|$D/\1|p"; }
pin() { ostree admin pin --sysroot=/ "$1" >/dev/null || echo "pin $1 failed"; }
unpin() { ostree admin pin --sysroot=/ --unpin "$1" >/dev/null || echo "unpin $1 failed"; }
info() {  # info VARIANT TGOS-VERSION: /usr/share/tgos/image-info.json of the running version (the recipe reads it from the running system)
    jq --arg v "$1" --arg t "$2" '.variant = $v | .tgos_version = $t' /usr/share/tgos/image-info.json > "$W/info.json" && cp "$W/info.json" /usr/share/tgos/image-info.json
}
boot() {  # boot INDEX: start the entry at INDEX of the boot menu (ostree:INDEX). A start empties /run and starts every service anew.
    local dir; dir=$(dirs | sed -n "$(( $1 + 1 ))p")
    [[ -n $dir ]] || { echo "no entry $1"; exit 1; }
    stop_daemon
    rm -rf /run/ostree /run/ostree-booted /run/bootc; mkdir -p /run/ostree
    python3 -I - "$dir" <<'EOF'
import os, sys
import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib
st = os.stat(sys.argv[1])
v = GLib.Variant("a{sv}", {"backing-root-device-inode": GLib.Variant("(tt)", (st.st_dev, st.st_ino))})
open("/run/ostree-booted", "wb").write(v.get_data_as_bytes().get_data())
EOF
    local v; v=$(sed -n 's/^VERSION_ID=//p' "$dir/usr/lib/os-release"); local var; var=$(cat "$dir/usr/share/tgos/variant")
    info "$var" "${v##*tgos.}"
    echo ">>> started ostree:$1 ($v, $var); image-info.json of the running system: variant=$var tgos_version=${v##*tgos.}"
}
restart() {  # what a restart does: ostree-finalize-staged.service writes a staged deployment at shutdown, then the first entry starts
    if [[ -e /run/ostree/staged-deployment ]]; then
        ostree admin finalize-staged --sysroot=/ 2>&1 | sed 's/^/    finalize-staged: /'
    fi
    boot 0
}
show() {  # the real state: the order is the boot menu (first = next start)
    echo "--- ostree admin status (real):"
    ostree admin status --sysroot=/ 2>&1 | grep -vE "^ +(Version|origin refspec):" | sed 's/^/    /'
    echo "--- the same as rpm-ostree status --json (real daemon) gives it to the recipe:"
    local j; j=$(rpm-ostree status --json 2>&1) || { echo "    rpm-ostree failed: $j"; return; }
    jq -r '.deployments[] | "    \(.version) \(."container-image-reference" // "-" | sub("^ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/"; ""))  booted=\(.booted) staged=\(.staged) pinned=\(.pinned) csum=\(.checksum[0:8])"' <<<"$j"
}
upgrade() {  # what Bazzite's updater runs every day
    echo "--- uupd: bootc upgrade"
    timeout 120 bootc upgrade 2>&1 | grep -vE "^(Fetching|layers|  )" | sed 's/^/    /'
}
recipe() {  # recipe ANSWER [ARG]: the real recipe of the image, as the user runs it
    local a=$1; shift
    echo "--- \$ ujust tgos-updates $*    (answer: $a)"
    case $a in
        y)   printf 'y\n' | timeout 180 ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        yy)  printf 'y\ny\n' | timeout 180 ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        n)   printf 'n\n' | timeout 180 ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        yn)  printf 'y\nn\n' | timeout 180 ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        enter) printf '\n' | timeout 180 ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        eof) timeout 180 ujust tgos-updates "$@" < /dev/null > "$W/r.out" 2>&1; rc=$? ;;
        yes) yes | timeout 180 ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
    esac
    grep -vE "^(Fetching|layers|  [a-z])" "$W/r.out" | sed 's/^/    | /'
    echo "    rc=$rc"
}
json_keys() {
    echo "--- keys of each deployment in the real rpm-ostree JSON:"
    rpm-ostree status --json | jq -c '.deployments[] | keys' | sed 's/^/    /'
}

# ---------------------------------------------------------------- judging
ok() { echo "+++ ok: $*"; }
bad() { echo "+++ FAILED: $*"; }
state() {  # the entries in boot order (first = next start): VERSION@ADDRESS, "*" = running, "+" = loaded for the next start, "(pinned)"
    rpm-ostree status --json | jq -r '[.deployments[] | (if .booted then "*" else "" end) + (if .staged then "+" else "" end) + (.version | sub(".*tgos\\."; "")) + "@"
        + ((."container-image-reference" // "none") | sub("^ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/"; "") | sub("@sha256:.*"; "@DIGEST"))
        + (if .pinned then "(pinned)" else "" end) + (if ((."requested-packages" // []) | length) > 0 then "(+packages)" else "" end)] | join(" | ")'
}
expect_state() { local s; s=$(state); if [[ $s == "$1" ]]; then ok "$2: $s"; else bad "$2: the entries are '$s', expected '$1'"; fi; }
expect_out() { if grep -qE -- "$1" "$W/r.out"; then ok "$2"; else bad "$2 (the helper's answer has no '$1')"; fi; }
expect_no_out() { if grep -qE -- "$1" "$W/r.out"; then bad "$2 (the helper's answer has '$1')"; else ok "$2"; fi; }
expect_rc() { if [[ $rc == "$1" ]]; then ok "$2 (status $rc)"; else bad "$2 (status $rc, expected $1)"; fi; }
expect_upgrade() { local o; o=$(timeout 120 bootc upgrade 2>&1); if grep -qE -- "$1" <<<"$o"; then ok "$2"; else bad "$2 (bootc upgrade said: $(tail -1 <<<"$o"))"; fi; }

# ---------------------------------------------------------------- scenarios
case $SC in
story)  # the guide's way, twice: a bad version, back from the boot menu, hold; follow again; the next one is bad too, back to the held version (third review, HOLD-NOOP)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade; restart
    expect_state "*0.1.7@tgos:stable | 0.1.6@tgos:stable" "the update to 0.1.7 runs"
    say "0.1.7 is bad: the previous entry from the boot menu, hold, yes"; boot 1; recipe y hold
    expect_out "Without hold, the next start would run version .*0\.1\.7" "hold names the version that would start"; expect_out "The next restart removes: .*0\.1\.7" "and what the restart removes"
    expect_rc 0 "hold"; expect_out "^Restart the computer now\.$" "it asks for a restart, because a version was loaded"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos:stable" "after the restart the held 0.1.6 runs, and 0.1.7 is gone"
    expect_upgrade "No update available|No changes in" "the daily updater finds nothing for a held PC"
    say "0.1.8 is published; follow again"; tags D8 N8; recipe eof
    expect_rc 0 "the plain helper"; restart; expect_state "*0.1.8@tgos:stable | 0.1.6@tgos:0.1.6" "0.1.8 runs, the held 0.1.6 is the previous entry"
    say "0.1.8 is bad too: the held 0.1.6 from the boot menu, hold, yes"; boot 1; recipe y hold
    expect_out "already follows ghcr.io/mattgrass2001-bit/tgos:0\.1\.6" "hold sees that the running version is already held"
    expect_out "stays as the previous version" "the other one stays"; expect_out "no restart is needed" "nothing had to be loaded"; expect_rc 0 "hold"
    expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable" "the running, held version is the next start"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable" "and it runs after the restart"
    expect_upgrade "No update available|No changes in" "the daily updater leaves it alone"
    ;;
answers)  # a loaded update, and every way to say no
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade
    expect_state "+0.1.7@tgos:stable | *0.1.6@tgos:stable" "the updater has loaded 0.1.7"
    for a in n eof enter; do
        recipe $a hold; expect_out "the next start would run the loaded update .*0\.1\.7" "hold ($a) names the loaded update"
        expect_out "Nothing changed\." "hold ($a) changes nothing"; expect_rc 1 "hold ($a)"
        expect_state "+0.1.7@tgos:stable | *0.1.6@tgos:stable" "after the answer $a everything is as before"
    done
    recipe y hold; expect_rc 0 "hold (y)"; expect_state "+0.1.6@tgos:0.1.6 | *0.1.6@tgos:stable" "the loaded update is replaced by the held version"
    recipe eof hold; expect_no_out "would run" "hold again before the restart asks nothing"; expect_rc 0 "hold again"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos:stable" "after the restart the held version runs"
    ;;
newest)  # hold in the newest version: the restart would remove the previous one, so it asks (fourth review, REV4-R2)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade; restart
    recipe eof hold; expect_out "The next restart removes: .*0\.1\.6" "hold in the newest version says that 0.1.6 would go"
    expect_out "answer no: start the previous version from the boot menu" "and what to do if the running one is the bad one"; expect_rc 1 "hold without an answer"
    expect_state "*0.1.7@tgos:stable | 0.1.6@tgos:stable" "nothing changed"
    recipe y hold; expect_rc 0 "hold (y)"; restart; expect_state "*0.1.7@tgos:0.1.7 | 0.1.7@tgos:stable" "with yes, 0.1.7 is held"
    ;;
third)  # the rare state of the fourth review: the next start has rpm-ostree changes, the running version is held, and a third version is pinned behind it
    tags D8 N8; dep D7 tgos:stable; dep D6 tgos:0.1.6; pin 1; pin 0; dep D8 tgos:stable; unpin 1
    o=$(dirs | head -1).origin; printf '\n[packages]\nrequested=vlc;\n' >> "$o"; boot 1
    expect_state "0.1.8@tgos:stable(+packages) | *0.1.6@tgos:0.1.6 | 0.1.7@tgos:stable(pinned)" "the state"
    recipe y hold; expect_rc 0 "hold"; expect_out "stays as the previous version" "the helper puts the running entry first"
    expect_no_out "rpm-ostree rollback" "it does not advise rpm-ostree rollback, which would start the pinned 0.1.7"
    expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable(+packages) | 0.1.7@tgos:stable(pinned)" "the running, held version is first"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable(+packages) | 0.1.7@tgos:stable(pinned)" "and it runs after the restart"
    ;;
pinned)  # the question leaves a pinned version out, and the restart keeps it
    tags D8 N8; dep D6 tgos:stable; dep D7 tgos:stable; pin 0; pin 1; dep D8 tgos:stable; unpin 2; boot 2
    expect_state "0.1.8@tgos:stable | 0.1.7@tgos:stable(pinned) | *0.1.6@tgos:stable" "the state"
    recipe y hold; expect_out "The next restart removes: [^,]*0\.1\.8[^,]*\.$" "the question names 0.1.8 and not the pinned 0.1.7"; expect_rc 0 "hold"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.7@tgos:stable(pinned) | 0.1.6@tgos:stable" "after the restart: the held version, and the pinned one is still there"
    ;;
images)  # a held desktop PC tries the NVIDIA image, which "does not start", and changes back (fourth review, REV4-R1)
    tags D8 N8; dep D6 tgos:0.1.6; boot 0
    recipe eof nvidia; expect_rc 0 "nvidia on a held PC"; expect_out "stays on version 0\.1\.6" "nvidia keeps the hold"
    restart; expect_state "*0.1.6@tgos-nvidia:0.1.6 | 0.1.6@tgos:0.1.6" "the NVIDIA image of the held version runs"
    say "it does not start: the previous entry, desktop"; boot 1; recipe y desktop
    expect_out "already follows ghcr.io/mattgrass2001-bit/tgos:0\.1\.6" "desktop sees that the running entry is the image asked for"; expect_rc 0 "desktop"
    expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos-nvidia:0.1.6" "the desktop image is the next start again"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos-nvidia:0.1.6" "and it runs, still held"
    say "a PC that follows the newest version: nvidia, then desktop from the boot menu"; tags D8 N8
    recipe eof; restart; expect_state "*0.1.8@tgos:stable | 0.1.6@tgos:0.1.6" "follow again: 0.1.8"
    recipe eof nvidia; expect_no_out "stays on version" "nvidia on a PC without a hold holds nothing"; restart
    expect_state "*0.1.8@tgos-nvidia:stable | 0.1.8@tgos:stable" "the NVIDIA image runs"
    boot 1; recipe eof desktop; expect_out "stays as the previous version" "desktop from the boot menu puts the desktop image first"
    expect_state "*0.1.8@tgos:stable | 0.1.8@tgos-nvidia:stable" "the desktop image is the next start"
    ;;
local)  # local rpm-ostree changes as the real daemon reports them
    tags D6 N6; dep D6 tgos:stable; boot 0
    o=$(dirs | head -1).origin; stop_daemon
    printf '\n[packages]\nrequested=vlc;htop;\n\n[overrides]\nremove=firefox;\nreplace=repo=updates-testing,mesa-va-drivers,mesa-vulkan-drivers;\n\n[rpmostree]\nregenerate-initramfs=true\n' >> "$o"
    recipe n nvidia; expect_out "local changes made with rpm-ostree: .*htop.*vlc" "the added packages are named"
    expect_out "removed: firefox" "the removed package"; expect_out "replaced from repo=updates-testing: mesa-va-drivers mesa-vulkan-drivers" "the replacement, readable"
    expect_out "initramfs settings" "the initramfs setting"; expect_no_out '\["' "no raw JSON in the question"
    expect_out "Nothing changed\." "no changes nothing"; expect_rc 0 "the answer no"
    expect_state "*0.1.6@tgos:stable(+packages)" "nothing was loaded"
    ;;
dev)  # the developer builds: a question, repositories of their own, hold by digest, and the way back
    tags D7 N7; dep D7 tgos:stable; boot 0
    recipe n dev; expect_out "before any test has run on them" "dev warns"; expect_out "Nothing changed\." "no changes nothing"; expect_rc 1 "dev, no"
    recipe y dev; expect_rc 0 "dev, yes"; expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos-dev:latest" "the address of the developer builds"
    restart; expect_state "*0.1.9@tgos-dev:latest | 0.1.7@tgos:stable" "the developer build runs, the tested version is the previous entry"
    recipe eof dev; expect_no_out "before any test" "dev on a PC that follows them asks nothing"; expect_out "no restart is needed" "and loads nothing"
    recipe y hold; expect_rc 0 "hold on a developer build"; expect_out "stays on this developer build" "hold says so"
    restart; expect_state "*0.1.9@tgos-dev@DIGEST | 0.1.9@tgos-dev:latest" "the developer build is held by its digest"
    expect_upgrade "No update available|No changes in" "the daily updater finds nothing for a held developer build"
    recipe eof; expect_rc 0 "the plain helper"; expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos:stable" "no word brings the tested versions back"
    restart; expect_state "*0.1.7@tgos:stable | 0.1.9@tgos-dev@DIGEST" "the tested version runs again"
    ;;
back)  # the project takes a bad version back: 'stable' moves to an OLDER-dated version. Does a PC follow?
    tags D8 N8; dep D8 tgos:stable; boot 0
    echo "created (image config): D7 $(skopeo inspect --config oci:$W/reg/oci-D7 | jq -r .created), D8 $(skopeo inspect --config oci:$W/reg/oci-D8 | jq -r .created)"
    rpm-ostree status --json | jq -r '.deployments[] | "    deployment \(.version) timestamp=\(.timestamp)"'
    expect_state "*0.1.8@tgos:stable" "the PC runs 0.1.8"
    say "0.1.8 is bad: the project moves stable back to 0.1.7"; tags D7 N7
    echo "--- bootc upgrade --check"; timeout 120 bootc upgrade --check 2>&1 | grep -vE "^(Fetching|layers|  )" | sed 's/^/    /'
    upgrade
    expect_state "+0.1.7@tgos:stable | *0.1.8@tgos:stable" "bootc upgrade loads the older 0.1.7"
    restart; expect_state "*0.1.7@tgos:stable | 0.1.8@tgos:stable" "after the restart the PC runs 0.1.7"
    rpm-ostree status --json | jq -r '.deployments[] | "    deployment \(.version) timestamp=\(.timestamp) booted=\(.booted)"'
    expect_upgrade "No update available" "and the updater then finds nothing"
    ;;
backrpm)  # the same move, but the PC updates with rpm-ostree (as Bazzite's updater does on a PC with local rpm-ostree changes)
    tags D8 N8; dep D8 tgos:stable; boot 0
    say "stable moves back to 0.1.7; rpm-ostree upgrade"; tags D7 N7
    timeout 180 rpm-ostree upgrade > "$W/u.out" 2>&1; echo "    status $?"; grep -vE "^(Fetching|layers|  )" "$W/u.out" | tail -8 | sed 's/^/    | /'
    echo "    entries: $(state)"
    say "rpm-ostree upgrade --allow-downgrade (the guide's advice)"
    timeout 180 rpm-ostree upgrade --allow-downgrade > "$W/u.out" 2>&1; echo "    status $?"; grep -vE "^(Fetching|layers|  )" "$W/u.out" | tail -8 | sed 's/^/    | /'
    echo "    entries: $(state)"
    ;;
fwdrpm)  # forwards with rpm-ostree, to know that the stand-in images work with it at all
    tags D7 N7; dep D7 tgos:stable; boot 0
    say "stable moves forwards to 0.1.8; rpm-ostree upgrade"; tags D8 N8
    timeout 180 rpm-ostree upgrade > "$W/u.out" 2>&1; echo "    status $?"; grep -vE "^(Fetching|layers|  )" "$W/u.out" | tail -8 | sed 's/^/    | /'
    echo "    entries: $(state)"
    ;;
*) echo "unknown scenario $SC"; exit 2 ;;
esac
say "end of $SC"
echo "--- rpm-ostreed log (tail):"; tail -3 "$W/rpm-ostreed.log" 2>/dev/null | sed 's/^/    /'
