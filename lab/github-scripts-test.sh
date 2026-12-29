#!/usr/bin/env bash
# The scripts that sign and publish on GitHub (.github/scripts/*-in-container.sh), run for real against a throw-away registry (VIRTUAL lab; GitHub is not involved).
#
#   lab/github-scripts-test.sh [--scripts DIR] [--out FILE] [--tools-root DIR]
#
#   --scripts DIR   the scripts to test (default: .github/scripts of this working tree)
#   --out FILE      evidence file (default: evidence/M4/VERSION/github-scripts.txt)
#   --tools-root D  the unpacked base (tools/unpack-base.py) in the place of the tools image, for a machine without the lab
#
# The unit tests give these scripts a stand-in for skopeo, and a stand-in cannot know what the real skopeo refuses: the first real run on GitHub signed the images and
# then failed in its own check ("Pushing signatures for OCI images is not supported", 2026-12-09). Here the scripts run as on GitHub, in a container of the pinned
# tools image with its real skopeo, against a registry of their own on 127.0.0.1:5077, with tiny test images and keys that are made for this test and deleted after it.
# Judged: the tested digest is signed under its version and accepted like a PC would accept it; a wrong key, a key that the version before does not know, an image
# that is not the tested one, and a private or missing package are refused; "stable" moves only after the checks; the developer step writes only to names ending in
# -dev. Since D-360 also: signatures that tools/update-keys.py made by hand are published without any key, and the key of the developer builds counts for nothing else. Since D-363:
# GitHub's first key signs along with a version that was signed by hand, for the PCs that know no other key, and nothing is published when that key is not there. A registry that gives errors: one that passes
# changes nothing, and after any other the step stops, blames no key and takes no signature away. Every "+++ ok" or "+++ FAILED" line is one judged fact.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman skopeo python3
SCRIPTS="$REPO/.github/scripts"; OUT=""; ROOT=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --scripts) SCRIPTS="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    --tools-root) ROOT=(--rootfs "${2:?}"); shift 2 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
OUT="${OUT:-$REPO/evidence/M4/$VER/github-scripts.txt}"
source "$REPO/lab/bases.sh"
TOOLS="$DESKTOP_BASE"
(( ${#ROOT[@]} )) || podman image exists "$TOOLS" || die "the tools image $TOOLS is not in the lab's storage (lab/image-build.sh loads it)"
REG=127.0.0.1:5077; NAME=tgos-ghtest-registry; OWNER=somebody; BETWEEN=127.0.0.1:5079; between=""
mkdir -p "$LAB_ROOT/build"; T=$(mktemp -d "$LAB_ROOT/build/ghtest.XXXXXX")
cleanup() { [[ -z "$between" ]] || kill "$between" 2>/dev/null || true; [[ -z "${PROXY:-}" ]] || kill "$PROXY" 2>/dev/null || true; podman rm -f -v "$NAME-behind" >/dev/null 2>&1 || true; podman rm -f -v "$NAME" >/dev/null 2>&1 || true; podman rmi -f localhost/ghtest:{a,b,c,d,d2,d3,d4,d5,d6,e,f,g,h,i,j} >/dev/null 2>&1 || true; rm -rf "$T"; }
trap cleanup EXIT
mkdir -p "$T/oci" "$T/ctx" "$(dirname "$OUT")"
printf '[[registry]]\nlocation = "%s"\ninsecure = true\n' "$REG" >"$T/registries.conf"
printf '[[registry]]\nprefix = "%s"\nlocation = "%s"\ninsecure = true\n' "$REG" "$BETWEEN" >"$T/errors.conf"     # the same registry, but what skopeo reads from it comes through between()
printf 'docker:\n  %s:\n    use-sigstore-attachments: true\n' "$BETWEEN" >"$T/errors.yaml"

ok() { echo "+++ ok: $*"; }
bad() { echo "+++ FAILED: $*"; }
inspect() { skopeo inspect --tls-verify=false --no-tags --format '{{.Digest}}' "docker://$REG/$OWNER/$1" 2>/dev/null || echo none; }
tags() { curl -fs "http://$REG/v2/$OWNER/$1/tags/list" | python3 -I -c 'import json, sys; print(" ".join(sorted(json.load(sys.stdin).get("tags") or [])))' 2>/dev/null || echo "(no such repository)"; }
key() {  # key NAME [SPACE]: a sigstore key pair made for this test; NAME.secret has the form of the GitHub secret (first line: passphrase, then the private key). SPACE stands around the passphrase
  echo "${2:-}$(head -c 24 /dev/urandom | base64)${2:-}" >"$T/$1.pass"
  skopeo generate-sigstore-key --output-prefix "$T/$1" --passphrase-file "$T/$1.pass" >/dev/null
  { cat "$T/$1.pass"; cat "$T/$1.private"; } >"$T/$1.secret"
}
# The registry with a fault: every request that fits REQUESTS (a pattern for "METHOD PATH") gets 503, as GitHub's registry answers on a bad day, and all others are answered. The same
# registry stands behind it, at the same address, because a signature names the address.
fault() {  # fault REQUESTS | fault over
  [[ -z "${PROXY:-}" ]] || { kill "$PROXY"; wait "$PROXY" 2>/dev/null || true; PROXY=""; podman rm -f "$NAME-behind" >/dev/null; }
  if [[ "$1" == over ]]; then podman start "$NAME" >/dev/null
  else
    podman stop -t 5 "$NAME" >/dev/null 2>&1; podman run -d --name "$NAME-behind" --volumes-from "$NAME" -p 127.0.0.1:5078:5000 docker.io/library/registry:2 >/dev/null
    python3 -I - "${REG#*:}" 127.0.0.1:5078 "$1" <<'EOF_PROXY' >/dev/null 2>&1 &
import http.client, http.server, re, sys
port, behind, refused = int(sys.argv[1]), sys.argv[2], re.compile(sys.argv[3])
class Fault(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        status, headers, data = 503, [], b""
        if not refused.search(f"{self.command} {self.path}"):
            there = http.client.HTTPConnection(behind)
            there.request(self.command, self.path, body, dict(self.headers))
            r = there.getresponse()
            status, headers, data = r.status, r.getheaders(), r.read()
        self.send_response(status)
        for name, value in headers:
            if name.lower() not in ("connection", "transfer-encoding", "content-length", "date", "server"):
                self.send_header(name, value)
        self.send_header("Content-Length", dict(headers).get("Content-Length", "0") if self.command == "HEAD" else str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    do_GET = do_HEAD = do_PUT = do_POST = do_PATCH = do_DELETE = answer
http.server.ThreadingHTTPServer(("127.0.0.1", port), Fault).serve_forever()
EOF_PROXY
    PROXY=$!
  fi
  for _ in {1..30}; do ! curl -fs "http://$REG/v2/" >/dev/null || return 0; sleep 1; done; die "the test registry did not come back"
}
pub() { local out="[" sep="" k; for k in "$@"; do out+="$sep\"$(base64 -w0 "$T/$k.pub")\""; sep=","; done; echo "$out]"; }
image() {  # image TAG VERSION: a tiny image with the label that the scripts read
  echo "test image $1" >"$T/ctx/f"
  printf 'FROM scratch\nLABEL io.tgos.version=%s\nCOPY f /f\n' "$2" | podman build -q --network=none -t "localhost/ghtest:$1" -f - "$T/ctx" >/dev/null
}
upload() { skopeo copy --quiet --dest-tls-verify=false "containers-storage:localhost/ghtest:$1" "docker://$REG/$OWNER/$2"; }
stable() { tools stable-in-container.sh BACK_FROM= ATTEMPT=1 "$@"; }          # a run that a person starts; a later BACK_FROM or ATTEMPT wins
tools() {  # tools SCRIPT [NAME=VALUE ...]: run SCRIPT as .github/scripts/common.sh's box() does on GitHub; the output goes to $T/out, the status to $rc
  local script="$1" e envs=(); shift
  for e in "$@"; do envs+=(-e "$e"); done
  rc=0
  podman run --rm --network=host "${envs[@]}" -e REGISTRY="$REG" -e OWNER="$OWNER" -e TOKEN=none -e SIGNING_KEY -e DEV_SIGNING_KEY \
    -v "${SIGNATURES:-/dev/null}:/signatures.json:ro" -v "$SCRIPTS/attach.py:/attach.py:ro" \
    -v "$SCRIPTS/registry.sh:/registry.sh:ro" -v "$SCRIPTS/$script:/run.sh:ro" -v "$T/oci:/oci" -v "${CONF:-$T/registries.conf}:/etc/containers/registries.conf.d/99-ghtest.conf:ro" -v "$T/errors.yaml:/etc/containers/registries.d/99-ghtest.yaml:ro" \
    --tmpfs /keys:mode=0700 --entrypoint bash "${ROOT[@]:-$TOOLS}" /run.sh >"$T/out" 2>&1 || rc=$?
  sed 's/^/    | /' "$T/out"
}
expect_rc() { if [[ $rc == "$1" ]]; then ok "$2 (status $rc)"; elif [[ $1 == fail && $rc != 0 ]]; then ok "$2 (status $rc)"; else bad "$2 (status $rc)"; fi; }
expect_out() { if grep -qE -- "$1" "$T/out"; then ok "$2"; else bad "$2 (the output has no '$1')"; fi; }
expect_not() { if grep -qE -- "$1" "$T/out"; then bad "$2 (the output has '$1')"; else ok "$2"; fi; }
expect_eq() { if [[ "$1" == "$2" ]]; then ok "$3"; else bad "$3 ('$1' is not '$2')"; fi; }
by_hand() {  # by_hand VERSION DIGEST-OF-TGOS DIGEST-OF-TGOS-NVIDIA KEY ...: signatures as tools/update-keys.py makes them, in $T/signatures.json
  python3 -I - "$REPO/tools/update-keys.py" "$REG/$OWNER" "$T" "$@" >"$T/signatures.json" <<'PY'
import base64, importlib.util, json, sys
sys.dont_write_bytecode = True
tool, namespace, t, version, d_tgos, d_nvidia, *keys = sys.argv[1:]
spec = importlib.util.spec_from_file_location("update_keys", tool)
uk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uk)
uk.NAMESPACE = namespace
read = lambda f: open(f"{t}/{f}", "rb").read()
opened = [uk.open_cosign(uk.COSIGN.search(read(k + ".private"))[1], read(k + ".pass").strip()) for k in keys]
doc = {"version": version, "images": {}, "leaves_behind": []}
for name, digest in (("tgos", d_tgos), ("tgos-nvidia", d_nvidia)):
    text = uk.signed_text(name, version, digest)
    doc["images"][name] = {"digest": digest, "signatures": [{"payload": base64.b64encode(text).decode(), "signature": uk.sign(k, text)} for k in opened]}
print(json.dumps(doc))
PY
}
between() {  # stands between skopeo and the registry, and passes on every question except the ones that errors() has named
  exec python3 -I - "${BETWEEN#*:}" "$REG" "$T/errors" <<'PY'
import http.client, http.server, re, sys
port, registry, errors = int(sys.argv[1]), sys.argv[2], sys.argv[3]
class Between(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        skip, times, status, what = open(errors).read().split()
        skip, times, hit = int(skip), int(times), re.search(what, self.path)
        if hit and (skip or times):
            with open(errors, "w") as f: print(max(skip - 1, 0), times if skip else times - 1, status, what, file=f)
            if not skip:
                self.send_response(int(status))
                return self.end_headers()
        c = http.client.HTTPConnection(registry)
        c.request("GET", self.path, headers={k: ", ".join(self.headers.get_all(k)) for k in self.headers.keys()})
        answer = c.getresponse()
        self.send_response(answer.status)
        for k, v in answer.getheaders():
            if k.lower() != "transfer-encoding": self.send_header(k, v)
        self.end_headers()
        self.wfile.write(answer.read())
http.server.ThreadingHTTPServer(("127.0.0.1", port), Between).serve_forever()
PY
}
errors() { echo "$*" >"$T/errors"; }     # errors SKIP TIMES STATUS PATTERN: of the questions whose address has PATTERN the first SKIP get their answer, the next TIMES the error STATUS, and the others their answer
came() { [[ "$(cat "$T/errors")" == "0 $1 "* ]] || bad "(the test itself) not all errors came: $(cat "$T/errors")"; }     # came LEFT: all of them were given, except LEFT
written() { podman logs "$NAME" 2>&1 | grep -oE "\"PUT /v2/$OWNER/$1/manifests/[^ ]+" | sed 's,.*/,,' | tr '\n' ' '; }     # written NAME: the names that were written there, in this order
last() { echo "${@: -1}"; }
signatures() { curl -fs -H "Accept: application/vnd.oci.image.manifest.v1+json" "http://$REG/v2/$OWNER/$1/manifests/${2/:/-}.sig" | python3 -I -c 'import json, sys; print(len(json.load(sys.stdin)["layers"]))' || echo none; }     # signatures NAME DIGEST: how many
pc_skopeo() { if (( ${#ROOT[@]} )); then podman run --rm --network=host -v "$T:$T" "${ROOT[@]}" skopeo "$@"; else skopeo "$@"; fi; }     # an old skopeo of this machine does not know the rules of a PC
as_pc() {  # as_pc KEYS NAME:TAG: load the image like a PC with these keys, with the rule of the image (a real skopeo, an anonymous read)
  printf '{"default":[{"type":"reject"}],"transports":{"docker":{"%s/%s":[{"type":"sigstoreSigned","keyDatas":%s,"signedIdentity":{"type":"matchRepository"}}]}}}' "$REG" "$OWNER" "$1" >"$T/pc-policy.json"
  mkdir -p "$T/rd"; printf 'docker:\n  %s/%s:\n    use-sigstore-attachments: true\n' "$REG" "$OWNER" >"$T/rd/t.yaml"
  rm -rf "$T/pc"; pc_skopeo --policy "$T/pc-policy.json" --registries.d "$T/rd" copy --quiet --src-tls-verify=false --src-no-creds "docker://$REG/$OWNER/$2" "dir:$T/pc" >"$T/pc.out" 2>&1
}

{
echo "# The signing and publishing scripts of ${SCRIPTS#"$REPO/"} with the real skopeo of the tools image, against a throw-away registry, $(date -Is)"
echo "# lab/github-scripts-test.sh; VIRTUAL lab, no GitHub; tools image $TOOLS"
podman run -d --name "$NAME" -p "$REG:5000" docker.io/library/registry:2 >/dev/null
for _ in $(seq 40); do curl -fs "http://$REG/v2/" >/dev/null && break; sleep 0.25; done
curl -fs "http://$REG/v2/" >/dev/null || die "the test registry did not start"
errors 0 0 503 nothing; between & between=$!
key main; key spare; key other; key new; key newspare; key dev; key spaces " "
image a 0.1.7; image b 0.1.7; image c 0.1.8
upload a tgos:build-77; upload b tgos-nvidia:build-77
DA=$(inspect tgos:build-77); DB=$(inspect tgos-nvidia:build-77)
NOW=$(pub main spare)

echo; echo "=================== sign: the first version (no version before it)"
export SIGNING_KEY; SIGNING_KEY=$(cat "$T/main.secret")
tools sign-in-container.sh RUN=77 VER=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "PCS=[[[\"0.1.7\"],$NOW]]"
expect_rc 0 "the signing step"
expect_eq "$(inspect tgos:0.1.7)" "$DA" "tgos:0.1.7 is the tested digest"; expect_eq "$(inspect tgos-nvidia:0.1.7)" "$DB" "tgos-nvidia:0.1.7 is the tested digest"
expect_out "tgos:0\.1\.7 is accepted by a PC with 0\.1\.7" "its own check accepts the signature"; expect_out "tgos-nvidia:0\.1\.7 is refused with another key" "and refuses another key, for both images"
expect_eq "$(tags tgos | tr ' ' '\n' | grep -c '\.sig$')" 1 "one signature is stored next to the image"
if as_pc "$NOW" tgos:0.1.7; then ok "a PC with the keys of this version loads tgos:0.1.7"; else bad "a PC with the keys of this version refuses tgos:0.1.7: $(tail -1 "$T/pc.out")"; fi
if as_pc "$(pub spare)" tgos:0.1.7; then bad "a PC that knows only the spare key accepts an image signed with the main key"; else ok "a PC that knows only the spare key refuses it: $(tail -1 "$T/pc.out" | cut -c1-90)"; fi
if as_pc "$NOW" tgos:build-77; then ok "(the unsigned upload has the same digest, so the same signature counts for it)"; else bad "the upload tag is refused although its digest is signed: $(tail -1 "$T/pc.out")"; fi
expect_eq "$(tags tgos | tr ' ' '\n' | grep -c '^stable$')" 0 "signing moved no stable"

echo; echo "=================== sign: with a version before it whose keys are the same"
tools sign-in-container.sh RUN=77 VER=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "PCS=[[[\"0.1.7\",\"0.1.6\"],$NOW]]"
expect_rc 0 "the signing step"; expect_out "is accepted by a PC with 0\.1\.7, 0\.1\.6" "it checks like a PC with the version before"

echo; echo "=================== sign: refusals"
tools sign-in-container.sh RUN=77 VER=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "PCS=[[[\"0.1.7\"],$NOW],[[\"0.1.6\"],$(pub other)]]"
expect_rc fail "a key that the version before does not know"; expect_out "refused by every PC that runs 0\.1\.6" "and it says why"
# (an image that nobody has signed yet: a digest that once got a valid signature keeps it, whatever is signed on top)
image d 0.1.9; upload d tgos:build-80; upload d tgos-nvidia:build-80; DD=$(inspect tgos:build-80)
SIGNING_KEY=$(cat "$T/other.secret")
tools sign-in-container.sh RUN=80 VER=0.1.9 "D_tgos=$DD" "D_nvidia=$DD" "PCS=[[[\"0.1.9\"],$NOW]]"
expect_rc fail "a secret that is none of the keys in the image"; expect_out "refused by every PC that runs 0\.1\.9" "and it says why"
if as_pc "$NOW" tgos:0.1.9; then bad "a PC accepts the image that was signed with the wrong key"; else ok "no PC accepts what the wrong key signed: $(tail -1 "$T/pc.out" | cut -c1-90)"; fi
SIGNING_KEY=$(cat "$T/main.secret")
tools sign-in-container.sh RUN=77 VER=0.1.8 "D_tgos=$DB" "D_nvidia=$DB" "PCS=[[[\"0.1.8\"],$NOW]]"
expect_rc fail "an upload that is not the tested digest"; expect_out "the uploaded image is not the tested one" "and it says why"
expect_eq "$(inspect tgos:0.1.8)" none "nothing was published as 0.1.8"

echo; echo "=================== stable: give 0.1.7 to all PCs"
KEYS=$(python3 -I -c 'import json, sys; print(json.dumps({"0.1.7": json.loads(sys.argv[1]), "0.1.8": json.loads(sys.argv[1])}))' "$NOW")
stable VERSION=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc 0 "the step that moves stable"
expect_eq "$(inspect tgos:stable)" "$DA" "tgos:stable is 0.1.7"; expect_eq "$(inspect tgos-nvidia:stable)" "$DB" "tgos-nvidia:stable is 0.1.7"
if as_pc "$NOW" tgos:stable; then ok "a PC loads tgos:stable"; else bad "a PC refuses tgos:stable: $(tail -1 "$T/pc.out")"; fi
stable VERSION=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc 0 "the same again, now that stable exists"; expect_out "0\.1\.7 -> 0\.1\.7 is possible" "it checks with the keys of the version that is on stable now"
stable VERSION=0.1.8 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc fail "a version that was never published"; expect_eq "$(inspect tgos:stable)" "$DA" "and stable stays where it was"
stable VERSION=0.1.7 "D_tgos=$DB" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc fail "a published version that is not the tested digest"; expect_out "is not the tested image" "and it says why"

echo; echo "=================== signatures made by hand: 0.9.0 ships new keys, and no key is on GitHub (D-360)"
export SIGNING_KEY=""; NEW=$(pub new newspare)
image e 0.9.0; upload e tgos:build-90; upload e tgos-nvidia:build-90; DE=$(inspect tgos:build-90); PCS="[[[\"0.9.0\"],$NEW],[[\"0.1.7\",\"0.1.6\"],$NOW]]"
SIGNATURES="$T/signatures.json"
by_hand 0.9.0 "$DE" "$DE" new
tools sign-in-container.sh RUN=90 VER=0.9.0 "D_tgos=$DE" "D_nvidia=$DE" "PCS=$PCS"
expect_rc fail "signed with the new key alone"; expect_out "refused by every PC that runs 0\.1\.7, 0\.1\.6" "and it says whom that would cut off"
expect_eq "$(inspect tgos:0.9.0) $(inspect tgos-nvidia:0.9.0)" "none none" "nothing was published as 0.9.0"
by_hand 0.9.0 "$DE" "$DE" new main
tools sign-in-container.sh RUN=90 VER=0.9.0 "D_tgos=$DE" "D_nvidia=$DE" "PCS=$PCS"
expect_rc 0 "signed with the new key and with the old one"; expect_out "tgos-nvidia:0\.9\.0 is accepted by a PC with 0\.1\.7, 0\.1\.6" "both images are accepted by every PC"
expect_eq "$(inspect tgos:0.9.0)" "$DE" "tgos:0.9.0 is the tested digest"
if as_pc "$NEW" tgos:0.9.0; then ok "a PC with 0.9.0 loads it"; else bad "a PC with 0.9.0 refuses it: $(tail -1 "$T/pc.out")"; fi
if as_pc "$NOW" tgos-nvidia:0.9.0; then ok "a PC with 0.1.7 loads it"; else bad "a PC with 0.1.7 refuses it: $(tail -1 "$T/pc.out")"; fi
tools sign-in-container.sh RUN=90 VER=0.9.0 "D_tgos=$DE" "D_nvidia=$DE" "PCS=$PCS"
expect_rc 0 "the same once more"; expect_out "tgos: 0 of 2 signatures added" "which adds nothing"
by_hand 0.9.0 "$DA" "$DE" new main
tools sign-in-container.sh RUN=90 VER=0.9.0 "D_tgos=$DE" "D_nvidia=$DE" "PCS=$PCS"
expect_rc fail "signatures for another digest than the tested one"; expect_out "sign again" "and it says why"
image f 0.9.1; upload f tgos:build-91; upload f tgos-nvidia:build-91; DF=$(inspect tgos:build-91)
by_hand 0.9.1 "$DF" "$DF" newspare main
tools sign-in-container.sh RUN=91 VER=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" "PCS=[[[\"0.9.1\",\"0.9.0\"],$NEW],[[\"0.1.7\"],$NOW]]"
expect_rc 0 "the new spare key signs, too"
leaves() { python3 -I -c 'import json, sys; f, *v = sys.argv[1:]; d = json.load(open(f)); d["leaves_behind"] = v; json.dump(d, open(f, "w"))' "$SIGNATURES" "$@"; }
image g 0.9.2; upload g tgos:build-92; upload g tgos-nvidia:build-92; DG=$(inspect tgos:build-92)
by_hand 0.9.2 "$DG" "$DG" main; leaves 0.9.2 0.9.1 0.9.0
tools sign-in-container.sh RUN=92 VER=0.9.2 "D_tgos=$DG" "D_nvidia=$DG" "PCS=[[[\"0.9.2\",\"0.9.1\",\"0.9.0\"],$NEW],[[\"0.1.7\"],$NOW]]"
expect_rc fail "a version whose own PCs would refuse it, also when its file says that this is on purpose"; expect_eq "$(inspect tgos:0.9.2)" none "nothing was published as 0.9.2"
image h 0.9.3; upload h tgos:build-93; upload h tgos-nvidia:build-93; DH=$(inspect tgos:build-93)
by_hand 0.9.3 "$DH" "$DH" new; leaves 0.1.7
tools sign-in-container.sh RUN=93 VER=0.9.3 "D_tgos=$DH" "D_nvidia=$DH" "PCS=[[[\"0.9.3\",\"0.9.0\"],$NEW],[[\"0.1.7\"],$NOW]]"
expect_rc 0 "a version that leaves the PCs with the old keys behind on purpose"; expect_out "::warning::tgos:0\.9\.3 is refused by every PC that runs 0\.1\.7, as its signatures file says on purpose" "and it warns"

echo; echo "=================== signed by hand with the new key, and GitHub's first key signs along (D-363)"
image i 0.9.4; upload i tgos:build-94; upload i tgos-nvidia:build-94; DI=$(inspect tgos:build-94); PCS="[[[\"0.9.4\",\"0.9.0\"],$NEW],[[\"0.1.7\",\"0.1.6\"],$NOW]]"
by_hand 0.9.4 "$DI" "$DI" new
SIGNING_KEY=$(cat "$T/other.secret") tools sign-in-container.sh RUN=94 VER=0.9.4 "D_tgos=$DI" "D_nvidia=$DI" "PCS=$PCS"
expect_rc fail "with a secret that is not the first key"; expect_out "refused by every PC that runs 0\.1\.7, 0\.1\.6" "and it says whom that would cut off"
expect_eq "$(inspect tgos:0.9.4) $(inspect tgos-nvidia:0.9.4)" "none none" "nothing was published as 0.9.4"
SIGNING_KEY="another passphrase"$'\n'"$(cat "$T/main.private")" tools sign-in-container.sh RUN=94 VER=0.9.4 "D_tgos=$DI" "D_nvidia=$DI" "PCS=$PCS"
expect_rc fail "with the first key and a passphrase that does not open it"
expect_out "nothing was signed with the secret TGOS_SIGNING_KEY .*Nothing was published under the number 0\.9\.4\. Do not replace that secret" "and it names the secret, so nobody looks for the fault on the stick"
expect_eq "$(inspect tgos:0.9.4) $(inspect tgos-nvidia:0.9.4)" "none none" "nothing was published as 0.9.4"
SIGNING_KEY=$(cat "$T/main.secret") tools sign-in-container.sh RUN=94 VER=0.9.4 "D_tgos=$DI" "D_nvidia=$DI" "PCS=$PCS"
expect_rc 0 "with the first key"; expect_out "tgos:0\.9\.4 is .*, signed by hand and with the key in the secret" "it says who signed"
expect_out "tgos-nvidia:0\.9\.4 is accepted by a PC with 0\.1\.7, 0\.1\.6" "both images are accepted by every PC"
expect_eq "$(inspect tgos:0.9.4)" "$DI" "tgos:0.9.4 is the tested digest"
expect_eq "$(last $(written tgos)) $(last $(written tgos-nvidia))" "0.9.4 0.9.4" "the number came last: its copy did not write the list of signatures once more"
if as_pc "$NEW" tgos:0.9.4; then ok "a PC with 0.9.0 loads it"; else bad "a PC with 0.9.0 refuses it: $(tail -1 "$T/pc.out")"; fi
if as_pc "$NOW" tgos-nvidia:0.9.4; then ok "a PC with 0.1.7 loads it"; else bad "a PC with 0.1.7 refuses it: $(tail -1 "$T/pc.out")"; fi
if as_pc "$(pub newspare)" tgos:0.9.4; then bad "a key that signed nothing is enough"; else ok "a key that signed nothing is not enough: $(tail -1 "$T/pc.out" | cut -c1-90)"; fi
SIGNING_KEY=$(cat "$T/main.secret") tools sign-in-container.sh RUN=94 VER=0.9.4 "D_tgos=$DI" "D_nvidia=$DI" "PCS=$PCS"
expect_rc 0 "the same once more"; expect_out "tgos: 0 of 1 signatures added" "which adds nothing by hand"
by_hand 0.9.4 "$DI" "$DI" new; leaves 0.1.7 0.1.6; n=$(signatures tgos "$DI"); errors 0 1 403 'tgos/manifests/.*\.sig$'     # skopeo does not try again after a 403
CONF="$T/errors.conf" tools sign-in-container.sh RUN=94 VER=0.9.4 "D_tgos=$DI" "D_nvidia=$DI" "PCS=$PCS"
expect_rc fail "signed again without the first key, which is lost by then, and the registry gives an error at the question for the signatures that are there"; came 0
expect_out "StatusCode: 403" "it shows the error"; expect_out "Nothing was published under the number 0\.9\.4\. Start this job again" "and says what to do"
expect_eq "$(signatures tgos "$DI")" "$n" "all signatures are still there"
errors 0 1 503 'tgos/manifests/.*\.sig$'
CONF="$T/errors.conf" tools sign-in-container.sh RUN=94 VER=0.9.4 "D_tgos=$DI" "D_nvidia=$DI" "PCS=$PCS"
expect_rc 0 "the same with one error of the kind that passes"; came 0; expect_eq "$(signatures tgos "$DI")" "$((n + 1))" "the new signature came to the ones that are there"
if as_pc "$NOW" tgos:0.9.4; then ok "so a PC with 0.1.7 still loads it"; else bad "a PC with 0.1.7 refuses it: $(tail -1 "$T/pc.out")"; fi
image j 0.9.5; upload j tgos:build-95; upload j tgos-nvidia:build-95; DJ=$(inspect tgos:build-95); PCS="[[[\"0.9.5\",\"0.9.0\"],$NEW],[[\"0.1.7\",\"0.1.6\"],$NOW]]"
SIGNING_KEY=$(cat "$T/main.secret") tools sign-in-container.sh RUN=95 VER=0.9.5 "D_tgos=$DJ" "D_nvidia=$DJ" "PCS=$PCS"
expect_rc fail "signatures made by hand for another version"
SIGNATURES=/dev/null
SIGNING_KEY=$(cat "$T/main.secret") tools sign-in-container.sh RUN=95 VER=0.9.5 "D_tgos=$DJ" "D_nvidia=$DJ" "PCS=$PCS"
expect_rc fail "GitHub's first key alone, for a version with the new keys: whoever has only GitHub reaches no PC with the new keys"; expect_out "refused by every PC that runs 0\.9\.5, 0\.9\.0" "and it says why"
if as_pc "$NEW" tgos:0.9.5; then bad "a PC with the new keys accepts what only GitHub's first key signed"; else ok "a PC with the new keys refuses it: $(tail -1 "$T/pc.out" | cut -c1-90)"; fi
export SIGNING_KEY=""

echo; echo "=================== stable: over the change of keys, and back"
KEYS=$(python3 -I -c 'import json, sys; o, n = map(json.loads, sys.argv[1:]); print(json.dumps({"0.1.7": o, "0.9.0": n, "0.9.1": n, "0.9.3": n}))' "$NOW" "$NEW")
errors 4 1 403 '/tgos/manifests/0\.9\.0$'                 # the fifth look at 0.9.0 is the one for the PCs with older versions
CONF="$T/errors.conf" stable VERSION=0.9.0 "D_tgos=$DE" "D_nvidia=$DE" "KEYS=$KEYS"
expect_rc fail "from 0.1.7 to 0.9.0, and the registry gives an error at the check for the PCs with older versions"; came 0
expect_out "StatusCode: 403" "it shows the error"; expect_out "Start a new run with the same fields" "and says what to do"; expect_not "would refuse|leave-behind" "it does not say that a PC would refuse 0.9.0"
expect_eq "$(inspect tgos:stable)" "$DA" "tgos:stable is still 0.1.7"
errors 4 1 503 '/tgos/manifests/0\.9\.0$'; before="$(written tgos)/ $(written tgos-nvidia)"
CONF="$T/errors.conf" stable VERSION=0.9.0 "D_tgos=$DE" "D_nvidia=$DE" "KEYS=$KEYS"
expect_rc 0 "from 0.1.7 to 0.9.0, with one error of the kind that passes at the same place"; came 0; expect_eq "$(inspect tgos:stable)" "$DE" "tgos:stable is 0.9.0"
expect_eq "$(written tgos)/ $(written tgos-nvidia)" "${before/\/ /stable / }stable " "only the name was written, and no list of signatures"
if as_pc "$NOW" tgos:stable && as_pc "$NEW" tgos:stable; then ok "PCs with the old and with the new keys load tgos:stable"; else bad "a PC refuses tgos:stable: $(tail -1 "$T/pc.out")"; fi
stable VERSION=0.9.3 "D_tgos=$DH" "D_nvidia=$DH" "KEYS=$KEYS"
expect_rc fail "from 0.9.0 to a version that cuts PCs off, without a word about it in its signatures"; expect_out "PCs with 0\.1\.7 would refuse .*does not say that this is on purpose" "and it says whom"
expect_eq "$(inspect tgos:stable)" "$DE" "tgos:stable is still 0.9.0"
stable VERSION=0.9.3 "D_tgos=$DH" "D_nvidia=$DH" "KEYS=$KEYS" 'LEFT=["0.1.7"]'
expect_rc 0 "from 0.9.0 to the version that leaves PCs behind on purpose"; expect_out "::warning::PCs with 0\.1\.7 refuse tgos:0\.9\.3: as long as it is stable, they get no update" "and it names them once more"
stable VERSION=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" "KEYS=$KEYS"
expect_rc fail "from 0.9.3 to 0.9.1 without a word that this is meant (D-488)"; expect_out "gives 0\.9\.3, and 0\.9\.1 is an earlier version. Nothing was moved" "and it says so"
stable VERSION=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" "KEYS=$KEYS" BACK_FROM=0.9.3 ATTEMPT=2
expect_rc fail "the same, meant, but as a run from before that is started again"; expect_eq "$(inspect tgos:stable)" "$DH" "and stable stays where it was"
stable VERSION=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" BACK_FROM=0.9.3 "KEYS=$(python3 -I -c 'import json, sys; k = json.loads(sys.argv[1]); del k["0.9.3"]; print(json.dumps(k))' "$KEYS")"
expect_rc fail "a run on a commit whose list does not know the version that is stable now"; expect_out "does not know that version: the commit is older" "and it says so"
stable VERSION=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" "KEYS=$KEYS" BACK_FROM=0.9.3
expect_rc 0 "from 0.9.3 back to 0.9.1, on purpose"; expect_eq "$(inspect tgos-nvidia:stable)" "$DF" "tgos-nvidia:stable is 0.9.1"
if grep -q "they get no update" "$T/out"; then bad "a version that every PC takes is said to cut some off"; else ok "to 0.9.1, which every PC takes, without a warning of that kind"; fi
stable VERSION=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS" BACK_FROM=0.9.1
expect_rc 0 "back to 0.1.7, which stops a bad 0.9.0 from spreading"; expect_out "::warning::PCs with 0\.9\.1 trust other keys and refuse tgos:0\.1\.7" "and it says that PCs with 0.9.1 keep it"
expect_eq "$(inspect tgos:stable)" "$DA" "tgos:stable is 0.1.7 again"
skopeo copy --quiet --src-tls-verify=false --dest-tls-verify=false --preserve-digests "docker://$REG/$OWNER/tgos-nvidia:0.9.1" "docker://$REG/$OWNER/tgos-nvidia:stable"          # as if the registry had failed between the two copies
stable VERSION=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS" BACK_FROM=0.9.1 ATTEMPT=2
expect_rc 0 "a run that is started again finishes the move that it had begun"; expect_eq "$(inspect tgos-nvidia:stable)" "$DB" "tgos-nvidia:stable is 0.1.7, too"
fault '(GET|HEAD) /v2/somebody/tgos/manifests/stable$'
stable VERSION=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" "KEYS=$KEYS"
expect_rc fail "a registry that does not say what stable gives now"; expect_out "does not say what tgos:stable gives now: .*503" "and the run says so"
fault 'PUT /v2/somebody/tgos-nvidia/manifests/stable$'
expect_eq "$(inspect tgos:stable)" "$DA" "nothing was moved"
stable VERSION=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" "KEYS=$KEYS"
expect_rc fail "a registry that takes the name for the desktop edition and not the one for the NVIDIA edition"
expect_out "while tgos-nvidia:stable was moved. PCs with the desktop edition get 0\.9\.1, and PCs with the NVIDIA edition get 0\.1\.7\." "the run says what each edition gives now, though the copy failed"
fault over
expect_eq "$(inspect tgos:stable) $(inspect tgos-nvidia:stable)" "$DF $DB" "and that is so"
stable VERSION=0.9.1 "D_tgos=$DF" "D_nvidia=$DF" "KEYS=$KEYS" ATTEMPT=2
expect_rc 0 "the same run, started again, finishes the move"; expect_eq "$(inspect tgos-nvidia:stable)" "$DF" "tgos-nvidia:stable is 0.9.1, too"
stable VERSION=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS" BACK_FROM=0.9.1
expect_rc 0 "and back to 0.1.7 for what follows"
echo; echo "=================== stable: the first key is lost for good before any version had new ones (D-363)"
stable VERSION=0.9.3 "D_tgos=$DH" "D_nvidia=$DH" "KEYS=$KEYS"
expect_rc fail "from 0.1.7 to a version that only the new keys have signed"; expect_eq "$(inspect tgos:stable)" "$DA" "tgos:stable is still 0.1.7"
stable VERSION=0.9.3 "D_tgos=$DH" "D_nvidia=$DH" "KEYS=$KEYS" 'LEFT=["0.1.7"]'
expect_rc 0 "the same when its signatures leave 0.1.7 behind on purpose"; expect_out "::warning::PCs with 0\.1\.7 refuse tgos:0\.9\.3, as its signatures file says on purpose" "and it warns"
expect_eq "$(inspect tgos:stable) $(inspect tgos-nvidia:stable)" "$DH $DH" "both addresses of stable have the new version, so everybody else can go on"

if [[ -f "$SCRIPTS/dev-in-container.sh" ]]; then
  echo; echo "=================== dev: the developer build"
  upload c tgos-dev:build-78; upload c tgos-nvidia-dev:build-78
  DC=$(inspect tgos-dev:build-78); before="$(tags tgos) / $(tags tgos-nvidia)"
  SIGNING_KEY=$(cat "$T/main.secret")
  tools dev-in-container.sh RUN=78 COMMIT=g0123abc "KEYS_NOW=$NOW" "KEYS_FIRST=$NOW" ONLY_WAY=1
  expect_rc 0 "the developer step"
  expect_eq "$(inspect tgos-dev:latest)" "$DC" "tgos-dev:latest is the uploaded build"; expect_eq "$(inspect tgos-dev:g0123abc)" "$DC" "and so is tgos-dev:g0123abc"
  expect_eq "$(inspect tgos-nvidia-dev:latest)" "$DC" "tgos-nvidia-dev:latest too"
  expect_eq "$(tags tgos) / $(tags tgos-nvidia)" "$before" "nothing changed under the names of the tested versions"
  if as_pc "$NOW" tgos-dev:latest; then ok "a PC loads tgos-dev:latest"; else bad "a PC refuses tgos-dev:latest: $(tail -1 "$T/pc.out")"; fi
  # with its signature (registries.d makes skopeo copy the attachment too), so that only the name in the signature is wrong
  skopeo --registries.d "$T/rd" copy --quiet --src-tls-verify=false --dest-tls-verify=false --preserve-digests "docker://$REG/$OWNER/tgos-dev:latest" "docker://$REG/$OWNER/tgos:fake" >/dev/null 2>&1     || bad "the copy of the developer build to tgos:fake did not work"
  expect_eq "$(tags tgos | tr ' ' '
' | grep -c "^sha256-${DC#sha256:}\.sig$")" 1 "its signature was copied along"
  if as_pc "$NOW" tgos:fake; then bad "a developer build that is copied to the address of the tested versions is ACCEPTED there"
  else ok "a developer build copied to the address of the tested versions is refused there: $(tail -1 "$T/pc.out" | cut -c1-110)"; fi
  tools dev-in-container.sh RUN=79 COMMIT=g0123abc "KEYS_NOW=$NOW" "KEYS_FIRST=$NOW" ONLY_WAY=1
  expect_rc fail "a run whose upload is missing"

  echo; echo "=================== dev: with a key of their own (D-360)"
  image d2 0.9.0; upload d2 tgos-dev:build-92; upload d2 tgos-nvidia-dev:build-92; D2=$(inspect tgos-dev:build-92); DEVS=$(pub dev new newspare)
  export DEV_SIGNING_KEY; DEV_SIGNING_KEY=$(cat "$T/dev.secret")
  SIGNING_KEY="" tools dev-in-container.sh RUN=92 COMMIT=g0123abd "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=0
  expect_rc 0 "the developer step with the developer key alone, when a tested version has the new keys (before that dev.sh stops)"; expect_eq "$(inspect tgos-dev:latest)" "$D2" "tgos-dev:latest is the uploaded build"
  if as_pc "$DEVS" tgos-dev:latest; then ok "a PC with the rule for developer builds loads it"; else bad "a PC with the rule for developer builds refuses it: $(tail -1 "$T/pc.out")"; fi
  if as_pc "$NEW" tgos-dev:latest; then bad "the keys of the tested versions accept it, although only the developer key has signed it"; else ok "the keys of the tested versions do not accept it: $(tail -1 "$T/pc.out" | cut -c1-110)"; fi
  if as_pc "$NOW" tgos-dev:latest; then bad "a PC with the old keys accepts it"; else ok "a PC with the old keys does not, and has to take the tested version first"; fi
  image d3 0.9.0; upload d3 tgos-dev:build-93; upload d3 tgos-nvidia-dev:build-93
  tools dev-in-container.sh RUN=93 COMMIT=g0123abe "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=1
  expect_rc 0 "with both keys, as long as GitHub has both"; D3=$(inspect tgos-dev:g0123abe)
  if as_pc "$NOW" tgos-dev:latest && as_pc "$DEVS" tgos-dev:latest; then ok "PCs with the old keys and with the developer key load it"; else bad "a PC refuses it: $(tail -1 "$T/pc.out")"; fi
  if grep -q "::warning::" "$T/out"; then bad "it warns, although both keys are the right ones"; else ok "without a warning"; fi
  expect_eq "$(last $(written tgos-dev)) $(last $(written tgos-nvidia-dev))" "latest latest" "latest came last: its copy did not write the list of signatures once more"
  image d4 0.9.0; upload d4 tgos-dev:build-96; upload d4 tgos-nvidia-dev:build-96
  SIGNING_KEY=$(cat "$T/other.secret") tools dev-in-container.sh RUN=96 COMMIT=g0123abf "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=1
  expect_rc fail "with another key in the place of GitHub's first key, before a tested version has the new keys (D-363)"
  expect_out "The secret TGOS_SIGNING_KEY is not the key that PCs with 0\.1\.6 to 0\.1\.10 know.*tgos-dev:latest has not moved" "and it says why"
  expect_eq "$(inspect tgos-dev:latest) $(inspect tgos-nvidia-dev:latest)" "$D3 $D3" "both addresses stay with the build that both keys have signed"
  if as_pc "$NOW" tgos-dev:latest; then ok "so a PC with the old keys still has its way to the new ones"; else bad "a PC with the old keys refuses it: $(tail -1 "$T/pc.out")"; fi
  SIGNING_KEY="not a key" tools dev-in-container.sh RUN=96 COMMIT=g0123abf "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=1
  expect_rc fail "with some other text in its place"; expect_out "nothing was signed with the secret TGOS_SIGNING_KEY" "and it names the secret"
  SIGNING_KEY="not a key" tools dev-in-container.sh RUN=96 COMMIT=g0123abf "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=0
  expect_rc 0 "the same when a tested version has the new keys: nobody can put that key back, and the others need their builds"; expect_out "::warning::The secret TGOS_SIGNING_KEY is not the key that PCs with" "and it warns"
  SIGNING_KEY=$(cat "$T/other.secret") tools dev-in-container.sh RUN=96 COMMIT=g0123abf "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=0
  expect_rc 0 "with another key, when a tested version has the new keys"; expect_out "::warning::The secret TGOS_SIGNING_KEY is not the key that PCs with 0\.1\.6 to 0\.1\.10 know" "and it warns that the PCs with the old keys are cut off"
  if as_pc "$NOW" tgos-dev:latest; then bad "a PC with the old keys loads it, so the warning is wrong"; else ok "a PC with the old keys refuses it, as the warning says: $(tail -1 "$T/pc.out" | cut -c1-90)"; fi
  if as_pc "$NOW" tgos-dev:g0123abe; then ok "and loads the build that both keys have signed, by its own number"; else bad "a PC with the old keys refuses the build before: $(tail -1 "$T/pc.out")"; fi

  echo; echo "=================== dev: a registry that gives errors, and secrets that were pasted by hand"
  D4=$(inspect tgos-dev:latest); image d5 0.9.0; upload d5 tgos-dev:build-97; upload d5 tgos-nvidia-dev:build-97
  errors 2 99 503 'tgos-dev/manifests/g0123ac0$'                  # the third look at the build is the one for the PCs with the first keys
  CONF="$T/errors.conf" tools dev-in-container.sh RUN=97 COMMIT=g0123ac0 "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=0
  expect_rc fail "errors that do not pass at the check for the PCs with the first keys, also when a tested version has the new ones"; came 95
  expect_out "503 Service Unavailable" "it shows the error"; expect_out "Start this job again" "and says what to do"; expect_not "somebody replace|another key" "it does not say that somebody has replaced a secret"
  errors 3 1 403 'tgos-dev/manifests/.*\.sig$'                    # the fourth look at the signatures is the one with the key that did not sign
  CONF="$T/errors.conf" tools dev-in-container.sh RUN=97 COMMIT=g0123ac0 "KEYS_NOW=$DEVS" "KEYS_FIRST=$NOW" ONLY_WAY=1
  expect_rc fail "an error in the place of the signatures, at the check with the key that did not sign: skopeo says \"rejected\" then, too, but nothing was checked"; came 0; expect_out "Start this job again" "and it says what to do"
  expect_eq "$(inspect tgos-dev:latest) $(inspect tgos-nvidia-dev:latest)" "$D4 $D4" "both addresses stay with the build before"
  image d6 0.9.0; upload d6 tgos-dev:build-98; upload d6 tgos-nvidia-dev:build-98; D6=$(inspect tgos-dev:build-98); errors 2 1 503 'tgos-dev/manifests/g0123ac1$'
  DEV_SIGNING_KEY=$'\n  '"$(cat "$T/dev.pass")"$'  \n'"$(cat "$T/dev.private")" SIGNING_KEY=$(cat "$T/spaces.secret") CONF="$T/errors.conf" \
    tools dev-in-container.sh RUN=98 COMMIT=g0123ac1 "KEYS_NOW=$(pub dev)" "KEYS_FIRST=$(pub spaces)" ONLY_WAY=1
  expect_rc 0 "one error of the kind that passes, a developer key that was pasted with an empty line and spaces around its passphrase, and a first key whose passphrase begins and ends with a space"; came 0
  expect_not "::warning::" "without a warning"; expect_eq "$(inspect tgos-dev:latest) $(inspect tgos-nvidia-dev:latest)" "$D6 $D6" "both addresses have the new build"

  echo; echo "=================== dev.sh itself: when is a tested version with the new keys a way for the PCs with the first ones?"
  H="$T/host"; mkdir -p "$H"/{bin,data,lab,tools,.github,src/tgos,release/signatures,image/files/k}
  cp -r "$SCRIPTS" "$H/.github/scripts"; cp "$REPO/lab/bases.sh" "$H/lab/"; cp "$REPO/tools/tested-images.py" "$H/tools/"; cp "$T"/{new,newspare,dev}.pub "$H/image/files/k/"
  echo '__version__ = "0.9.1"' >"$H/src/tgos/__init__.py"; echo '{"keys": ["/k/new.pub", "/k/newspare.pub"], "dev": {"keys": ["/k/dev.pub"]}}' >"$H/data/update-source.json"
  printf '{"0.1.10": {"keys": %s}, "0.9.0": {"keys": %s}}' "$NOW" "$NEW" >"$H/release/tested-images.json"
  # in the place of sudo: it starts nothing, and notes what dev.sh gives to the container. tools() starts that, with this test's registry
  printf '#!/usr/bin/env bash\n[[ "$1" == --preserve-env=* ]] || exit 0\nfor a; do [[ "$a" != [A-Z]*=* ]] || echo "$a"; done >"%s"\n' "$T/given" >"$H/bin/sudo"
  printf '#!/usr/bin/env bash\n[[ "$1" == ls-remote ]] && printf "0123abf000000000000000000000000000000000\\trefs/heads/dev\\n"\n' >"$H/bin/git"; chmod +x "$H/bin/sudo" "$H/bin/git"       # GitHub's word for the newest commit of dev
  dev_sh() {  # dev.sh, and then the container with what it gives
    rc=0; PATH="$H/bin:$PATH" OWNER="$OWNER" TOKEN=none SHA=0123abf000000000000000000000000000000000 GITHUB_STEP_SUMMARY=/dev/null bash "$H/.github/scripts/dev.sh" >"$T/out" 2>&1 || rc=$?
    sed 's/^/    | /' "$T/out"; (( rc == 0 )) || return 0
    mapfile -t given <"$T/given"; tools dev-in-container.sh RUN=96 "${given[@]}"
  }
  SIGNING_KEY=$(cat "$T/other.secret") dev_sh
  expect_rc fail "0.9.0 was tested, but nobody has signed it, and another key is in the place of the first one"
  expect_out "tgos-dev:latest has not moved: it stays the build that those PCs can take, until a tested version" "it says that nothing else reaches those PCs"; expect_eq "$(inspect tgos-dev:latest)" "$D6" "tgos-dev:latest has not moved"
  echo '{}' >"$H/release/signatures/0.9.0.json"
  SIGNING_KEY=$(cat "$T/other.secret") dev_sh
  expect_rc 0 "the same when the signatures of 0.9.0 are there"; expect_out "::warning::The secret TGOS_SIGNING_KEY is not the key that PCs with" "and it warns"
  DEV_SIGNING_KEY=""
fi
} >"$OUT.new" 2>&1
okn=$(grep -c '^+++ ok' "$OUT.new" || true); failed=$(grep -c '^+++ FAILED' "$OUT.new" || true)
grep '^+++ FAILED' "$OUT.new" | cut -c1-300 || true
min=161; [[ -f "$SCRIPTS/dev-in-container.sh" ]] || min=116
if (( failed == 0 && okn >= min )); then echo "RESULT: PASS ($okn facts)" | tee -a "$OUT.new"; res=0; else echo "RESULT: FAIL ($failed facts failed, $okn passed, at least $min expected)" | tee -a "$OUT.new"; res=1; fi
mv "$OUT.new" "$OUT"
exit "$res"
