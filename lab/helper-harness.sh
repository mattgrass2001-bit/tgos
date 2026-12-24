#!/usr/bin/bash
# The helper `ujust tgos-updates` of an image, run against the REAL bootc, ostree and rpm-ostree daemon of that image, with judged results (VIRTUAL: a container).
# lab/image-helper-test.sh starts it in a throw-away container of the image, one scenario per container:
#
#   podman run --rm -i --timeout 900 --network=none --memory=300m --cap-add=SYS_ADMIN --tmpfs /sysroot --tmpfs /boot --tmpfs /var/tmp IMAGE bash -s SCENARIO < lab/helper-harness.sh
#
# Inside, a small sysroot is laid out like on a PC (ostree-native test images with a fake kernel), the entry "started" is named by /run/ostree-booted, rpm-ostree's daemon
# runs on a private D-Bus system bus, and a tiny registry in Python serves the test images under ghcr.io/mattgrass2001-bit (registries.conf maps the namespace to it; the
# policy accepts these test images unsigned: signatures are tested by lab/image-update-test.sh, not here). The recipe runs as a normal user (uid 1000), as on a PC.
# Stand-ins only where a container has no service manager or no polkit: systemctl, and pkexec, which is a setuid-root copy of setpriv here. Like the real pkexec it
# starts the command as root with a new environment and refuses a caller whose SHELL is not in /etc/shells; it refuses like a closed password window while
# /var/tmp/w/refuse exists (fifth review, HARN-3, R5M-02, R5M-03). Every "+++ ok" or "+++ FAILED" line is one judged fact; the scenario has run to its end if it prints
# "end of SCENARIO".
# The infrastructure was written by the reviewer of the helper in the fourth review of 0.1.6 (evidence/fixes/updates/review-0.1.6.md, REV4-R5), who found with it what
# three reviews by reading had missed. The fifth review (2026-12-10) put 78 faults into the helper one at a time; the scenarios after "dev" catch the 31 that the first
# eight let pass, and its reading of this file (HARN-1 to HARN-11) made the judging stricter.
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
# With --tree, lab/image-helper-test.sh mounts the recipe, tgos-failed-updates and the update data of the working tree at /x. They are copied into place: the normal user who runs the recipe
# cannot read a file that is mounted from /mnt/c (input/output error; the sceptic of HARN-3).
if [[ -e /x/60-custom.just ]]; then
    install -m 0644 /x/60-custom.just /usr/share/ublue-os/just/60-custom.just && install -m 0644 /x/update-source.json /usr/lib/tgos/data/update-source.json \
        && install -m 0755 /x/tgos-failed-updates /usr/libexec/tgos/tgos-failed-updates \
        || { echo "cannot copy the files of the working tree"; exit 1; }
fi

say "scenario $SC; versions"
rpm -q bootc ostree rpm-ostree just skopeo dbus-daemon | tr '\n' ' '; echo
echo "recipe sha256: $(sha256sum /usr/share/ublue-os/just/60-custom.just | cut -c1-16)"

# ---------------------------------------------------------------- test images (ostree-native, fake kernel; desktop D*, NVIDIA N*, developer builds X9, X9b and Y9)
ostree init --repo="$W/build" --mode=archive >/dev/null
mk() {  # mk NAME VERSION VARIANT
    local d="$W/tree-$1"
    mkdir -p "$d/usr/lib/modules/6.0.0-fake" "$d/usr/etc" "$d/usr/bin" "$d/usr/share/tgos"
    echo "fake kernel $1" > "$d/usr/lib/modules/6.0.0-fake/vmlinuz"
    echo "fake initramfs $1" > "$d/usr/lib/modules/6.0.0-fake/initramfs.img"
    printf 'NAME=fake\nID=fake\nVERSION_ID=%s\n' "$2" > "$d/usr/lib/os-release"
    ln -s ../lib/os-release "$d/usr/etc/os-release"
    echo "$3" > "$d/usr/share/tgos/variant"
    ostree commit --repo="$W/build" --branch="$1" --tree=dir="$d" --owner-uid=0 --owner-gid=0 --add-metadata-string=version="$2" >/dev/null || return 1
    ostree container encapsulate --repo="$W/build" -l ostree.bootable=1 -l containers.bootc=1 -l version="$2" -l org.opencontainers.image.version="$2" \
        "$1" "oci:$W/reg/oci-$1" >/dev/null || return 1
}
# Every developer build of a branch has the same version number (lab/image-build.sh makes it from the Bazzite and the TGOS version only, GitHub changes only the
# build id), so X9 and X9b are two builds of 0.1.9, told apart only by their digest (fifth review, HARN-2).
for x in "D6 $V6 desktop" "D7 $V7 desktop" "D8 $V8 desktop" "N6 $V6 nvidia-open" "N7 $V7 nvidia-open" "N8 $V8 nvidia-open" "X9 $V9 desktop" "X9b $V9 desktop" "Y9 $V9 nvidia-open"; do
    mk $x || { echo "image build failed: $x"; exit 1; }
done
digest12() { jq -r '.manifests[0].digest[7:19]' "$W/reg/oci-$1/index.json"; }  # the start of the digest of a test image: the helper names a developer build with it
X9=$(digest12 X9); X9b=$(digest12 X9b); Y9=$(digest12 Y9)
echo ">>> the developer builds, all $V9: X9 = build $X9 and X9b = build $X9b (desktop), Y9 = build $Y9 (NVIDIA)"
tags() {  # tags STABLE NVSTABLE [DEV]: what the registry serves at :stable, and at tgos-dev:latest (X9 if not named; tgos-nvidia-dev:latest is always Y9)
    local n=mattgrass2001-bit
    printf '{"%s/tgos:0.1.6":"oci-D6","%s/tgos:0.1.7":"oci-D7","%s/tgos:0.1.8":"oci-D8","%s/tgos:stable":"oci-%s","%s/tgos-nvidia:0.1.6":"oci-N6","%s/tgos-nvidia:0.1.7":"oci-N7",'\
'"%s/tgos-nvidia:0.1.8":"oci-N8","%s/tgos-nvidia:stable":"oci-%s","%s/tgos-dev:latest":"oci-%s","%s/tgos-nvidia-dev:latest":"oci-Y9"}\n' \
        $n $n $n $n "$1" $n $n $n $n "$2" $n "${3:-X9}" $n > "$W/reg/tags.json"
    echo ">>> the registry serves tgos:stable = $1, tgos-nvidia:stable = $2, tgos-dev:latest = ${3:-X9}"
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
# every rule under the namespace goes, also those for the developer builds: the longest name wins
jq '.transports.docker |= with_entries(select(.key | startswith("ghcr.io/mattgrass2001-bit") | not)) | .transports.docker["ghcr.io/mattgrass2001-bit"] = [{"type": "insecureAcceptAnything"}]' /etc/containers/policy.json > "$W/policy.json" && cp "$W/policy.json" /etc/containers/policy.json
# The test registry has to answer before a scenario starts. --no-tags: otherwise skopeo also asks for the list of tags, which registries.conf does not redirect, at the
# real ghcr.io (fifth review, HARN-10 and R5M-10: every scenario printed an error here and nothing judged it). 300 tries (60 s), not 50: on the lab's
# hard disk the first start of Python alone took 11 s (0.1.8 base part). The loop ends at the first answer.
for i in $(seq 1 300); do
    r=$(skopeo inspect --no-tags --format '{{.Digest}} {{index .Labels "version"}}' docker://$NS/tgos:stable 2>&1 | tail -1)
    [[ $r == sha256:*" $V8" ]] && break
    sleep 0.2
done
echo ">>> registry check: $r"
[[ $r == sha256:*" $V8" ]] || { echo "the test registry does not answer"; exit 1; }

# ---------------------------------------------------------------- the user, the stand-ins, and the real rpm-ostree daemon on a private system bus
useradd -m -u 1000 tester 2> "$W/useradd.out" || { cat "$W/useradd.out"; echo "cannot add the user"; exit 1; }
install -m 4755 /usr/bin/setpriv /usr/libexec/helper-test-root || { echo "cannot make the setuid helper"; exit 1; }   # on "/": the tmpfs of /var/tmp is nosuid
cat > "$W/bin/pkexec" <<'EOF'
#!/usr/bin/bash
# Like pkexec: refuses while /var/tmp/w/refuse exists (the password window was closed), refuses a SHELL that is not in /etc/shells (Homebrew's zsh), and starts the command
# as root with a new environment. PATH is the real pkexec's with the folder of the stand-ins first: ostree starts ostree-finalize-staged.service through systemctl, and a
# container has only the stand-in for it (the sceptic of R5M-03).
if [[ -e /var/tmp/w/refuse ]]; then echo "[pkexec stand-in] Error executing command as another user: Request dismissed"; exit 126; fi
if [[ -n ${SHELL+set} ]] && ! grep -qxF -- "$SHELL" /etc/shells; then echo "[pkexec stand-in] The value for the SHELL variable was not found in the /etc/shells file"; exit 127; fi
echo "[pkexec stand-in, called by uid $(id -u)] runs as root with a new environment: $*"
cd / && exec /usr/libexec/helper-test-root --reuid 0 --regid 0 --clear-groups env -i PATH=/var/tmp/w/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/bin HOME=/root \
    ${SHELL:+"SHELL=$SHELL"} LANG="${LANG:-C.UTF-8}" PKEXEC_UID="$(id -u)" "$@"
EOF
cat > "$W/bin/as-user" <<'EOF'
#!/usr/bin/bash
# The recipe runs as a normal user, as on a PC. D-Bus starts rpm-ostreed when the user's rpm-ostree asks for it (here through dbus-daemon-launch-helper, as on a PC
# through systemd); it is started before all the same, as the sceptic of HARN-3 tried it, except while a scenario keeps the daemon from starting (nodaemon).
[[ -e /var/tmp/w/nodaemon ]] || /var/tmp/w/start-daemon || exit 1
exec setpriv --reuid 1000 --regid 1000 --init-groups env HOME=/home/tester USER=tester LOGNAME=tester "$@"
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
chmod 0755 "$W/bin/pkexec" "$W/bin/as-user" "$W/bin/systemctl" "$W/start-daemon"
# The user's login shell is not in /etc/shells (Homebrew's zsh): the recipe has to give pkexec one that is (R5M-03).
export PATH="$W/bin:/usr/local/bin:/usr/bin:/usr/sbin" HOME=/root SHELL=/home/linuxbrew/.linuxbrew/bin/zsh
dbus-daemon --system --fork --nopidfile || { echo "no system bus"; exit 1; }
stop_daemon() { pkill -f "rpm-ostree start-daemon"; for i in $(seq 1 50); do pgrep -f "rpm-ostree start-daemon" >/dev/null || return 0; sleep 0.1; done; }
echo ">>> the recipe runs as $(setpriv --reuid 1000 --regid 1000 --init-groups id); what the stand-in for pkexec starts runs as $(setpriv --reuid 1000 --regid 1000 --init-groups /usr/libexec/helper-test-root --reuid 0 --regid 0 --clear-groups id)"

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
upgrade() {  # what Bazzite's updater runs every day (not judged here: expect_upgrade judges it)
    echo "--- uupd: bootc upgrade"
    timeout 120 bootc upgrade 2>&1 | grep -vE "^(Fetching|layers|  )" | sed 's/^/    /'
}
recipe() {  # recipe ANSWER [WORD]: the real recipe of the image, as the user (uid 1000) runs it; ANSWER is what is typed (yn: y, then n), eof: no input at all
    local a=$1; shift
    echo "--- \$ ujust tgos-updates $*    (answer: $a)"
    case $a in
        y)   printf 'y\n' | timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        Y)   printf 'Y\n' | timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        yy)  printf 'y\ny\n' | timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        n)   printf 'n\n' | timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        yn)  printf 'y\nn\n' | timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        enter) printf '\n' | timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
        eof) timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" < /dev/null > "$W/r.out" 2>&1; rc=$? ;;
        yes) yes | timeout 180 "$W/bin/as-user" ujust tgos-updates "$@" > "$W/r.out" 2>&1; rc=${PIPESTATUS[1]} ;;
    esac
    grep -vE "^(Fetching|layers|  [a-z])" "$W/r.out" | sed 's/^/    | /'
    echo "    rc=$rc"
}
json_keys() {
    echo "--- keys of each deployment in the real rpm-ostree JSON:"
    rpm-ostree status --json | jq -c '.deployments[] | keys' | sed 's/^/    /'
}
daemon() {  # daemon off|on: rpm-ostree's daemon cannot be started (its D-Bus service is hidden, as if rpm-ostreed were broken), or it can again
    local f=/usr/share/dbus-1/system-services/org.projectatomic.rpmostree1.service
    if [[ $1 == off ]]; then stop_daemon; mkdir -p "$W/hidden"; mv "$f" "$W/hidden/"; touch "$W/nodaemon"; else mv "$W/hidden/${f##*/}" "$f"; rm -f "$W/nodaemon"; fi
    dbus-send --system --type=method_call --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ReloadConfig >/dev/null
    echo ">>> rpm-ostree's daemon can $([[ $1 == off ]] && echo "NOT ")be started"
}
karg() {  # karg: load the kernel parameter tgos.test=1 for the next start, as `ujust tgos-restore-parameters` loads its parameters. In a container rpm-ostree then ends
          # with an error of its last check ("Sanity-checking final rootfs: bwrap(/usr/bin/true)"): bwrap cannot run here. The change is loaded before that check, which
          # the facts after it show (the sceptics of R5M-05 and R5M-06).
    echo "--- \$ rpm-ostree kargs --append=tgos.test=1"; timeout 120 rpm-ostree kargs --append=tgos.test=1 2>&1 | tail -4 | sed 's/^/    /'
}

# ---------------------------------------------------------------- judging
ok() { echo "+++ ok: $*"; }
bad() { echo "+++ FAILED: $*"; }
state() {  # the entries in boot order (first = next start): VERSION@ADDRESS, "*" = running, "+" = loaded for the next start, "#BUILD" = the start of the digest of a
           # developer build (all builds of the developer branch have one version number: HARN-2), "(pinned)", "(+packages)" = local rpm-ostree packages
    rpm-ostree status --json | jq -r '[.deployments[] | (if .booted then "*" else "" end) + (if .staged then "+" else "" end) + (.version | sub(".*tgos\\."; "")) + "@"
        + ((."container-image-reference" // "none") | sub("^ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/"; "") | sub("@sha256:.*"; "@DIGEST"))
        + (if ((."container-image-reference" // "") | test("-dev[:@]")) then "#" + ((."container-image-reference-digest" // "sha256:????????????")[7:19]) else "" end)
        + (if .pinned then "(pinned)" else "" end) + (if ((."requested-packages" // []) | length) > 0 then "(+packages)" else "" end)] | join(" | ")'
}
expect_state() { local s; s=$(state); if [[ $s == "$1" ]]; then ok "$2: $s"; else bad "$2: the entries are '$s', expected '$1'"; fi; }
expect_out() { if grep -qE -- "$1" "$W/r.out"; then ok "$2"; else bad "$2 (the helper's answer has no '$1')"; fi; }
expect_no_out() { if grep -qE -- "$1" "$W/r.out"; then bad "$2 (the helper's answer has '$1')"; else ok "$2"; fi; }
# expect_line LINE TEXT: LINE, exactly, is a whole line of the helper's answer. The helper prints each question with the answer it read, also when the answer comes from a
# pipe (fifth review, HARN-11), so the evidence shows what was asked and what was answered: "Keep X? [y/N] y", or "Keep X? [y/N] " when nothing came.
expect_line() { if grep -qxF -- "$1" "$W/r.out"; then ok "$2: $1"; else bad "$2 (the helper's answer has no line '$1')"; fi; }
expect_rc() { if [[ $rc == "$1" ]]; then ok "$2 (status $rc)"; else bad "$2 (status $rc, expected $1)"; fi; }
expect_upgrade() {  # expect_upgrade LINE TEXT: the daily updater (bootc upgrade) finds nothing: status 0, the whole line LINE in its answer, and the same entries before and
                    # after. bootc prints "No changes in ..." also right before it loads a version, so that line proves nothing (fifth review, HARN-1).
    local before o u; before=$(state); o=$(timeout 120 bootc upgrade 2>&1); u=$?
    echo "--- uupd: bootc upgrade (status $u)"; grep -vE "^(Fetching|layers|  )" <<<"$o" | sed 's/^/    /'
    if [[ $u == 0 ]] && grep -qxE -- "$1" <<<"$o" && [[ $(state) == "$before" ]]; then ok "$2"; else bad "$2 (status $u; the entries are now '$(state)')"; fi
}
expect_refused() {  # expect_refused PATTERN TEXT: bootc upgrade, run without the setting of the updater's units, is refused with PATTERN in its answer and changes nothing
    local before o u; before=$(state); o=$(timeout 120 bootc upgrade 2>&1); u=$?
    echo "--- bootc upgrade, without CONTAINERS_POLICY_JSON (status $u)"; grep -vE "^(Fetching|layers|  )" <<<"$o" | sed 's/^/    /'
    if [[ $u != 0 ]] && grep -qE -- "$1" <<<"$o" && [[ $(state) == "$before" ]]; then ok "$2 (status $u)"; else bad "$2 (status $u; the entries are now '$(state)')"; fi
}
expect_karg() {  # expect_karg TEXT: the next start has the kernel parameter that karg loaded (the entries alone cannot show it: the sceptic of R5M-06)
    local k; k=$(rpm-ostree kargs 2>&1 | tail -1); if [[ " $k " == *" tgos.test=1 "* ]]; then ok "$1"; else bad "$1 (the next start has: $k)"; fi
}

# ---------------------------------------------------------------- scenarios
case $SC in
story)  # the guide's way, twice: a bad version, back from the boot menu, hold; follow again; the next one is bad too, back to the held version (third review, HOLD-NOOP)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade; restart
    expect_state "*0.1.7@tgos:stable | 0.1.6@tgos:stable" "the update to 0.1.7 runs"
    say "0.1.7 is bad: the previous entry from the boot menu, hold, yes"; boot 1; recipe y hold
    expect_out "Without hold, the next start would run version .*0\.1\.7" "hold names the version that would start"; expect_out "The next restart removes: .*0\.1\.7" "and what the restart removes"
    expect_line "Keep $V6 (ghcr.io/mattgrass2001-bit/tgos:stable)? [y/N] y" "the question of hold names the running version; the answer"
    expect_rc 0 "hold"; expect_out "^Restart the computer now\.$" "it asks for a restart, because a version was loaded"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos:stable" "after the restart the held 0.1.6 runs, and 0.1.7 is gone"
    expect_upgrade "No update available\." "the daily updater finds nothing for a held PC"
    say "0.1.8 is published; follow again"; tags D8 N8; recipe eof
    expect_rc 0 "the plain helper"; restart; expect_state "*0.1.8@tgos:stable | 0.1.6@tgos:0.1.6" "0.1.8 runs, the held 0.1.6 is the previous entry"
    say "0.1.8 is bad too: the held 0.1.6 from the boot menu, hold, yes"; boot 1; recipe y hold
    expect_out "already follows ghcr.io/mattgrass2001-bit/tgos:0\.1\.6" "hold sees that the running version is already held"
    expect_line "Make $V6 (ghcr.io/mattgrass2001-bit/tgos:0.1.6) the next start, and keep it? [y/N] y" "the question of hold in a held version; the answer"
    expect_out "stays as the previous version" "the other one stays"; expect_out "no restart is needed" "nothing had to be loaded"; expect_rc 0 "hold"
    expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable" "the running, held version is the next start"
    # the updater runs before the restart, so that the fact after the restart can fail on its own (fifth review, HARN-4)
    expect_upgrade "No update available\." "the daily updater leaves it alone"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable" "and after the updater and a restart it still runs"
    ;;
answers)  # a loaded update, and every way to say no
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade
    expect_state "+0.1.7@tgos:stable | *0.1.6@tgos:stable" "the updater has loaded 0.1.7"
    for a in n eof enter; do
        recipe $a hold; expect_out "the next start would run the loaded update .*0\.1\.7" "hold ($a) names the loaded update"
        typed=""; [[ $a == n ]] && typed=n
        expect_line "Keep $V6 (ghcr.io/mattgrass2001-bit/tgos:stable)? [y/N] $typed" "hold ($a): the question, and what the helper read"
        expect_line "Nothing changed." "hold ($a) changes nothing"; expect_rc 1 "hold ($a)"
        expect_state "+0.1.7@tgos:stable | *0.1.6@tgos:stable" "after the answer $a everything is as before"
    done
    recipe y hold; expect_rc 0 "hold (y)"; expect_state "+0.1.6@tgos:0.1.6 | *0.1.6@tgos:stable" "the loaded update is replaced by the held version"
    recipe eof hold; expect_no_out "would run|\[y/N\]" "hold again before the restart asks nothing"; expect_rc 0 "hold again"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos:stable" "after the restart the held version runs"
    ;;
newest)  # hold in the newest version: the restart would remove the previous one, so it asks (fourth review, REV4-R2)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade; restart
    recipe eof hold; expect_out "The next restart may remove: .*0\.1\.6" "hold in the newest version says that 0.1.6 may go"
    expect_out "Answer no and run: ujust tgos-updates back" "and what to do if the running one is the bad one"; expect_rc 1 "hold without an answer"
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
    upgrade; restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable(+packages) | 0.1.7@tgos:stable(pinned)" "and after the daily updater and a restart it still runs"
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
    upgrade; restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos-nvidia:0.1.6" "and after the daily updater and a restart it runs, still held"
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
    expect_line "Continue? [y/N] n" "the question about local changes; the answer"
    expect_line "Nothing changed." "no changes nothing"; expect_rc 0 "the answer no"
    expect_state "*0.1.6@tgos:stable(+packages)" "nothing was loaded"
    ;;
dev)  # the developer builds: a question, repositories of their own, hold by digest, and the way back
    tags D7 N7; dep D7 tgos:stable; boot 0
    recipe n dev; expect_out "before any test has run on them" "dev warns"; expect_line "Follow the developer builds? [y/N] n" "the question of dev; the answer"
    expect_line "Nothing changed." "no changes nothing"; expect_rc 1 "dev, no"
    recipe y dev; expect_rc 0 "dev, yes"; expect_line "Follow the developer builds? [y/N] y" "the question; the answer"
    expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos-dev:latest" "the address of the developer builds"
    restart; expect_state "*0.1.9@tgos-dev:latest#$X9 | 0.1.7@tgos:stable" "the developer build runs, the tested version is the previous entry"
    recipe eof dev; expect_no_out "before any test|\[y/N\]" "dev on a PC that follows them asks nothing"; expect_out "no restart is needed" "and loads nothing"
    recipe y hold; expect_rc 0 "hold on a developer build"; expect_out "stays on this developer build" "hold says so"
    expect_line "Keep $V9 (ghcr.io/mattgrass2001-bit/tgos-dev:latest, build $X9)? [y/N] y" "the question names the developer build with the start of its digest"
    restart; expect_state "*0.1.9@tgos-dev@DIGEST#$X9 | 0.1.9@tgos-dev:latest#$X9" "the developer build is held by its digest"
    say "a newer developer build of the same version is published"; tags D7 N7 X9b
    expect_upgrade "No update available\." "the daily updater finds nothing for a held developer build"
    recipe eof; expect_rc 0 "the plain helper"; expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos:stable" "no word brings the tested versions back"
    restart; expect_state "*0.1.7@tgos:stable | 0.1.9@tgos-dev@DIGEST#$X9" "the tested version runs again"
    ;;
# ================================================================ from the fifth review (2026-12-10) on: each scenario below names the finding it is there for
story2)  # like story, with the two runs of hold that story leaves out: on a PC that is held already, and without an answer in the held version from the boot menu (R5M-05)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade; restart; boot 1; recipe y hold; restart
    expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos:stable" "the held 0.1.6 runs"
    recipe eof hold; expect_rc 0 "hold on a PC that is held already"; expect_no_out "\[y/N\]" "it asks nothing"; expect_out "no restart is needed" "and loads nothing"
    expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos:stable" "and changes nothing"
    tags D8 N8; recipe eof; restart; boot 1
    expect_state "0.1.8@tgos:stable | *0.1.6@tgos:0.1.6" "0.1.8 was bad too: the held 0.1.6 from the boot menu"
    recipe eof hold; expect_out "already follows" "hold sees that the running version is already held"; expect_line "Nothing changed." "without an answer nothing changes"
    expect_rc 1 "hold without an answer"; expect_state "0.1.8@tgos:stable | *0.1.6@tgos:0.1.6" "the order is as before"
    ;;
words)  # a word the helper does not know (a typing mistake), and a yes in capitals (R5M-09)
    tags D8 N8; dep D6 tgos:0.1.6; boot 0
    recipe eof hodl; expect_rc 2 "an unknown word"; expect_out "^usage: ujust tgos-updates" "the helper names the words it knows"
    expect_state "*0.1.6@tgos:0.1.6" "and changes nothing: the PC is still held"
    recipe Y dev; expect_rc 0 "dev (Y)"; expect_line "Follow the developer builds? [y/N] Y" "the question; the answer in capitals"
    expect_state "+0.1.9@tgos-dev:latest#$X9 | *0.1.6@tgos:0.1.6" "a yes in capitals is a yes"
    ;;
nvidia)  # a PC with the NVIDIA image: every word stays with the NVIDIA image, also on the developer builds; desktop on a held developer build (R5M-04)
    tags D7 N7; dep N6 tgos-nvidia:stable; boot 0; upgrade; restart
    expect_state "*0.1.7@tgos-nvidia:stable | 0.1.6@tgos-nvidia:stable" "the update to 0.1.7 of the NVIDIA image runs"
    recipe y hold; expect_rc 0 "hold"; expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos-nvidia:0\.1\.7 " "hold keeps the NVIDIA image"
    restart; expect_state "*0.1.7@tgos-nvidia:0.1.7 | 0.1.7@tgos-nvidia:stable" "the held NVIDIA version runs"
    tags D8 N8; recipe eof; expect_rc 0 "the plain helper"; restart
    expect_state "*0.1.8@tgos-nvidia:stable | 0.1.7@tgos-nvidia:0.1.7" "follow again: 0.1.8 of the NVIDIA image"
    recipe y dev; expect_rc 0 "dev"; expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos-nvidia-dev:latest " "the developer builds of the NVIDIA image"
    restart; expect_state "*0.1.9@tgos-nvidia-dev:latest#$Y9 | 0.1.8@tgos-nvidia:stable" "the developer build of the NVIDIA image runs"
    recipe eof dev; expect_rc 0 "dev again"; expect_no_out "before any test|\[y/N\]" "dev on an NVIDIA PC that follows them asks nothing"
    recipe y hold; expect_rc 0 "hold on the developer build"; restart
    expect_state "*0.1.9@tgos-nvidia-dev@DIGEST#$Y9 | 0.1.9@tgos-nvidia-dev:latest#$Y9" "it is held by its digest"
    recipe eof desktop; expect_rc 0 "desktop on a held developer build"; expect_out "The developer build you run was held" "the helper says that the hold ends"
    expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos-dev:latest " "and it stays on the developer builds"
    restart; expect_state "*0.1.9@tgos-dev:latest#$X9 | 0.1.9@tgos-nvidia-dev@DIGEST#$Y9" "the developer build of the desktop image runs"
    # the sceptic of R5M-04: the message that a hold ends must not come on a developer build that is not held
    recipe eof nvidia; expect_rc 0 "nvidia on a developer build that is not held"; expect_no_out "was held" "the helper says nothing about a hold"
    expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos-nvidia-dev:latest " "and it stays on the developer builds"
    ;;
devask)  # hold on a developer build asks like every hold, and "dev" ends that hold, as the helper advises (R5M-07)
    tags D7 N7; dep D7 tgos:stable; boot 0; recipe y dev; restart
    recipe eof hold; expect_out "The next restart may remove: .*0\.1\.7" "hold on a developer build says that the tested version may go"; expect_rc 1 "hold without an answer"
    expect_state "*0.1.9@tgos-dev:latest#$X9 | 0.1.7@tgos:stable" "nothing changed"
    recipe y hold; restart; expect_state "*0.1.9@tgos-dev@DIGEST#$X9 | 0.1.9@tgos-dev:latest#$X9" "the developer build is held"
    recipe eof dev; expect_rc 0 "dev on a held developer build"; expect_no_out "before any test|\[y/N\]" "it asks nothing"
    expect_out "^Restart the computer now\.$" "and loads what the address of the developer builds names"
    restart; expect_state "*0.1.9@tgos-dev:latest#$X9 | 0.1.9@tgos-dev@DIGEST#$X9" "the PC follows the developer builds again"
    ;;
devplain)  # a developer build is bad: the tested version from the boot menu, then the plain helper, as the warning of "dev" says (R5M-01; the helper did nothing here before 62c1fab)
    tags D7 N7; dep D7 tgos:stable; boot 0; recipe y dev; restart
    expect_state "*0.1.9@tgos-dev:latest#$X9 | 0.1.7@tgos:stable" "the developer build runs"
    say "it is bad: the tested version from the boot menu, and the plain helper"; boot 1; recipe eof; expect_rc 0 "the plain helper"
    expect_out "already follows ghcr.io/mattgrass2001-bit/tgos:stable\. " "it sees that the running version follows the tested versions"; expect_no_out "\[y/N\]" "it asks nothing"
    expect_line "$V7 (ghcr.io/mattgrass2001-bit/tgos:stable) starts next; $V9 (ghcr.io/mattgrass2001-bit/tgos-dev:latest, build $X9) stays as the previous version." \
        "it puts the running version first and names the developer build"
    expect_state "*0.1.7@tgos:stable | 0.1.9@tgos-dev:latest#$X9" "the tested version is the next start"
    expect_upgrade "No update available\." "the daily updater finds nothing"
    restart; expect_state "*0.1.7@tgos:stable | 0.1.9@tgos-dev:latest#$X9" "after the updater and a restart the tested version runs"
    ;;
followmenu)  # a held PC: the newer version is started from the boot menu and is fine now; the plain helper there follows the tested versions again (R5M-01)
    tags D8 N8; dep D8 tgos:stable; dep D6 tgos:0.1.6; boot 1
    expect_state "0.1.6@tgos:0.1.6 | *0.1.8@tgos:stable" "the state: the held 0.1.6 is the next start, 0.1.8 runs from the boot menu"
    recipe eof; expect_rc 0 "the plain helper"; expect_out "already follows ghcr.io/mattgrass2001-bit/tgos:stable\. " "it sees that the running version follows the tested versions"
    expect_out "no restart is needed" "and loads nothing"; expect_state "*0.1.8@tgos:stable | 0.1.6@tgos:0.1.6" "0.1.8 is the next start"
    expect_upgrade "No update available\." "the daily updater finds nothing"
    restart; expect_state "*0.1.8@tgos:stable | 0.1.6@tgos:0.1.6" "after the updater and a restart 0.1.8 runs, and the PC follows the tested versions"
    say "the NVIDIA image is the next start, the desktop image runs from the boot menu: the plain helper puts it first too (the sceptic of R5M-01)"
    recipe eof nvidia; restart; boot 1
    expect_state "0.1.8@tgos-nvidia:stable | *0.1.8@tgos:stable" "the state"
    recipe eof; expect_rc 0 "the plain helper"; expect_out "stays as the previous version" "it puts the running image first"
    expect_state "*0.1.8@tgos:stable | 0.1.8@tgos-nvidia:stable" "the desktop image is the next start"
    ;;
devhold)  # a developer build is bad: the tested version from the boot menu, then hold (R5M-07)
    tags D7 N7; dep D7 tgos:stable; boot 0; recipe y dev; restart
    say "it is bad: the tested version from the boot menu, and hold"; boot 1; recipe y hold; expect_rc 0 "hold"
    expect_line "You run version $V7 (ghcr.io/mattgrass2001-bit/tgos:stable). Without hold, the next start would run version $V9 (ghcr.io/mattgrass2001-bit/tgos-dev:latest, build $X9)." \
        "hold names the developer build that would start"
    expect_out "Updates come from ghcr.io/mattgrass2001-bit/tgos:0\.1\.7 " "hold in the tested version holds the tested version"
    restart; expect_state "*0.1.7@tgos:0.1.7 | 0.1.7@tgos:stable" "after the restart the tested version runs, held"
    ;;
dev2)  # two developer builds of one version (HARN-2): the newer one is bad, the older one is started from the boot menu and held (R5M-07); the facts say WHICH build
    tags D7 N7; dep D7 tgos:stable; boot 0; recipe y dev; restart; tags D7 N7 X9b; upgrade; restart
    expect_state "*0.1.9@tgos-dev:latest#$X9b | 0.1.9@tgos-dev:latest#$X9" "the newer developer build runs"
    say "it is bad: the older developer build from the boot menu, hold"; boot 1; recipe y hold; expect_rc 0 "hold"
    expect_line "You run version $V9 (ghcr.io/mattgrass2001-bit/tgos-dev:latest, build $X9). Without hold, the next start would run version $V9 (ghcr.io/mattgrass2001-bit/tgos-dev:latest, build $X9b)." \
        "hold names both builds, each with the start of its digest"
    restart; expect_state "*0.1.9@tgos-dev@DIGEST#$X9 | 0.1.9@tgos-dev:latest#$X9" "the older developer build runs, held by its digest"
    say "follow the developer builds again; the newest one is still bad: the held build from the boot menu, hold"; recipe eof dev; restart
    expect_state "*0.1.9@tgos-dev:latest#$X9b | 0.1.9@tgos-dev@DIGEST#$X9" "the newest developer build runs again"
    boot 1; recipe y hold; expect_out "already follows ghcr.io/mattgrass2001-bit/tgos-dev@sha256:" "hold sees that the running build is already held"; expect_rc 0 "hold"
    expect_state "*0.1.9@tgos-dev@DIGEST#$X9 | 0.1.9@tgos-dev:latest#$X9b" "the held developer build is the next start"
    ;;
devback)  # the way back for a developer build: the second build of the same version is bad, the first one from the boot menu, hold (HARN-2, as its sceptic tried it)
    tags D7 N7; dep D7 tgos:stable; boot 0
    recipe y dev; restart; tags D7 N7 X9b; upgrade; restart
    expect_state "*0.1.9@tgos-dev:latest#$X9b | 0.1.9@tgos-dev:latest#$X9" "the second developer build runs, the first is the previous entry"
    recipe eof hold; expect_out "The next restart may remove: .*build $X9" "hold in the newest build names the build that may go"; expect_rc 1 "hold without an answer"
    say "the second build is bad: the first one from the boot menu, hold, yes"; boot 1; recipe y hold
    expect_out "You run version .*build $X9.*the next start would run version .*build $X9b" "hold tells the two builds apart"; expect_rc 0 "hold"
    restart; expect_state "*0.1.9@tgos-dev@DIGEST#$X9 | 0.1.9@tgos-dev:latest#$X9" "the first build is held by its digest, and the second is gone"
    expect_upgrade "No update available\." "the daily updater finds nothing, although a newer developer build is published"
    ;;
place2)  # the running, held version is the third entry (a pinned version between): set-default needs its real place, not a fixed 1 (R5M-05, HARN-5)
    tags D8 N8; dep D6 tgos:0.1.6; dep D7 tgos:stable; pin 0; pin 1; dep D8 tgos:stable; unpin 2; boot 2
    expect_state "0.1.8@tgos:stable | 0.1.7@tgos:stable(pinned) | *0.1.6@tgos:0.1.6" "the state"
    recipe y hold; expect_rc 0 "hold"; expect_out "stays as the previous version" "the helper puts the running entry first"
    expect_state "*0.1.6@tgos:0.1.6 | 0.1.8@tgos:stable | 0.1.7@tgos:stable(pinned)" "the running, held version is first"
    ;;
sameimage)  # desktop on a desktop PC that runs its previous version from the boot menu: two versions at one address are the updater's business (R5M-05)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade; restart; boot 1
    expect_state "0.1.7@tgos:stable | *0.1.6@tgos:stable" "the state"
    recipe eof desktop; expect_rc 0 "desktop"; expect_no_out "already follows|starts next" "desktop does not put the older version first"
    expect_state "0.1.7@tgos:stable | *0.1.6@tgos:stable" "the order is as before"
    # since 62c1fab the plain helper puts a running version first when the other one follows another address (R5M-01); here both follow the same one
    recipe eof; expect_rc 0 "the plain helper"; expect_no_out "already follows|starts next" "the plain helper does not put it first either"
    expect_state "0.1.7@tgos:stable | *0.1.6@tgos:stable" "the order is still as before"
    ;;
twice)  # back from the boot menu, and the daily updater has loaded the bad version again before hold: it is there twice, and the question names it once (REV4-R4; R5M-09)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade; restart; boot 1; upgrade
    expect_state "+0.1.7@tgos:stable | 0.1.7@tgos:stable | *0.1.6@tgos:stable" "the state: 0.1.7 is there twice"
    recipe y hold; expect_out "The next restart removes: [^,]*0\.1\.7[^,]*\.$" "the question names 0.1.7 once"; expect_rc 0 "hold"
    restart; expect_state "*0.1.6@tgos:0.1.6 | 0.1.6@tgos:stable" "after the restart the held 0.1.6 runs, and both entries of 0.1.7 are gone"
    ;;
kargs)  # a kernel parameter is loaded for the next start (rpm-ostree kargs, ujust tgos-restore-parameters): a switch would drop it without a trace (R5M-06)
    tags D6 N6; dep D6 tgos:stable; boot 0; karg; show
    expect_state "+0.1.6@tgos:stable | *0.1.6@tgos:stable" "a change of the running version is loaded"; expect_karg "the next start has the parameter"
    recipe y hold; expect_out "A change of this version is loaded for the next start" "hold sees the loaded change"; expect_rc 1 "hold"
    expect_state "+0.1.6@tgos:stable | *0.1.6@tgos:stable" "and leaves it alone"; expect_karg "the parameter is still loaded"
    recipe eof; expect_rc 0 "the plain helper, which changes no address"; expect_no_out "A change of this version" "is not stopped"
    expect_state "+0.1.6@tgos:stable | *0.1.6@tgos:stable" "and loads nothing new"; expect_karg "the parameter is still loaded"
    restart; recipe eof hold; expect_rc 0 "hold after the restart"
    expect_state "+0.1.6@tgos:0.1.6 | *0.1.6@tgos:stable | 0.1.6@tgos:stable" "the held version is loaded"; expect_karg "and it has the parameter"
    ;;
kargsheld)  # the same on a PC that is held already: hold again must not drop the loaded parameter (R5M-05)
    tags D8 N8; dep D6 tgos:0.1.6; boot 0; karg
    expect_state "+0.1.6@tgos:0.1.6 | *0.1.6@tgos:0.1.6" "the change is loaded"; expect_karg "the next start has the parameter"
    recipe y hold; expect_rc 0 "hold on a held PC"; expect_state "+0.1.6@tgos:0.1.6 | *0.1.6@tgos:0.1.6" "the loaded change is still there"
    expect_karg "and the next start still has the parameter"
    ;;
cancelled)  # the password dialog is cancelled (pkexec fails): nothing changes, and the helper does not say that anything did (R5M-02)
    tags D8 N8; dep D6 tgos:0.1.6; pin 0; dep D8 tgos:stable; unpin 1; boot 1
    expect_state "0.1.8@tgos:stable | *0.1.6@tgos:0.1.6" "the state"
    touch "$W/refuse"
    # since E-760 the helper knows pkexec's own status for a closed window (126) and says that, for a switch and for the order
    recipe y hold; expect_out "^You closed the password window, so nothing was changed\." "hold says that nothing changed"; expect_rc 126 "hold ends with the status of pkexec"
    expect_no_out "starts next|stays on version" "and does not say that the version is kept"
    expect_state "0.1.8@tgos:stable | *0.1.6@tgos:0.1.6" "nothing changed"
    recipe y nvidia; expect_rc 126 "nvidia ends with the status of pkexec"; expect_out "^You closed the password window, so nothing was changed\." "and says that nothing changed"
    expect_no_out "stays on version|Restart the computer|no restart is needed" "a switch that was not allowed is not called done"
    expect_state "0.1.8@tgos:stable | *0.1.6@tgos:0.1.6" "nothing changed"
    rm -f "$W/refuse"
    ;;
nodaemon)  # rpm-ostree cannot tell the helper the state (its daemon does not start): the helper stops at once and changes nothing. A helper without `set -e`
           # went on with an empty state, past every question, to the switch (R5M-02's fault l07, which "cancelled" catches no more: since 62c1fab the helper handles
           # a failed switch itself)
    tags D7 N7; dep D6 tgos:stable; boot 0; daemon off
    recipe eof nvidia; expect_out "^error: .*org\.projectatomic\.rpmostree1" "the user's rpm-ostree cannot reach its daemon"; expect_rc 1 "the helper stops with its error"
    expect_no_out "Updates come from|pkexec stand-in" "it does not go on to a switch"
    daemon on; expect_state "*0.1.6@tgos:stable" "nothing was loaded"
    ;;
rootpolicy)  # root has a policy.json of its own in its home: the switch follows the system's rule all the same (F3 of the third review; R5M-03)
    tags D7 N7; dep D6 tgos:stable; boot 0
    h=$(readlink -f "$HOME"); mkdir -p "$h/.config/containers"; echo '{"default":[{"type":"reject"}]}' > "$h/.config/containers/policy.json"; echo ">>> root's own policy: $HOME/.config/containers/policy.json refuses every image"
    expect_refused "is rejected by policy" "without the setting, root's own policy counts for bootc"
    recipe eof nvidia; expect_rc 0 "nvidia"; expect_state "+0.1.7@tgos-nvidia:stable | *0.1.6@tgos:stable" "the switch is loaded although root's own policy refuses every image"
    ;;
pending)  # local changes that are loaded for the next start (rpm-ostree install before the restart) are named too (PENDING-CHANGES of the third review; R5M-08)
    tags D7 N7; dep D6 tgos:stable; boot 0; upgrade
    o=$(dirs | head -1).origin; stop_daemon; printf '\n[packages]\nrequested=vlc;\n' >> "$o"
    expect_state "+0.1.7@tgos:stable(+packages) | *0.1.6@tgos:stable" "the state: the loaded version has a package of its own"
    recipe yn hold; expect_out "local changes made with rpm-ostree: vlc" "the package of the loaded version is named"; expect_line "Nothing changed." "no changes nothing"
    expect_rc 0 "the answer no"; expect_state "+0.1.7@tgos:stable(+packages) | *0.1.6@tgos:stable" "nothing changed"
    ;;
local2)  # more kinds of local changes, and the answer yes (R5M-08)
    tags D6 N6; dep D6 tgos:stable; boot 0
    o=$(dirs | head -1).origin; stop_daemon
    printf '\n[packages]\nrequested=vlc;\nrequested-local=%064d:tool-1.0-1.fc45.x86_64;\n\n[overrides]\nreplace-local=%064d:mesa-filesystem-25.0-1.fc45.x86_64;\n\n[rpmostree]\ninitramfs-etc=/etc/crypttab;\n' 1 2 >> "$o"
    json_keys
    rpm-ostree status --json | jq -c '.deployments[0] | with_entries(select(.key | test("requested|initramfs")))' | sed 's/^/    /'
    recipe n nvidia; expect_out "tool-1\.0-1\.fc45\.x86_64" "a package from a local file is named"; expect_out "replaced: mesa-filesystem" "a replacement from a local file is named"
    expect_out "initramfs files" "files for the initramfs are named"; expect_no_out '\["' "no raw JSON in the question"
    recipe y nvidia; expect_rc 0 "the answer yes"; expect_line "Continue? [y/N] y" "the question about local changes; the answer"
    expect_state "+0.1.6@tgos-nvidia:stable | *0.1.6@tgos:stable(+packages)" "with yes, the switch is loaded"
    ;;
back)  # the project takes a bad version back: "stable" moves from 0.1.8 back to 0.1.7, and a PC that runs 0.1.8 follows (DEVELOPMENT.md E-055 (c), with this harness's images)
    tags D8 N8; dep D8 tgos:stable; boot 0
    expect_state "*0.1.8@tgos:stable" "the PC runs 0.1.8"
    say "0.1.8 is bad: the project moves stable back to 0.1.7"; tags D7 N7; upgrade
    expect_state "+0.1.7@tgos:stable | *0.1.8@tgos:stable" "the daily updater (bootc upgrade) loads the older 0.1.7"
    restart; expect_state "*0.1.7@tgos:stable | 0.1.8@tgos:stable" "after the restart the PC runs 0.1.7"
    expect_upgrade "No update available\." "and the updater then finds nothing"
    ;;
*) echo "unknown scenario $SC"; exit 2 ;;
esac
say "end of $SC"
echo "--- rpm-ostreed log (tail):"; tail -3 "$W/rpm-ostreed.log" 2>/dev/null | sed 's/^/    /'
