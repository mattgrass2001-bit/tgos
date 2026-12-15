#!/usr/bin/bash
# What the real bootc, ostree and rpm-ostree of TGOS 0.1.7 make of the boot entry when the new version's /usr/lib/bootc/kargs.d has one file more or less (VIRTUAL: a container).
# The way of lab/helper-harness.sh, without its daemon and its recipe. /x/plymouth.toml is the file of Bazzite 45.20261207; the list of TGOS's words is the one of the image.
#   podman run --rm -i --network=none --memory=300m --cap-add=SYS_ADMIN --tmpfs /sysroot --tmpfs /boot --tmpfs /var/tmp -v FILE:/x/plymouth.toml:ro localhost/tgos:0.1.7 bash -s FLOW LINE < this
# FLOW: the images one after the other, for example A,K,L: A is installed, K and L come as updates (upgrade); B> before a name: another address (switch).
#   A = TGOS 0.1.7   K = 0.1.8 that keeps Bazzite's file   R = 0.1.8 without it   L = a later version without it   B = Bazzite 45.20261207 itself
# LINE: iso (what Anaconda writes: "rhgb quiet" first) or disk (the qcow2 image: without these words)
set -u; exec 2>&1
FLOW=$1; LINE=$2
unset container
mount -t tmpfs -o size=16m,mode=755 tmpfs /run || { echo "cannot mount /run"; exit 1; }
mkdir -p /run/ostree; W=/var/tmp/w; mkdir -p $W/bin $W/reg; NS=ghcr.io/mattgrass2001-bit
printf '#!/usr/bin/bash\nexit 0\n' >$W/bin/systemctl; chmod 755 $W/bin/systemctl; export PATH=$W/bin:$PATH HOME=/root
TGOS=/usr/lib/bootc/kargs.d/10-tgos-protected.toml
mapfile -t WORDS < <(sed -nE 's/^ *"([^"]+)",?$/\1/p' $TGOS)
ostree init --repo=$W/build --mode=archive >/dev/null
mk() {  # mk NAME VERSION FILE...: an image with these files in kargs.d
  local d=$W/tree-$1 n=$1 v=$2 f; shift 2
  mkdir -p $d/usr/lib/modules/6.0.0-fake $d/usr/etc $d/usr/bin $d/usr/lib/bootc/kargs.d
  echo "fake kernel $n" >$d/usr/lib/modules/6.0.0-fake/vmlinuz; echo "fake initramfs $n" >$d/usr/lib/modules/6.0.0-fake/initramfs.img
  printf 'NAME=fake\nID=fake\nVERSION_ID=%s\n' "$v" >$d/usr/lib/os-release; ln -s ../lib/os-release $d/usr/etc/os-release
  for f in "$@"; do cp "$f" "$d/usr/lib/bootc/kargs.d/10-$(basename "$f" | sed 's/^10-//')"; done
  ostree commit --repo=$W/build --branch=$n --tree=dir=$d --owner-uid=0 --owner-gid=0 --add-metadata-string=version="$v" >/dev/null &&
    ostree container encapsulate --repo=$W/build -l ostree.bootable=1 -l containers.bootc=1 -l version="$v" -l org.opencontainers.image.version="$v" $n oci:$W/reg/oci-$n >/dev/null || { echo "image $n failed"; exit 1; }
}
mk A 45.20261125-tgos.0.1.7 $TGOS; mk K 45.20261207-tgos.0.1.8 $TGOS /x/plymouth.toml; mk R 45.20261207-tgos.0.1.8 $TGOS; mk L 45.20261220-tgos.0.1.9 $TGOS; mk B 45.20261207 /x/plymouth.toml
serve() { printf '{"mattgrass2001-bit/tgos:stable":"oci-%s","mattgrass2001-bit/other:stable":"oci-%s"}\n' "$1" "$1" >$W/reg/tags.json; }
cat >$W/registry.py <<'PY'
import http.server, json, os, re, sys
ROOT = sys.argv[1]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def blob(self, digest):
        algo, hexd = digest.split(":", 1)
        for d in os.listdir(ROOT):
            p = os.path.join(ROOT, d, "blobs", algo, hexd)
            if d.startswith("oci-") and os.path.exists(p):
                return open(p, "rb").read()
    def do_GET(self):
        code, body, ctype, extra = 404, b'{"errors":[{"code":"MANIFEST_UNKNOWN","message":"manifest unknown"}]}', "application/json", {}
        m = re.match(r"^/v2/(.+)/(manifests|blobs)/([^/?]+)", self.path)
        if self.path.rstrip("/") == "/v2":
            code, body = 200, b"{}"
        elif m:
            name, kind, ref = m.groups()
            if kind == "manifests" and not ref.startswith("sha256:"):
                layout = json.load(open(os.path.join(ROOT, "tags.json"))).get(name + ":" + ref)
                ref = json.load(open(os.path.join(ROOT, layout, "index.json")))["manifests"][0]["digest"] if layout else "sha256:0"
            data = self.blob(ref)
            if data is not None:
                code, body, extra = 200, data, {"Docker-Content-Digest": ref}
                ctype = json.loads(data).get("mediaType", "application/vnd.oci.image.manifest.v1+json") if kind == "manifests" else "application/octet-stream"
        self.send_response(code)
        for k, v in {"Content-Type": ctype, "Content-Length": str(len(body)), "Docker-Distribution-API-Version": "registry/2.0", **extra}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
    do_HEAD = do_GET
http.server.ThreadingHTTPServer(("127.0.0.1", 5000), H).serve_forever()
PY
python3 -I $W/registry.py $W/reg >$W/registry.out 2>&1 &
mkdir -p /etc/containers/registries.conf.d
printf '[[registry]]\nprefix = "%s"\nlocation = "127.0.0.1:5000/mattgrass2001-bit"\ninsecure = true\n' $NS >/etc/containers/registries.conf.d/99-test.conf
jq --arg n $NS '.transports.docker[$n] = [{"type": "insecureAcceptAnything"}]' /etc/containers/policy.json >$W/policy.json && cp $W/policy.json /etc/containers/policy.json
mkdir -p /sysroot/ostree/deploy; ostree init --repo=/sysroot/ostree/repo --mode=bare >/dev/null
ostree admin stateroot-init --sysroot=/ default >/dev/null 2>&1 || ostree admin os-init --sysroot=/ default >/dev/null
options() { local f; f=$(ls /boot/loader/entries/*.conf | sort -V | tail -1); sed -n 's/^options //p' "$f"; }      # the newest entry starts next
start() {  # the first entry runs
  local dir; dir=$(ostree admin status --sysroot=/ | sed -nE "s|^[* ] *default ([0-9a-f]{64}\.[0-9]+).*|/ostree/deploy/default/deploy/\1|p" | head -1)
  rm -f /run/ostree-booted; python3 -I - "$dir" <<'PY'
import os, sys
import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib
st = os.stat(sys.argv[1])
v = GLib.Variant("a{sv}", {"backing-root-device-inode": GLib.Variant("(tt)", (st.st_dev, st.st_ino))})
open("/run/ostree-booted", "wb").write(v.get_data_as_bytes().get_data())
PY
}
tell() {  # tell WHAT: the line of the next start without ostree's own words, and how often each word stands in it
  local o n=0 w; o=$(options | tr ' ' '\n' | grep -v '^ostree=' | tr '\n' ' ')
  for w in "${WORDS[@]}"; do grep -qxF -- "$w" <(tr ' ' '\n' <<<"$o") && n=$((n + 1)); done
  echo "$1"; echo "   line: $o"
  echo "   quiet: $(tr ' ' '\n' <<<"$o" | grep -cx quiet)x  rhgb: $(tr ' ' '\n' <<<"$o" | grep -cx rhgb)x  words of TGOS: $n of ${#WORDS[@]}  other words more than once: $(tr ' ' '\n' <<<"$o" | grep . | grep -vxE 'quiet|rhgb' | sort | uniq -d | tr '\n' ' ')"
}
IFS=, read -ra steps <<<"$FLOW"; first=${steps[0]}
echo "##### flow $FLOW, first line like $LINE; $(rpm -q bootc ostree | tr '\n' ' ')"
ostree container image deploy --sysroot / --stateroot default --imgref ostree-unverified-image:oci:$W/reg/oci-$first --target-imgref ostree-image-signed:docker://$NS/tgos:stable >$W/dep.out 2>&1 || { tail -5 $W/dep.out; exit 1; }
[[ $LINE == iso ]] && base=(rhgb quiet root=UUID=0123 rootflags=subvol=root rw) || base=(root=UUID=0123 rootflags=subvol=root rw)
[[ $first == B ]] || base+=("${WORDS[@]}")
ostree admin instutil set-kargs --sysroot=/ "${base[@]}" || exit 1
start; tell "installed: $first"
for s in "${steps[@]:1}"; do
  how=upgrade; [[ $s == ">"* ]] && { how=switch; s=${s#>}; }
  serve "$s"
  if [[ $how == upgrade ]]; then bootc upgrade >$W/up.out 2>&1; rc=$?; else bootc switch $NS/other:stable >$W/up.out 2>&1; rc=$?; fi
  [[ $rc == 0 ]] || { echo "bootc $how failed ($rc):"; tail -5 $W/up.out; exit 1; }
  ostree admin finalize-staged --sysroot=/ >$W/fin.out 2>&1 || { echo "finalize failed"; tail -3 $W/fin.out; exit 1; }
  rm -f /run/ostree/staged-deployment
  start; tell "after bootc $how to $s"
done
echo "##### end"
