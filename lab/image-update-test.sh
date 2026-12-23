#!/usr/bin/env bash
# M5 update test on VM tgos-dev (VIRTUAL lab): signed image update, refusal of unsigned and foreign-signed images,
# rollback and roll-forward, with Protected Gaming Mode and attestation checked after every reboot.
#
#   lab/image-update-test.sh registry      local registry (podman, registry:2) on the lab host, reachable from the lab
#                                          as registry.tgos.lab:5000 and from guests as 10.0.2.2:5000 (same name)
#   lab/image-update-test.sh publish SRC   publish SRC (e.g. localhost/tgos:dev2) three ways:
#                                            tgos:<version>       signed with the lab update key (sigstore)
#                                            tgos:unsigned        no signature
#                                            tgos:foreign         signed with a second, untrusted key
#   lab/image-update-test.sh guest-trust   configure tgos-dev to require the lab update key for registry.tgos.lab:5000/tgos
#                                          (/etc/containers policy + registries.d + hosts entry)
#   lab/image-update-test.sh negative      bootc switch to :unsigned and :foreign must be REFUSED
#   lab/image-update-test.sh update VER    bootc switch to the signed tag, reboot, verify (version, protected parameters,
#                                          General entries regenerated, status + attestation)
#   lab/image-update-test.sh rollback      bootc rollback, reboot, verify; then roll forward again and verify
#   lab/image-update-test.sh fallback VER  an update that does not come up: a lab-only health check fails on VER, and the system must
#                                          return to the version it has now by itself (greenboot, which Bazzite ships and enables)
#
# The lab update key is a LAB key for this test only. It is not a boot-chain key (Secure Boot is untouched) and it is
# not baked into any image. A published TGOS would sign its images with its own key, shipped together with this
# policy entry in the image's /etc (as Bazzite does for ghcr.io/ublue-os).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman skopeo curl python3

VM="${VM:-tgos-dev}"   # the VM under test (tgos-iso for the ISO-installed system)
REG=registry.tgos.lab:5000
KEYS="$LAB_KEYS/image-signing"
EV="${EV:-$REPO/evidence/M5}"   # attestations of this run (lab/release-test.sh: one folder per version)
mkdir -p "$EV" "$KEYS"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }

wait_ssh() {
  local t0=$SECONDS
  while (( SECONDS - t0 < $1 )); do gssh true >/dev/null 2>&1 && { echo "ssh up after $((SECONDS - t0))s"; return 0; }; sleep 3; done
  echo "ssh did not come up within $1s"; tail -40 "$(vm_dir "$VM")/logs/serial.log" 2>/dev/null; return 1
}
reboot_wait() {   # reboot; done = ssh answers with a NEW boot_id and systemd has finished the boot. The boot splash
  # (plymouthd, started before the CAP_SYS_RAWIO drop) must have quit: PM-2 counts processes that still hold it.
  local bid0 bid t0=$SECONDS
  bid0=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null || true)
  [[ -n "$bid0" ]] || { echo "the VM is not reachable before the reboot"; return 1; }
  gssh "sudo systemctl reboot" >/dev/null 2>&1 || true
  while :; do
    bid=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null || true)
    [[ -n "$bid" && "$bid" != "$bid0" ]] && break
    (( SECONDS - t0 < 600 )) || { echo "no new boot within 600s"; tail -40 "$(vm_dir "$VM")/logs/serial.log" 2>/dev/null; return 1; }
    sleep 3
  done
  echo "ssh up in the new boot after $((SECONDS - t0))s; system state: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
}

verify() {  # verify LABEL : what is booted, is it protected, are General entries there, does attestation hold
  local tag=$1 key flag
  gssh 'set +e
    echo "--- bootc status"; sudo bootc status --format=json | python3 -c "import json,sys; d=json.load(sys.stdin)[\"status\"]
for k in (\"booted\",\"staged\",\"rollback\"):
    e=d.get(k) or {}; i=(e.get(\"image\") or {})
    print(f\"{k:9}\", (i.get(\"image\") or {}).get(\"image\"), i.get(\"version\"), (i.get(\"imageDigest\") or \"\")[:19])"
    echo "--- os-release: $(grep -E "^(VERSION|IMAGE_VERSION|BUILD_ID)=" /etc/os-release | tr "\n" " ")"
    echo "--- /proc/cmdline: $(cat /proc/cmdline)"
    echo "--- lockdown $(cat /sys/kernel/security/lockdown) kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled) iommu types: $(cat /sys/kernel/iommu_groups/*/type | sort | uniq -c | tr "\n" " ")"
    echo "--- tgos mode status"; tgos mode status
    echo "--- General entries (custom.cfg)"; sudo grep -E "^menuentry|tgos.mode" /boot/grub2/custom.cfg 2>/dev/null | sed "s/ --id.*//" | cut -c1-160
    echo "--- TGOS ujust recipes"; ujust --summary 2>/dev/null | tr " " "\n" | grep -E "^(tgos-|install-epic|install-eac)" || echo "(none)"
    echo "--- update rule: $(sudo python3 -I -c "import json, os
r = \"/usr/share/tgos/update-rules.json\"
if not os.path.exists(r):
    print(\"none in this version\")
else:
    want, have = json.load(open(r)), json.load(open(\"/etc/containers/policy.json\"))[\"transports\"][\"docker\"]
    print(\"in force\" if all(have.get(k) == v for k, v in want.items()) else \"MISSING\")" 2>&1)"' 2>&1
  key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
  # plain http:// to 10.0.2.2 (QEMU user networking) must be allowed explicitly; only builds that know the flag get it
  flag=$(gssh "tgos attest --help 2>/dev/null | grep -q -e --allow-insecure-http" && echo --allow-insecure-http || true)
  gssh "sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $key $flag --json" > "$EV/update-$tag-attest.json" 2>&1 || true
  python3 - "$EV/update-$tag-attest.json" <<'EOF'
import json, sys
raw = open(sys.argv[1]).read()
try:
    d = json.loads(raw[raw.index("{"):])
except Exception as e:
    print("attestation output not parseable:", e, raw[-300:]); sys.exit(0)
r = d["result"]; v = r["verdicts"]
print("--- attestation:", v["eac_linux_v2_platform_requirements"]["state"], "| trust:", v["hardware_trust"],
      "| authenticated:", d.get("agent_check"), "| measured mode:", r["boot"]["mode"], "| seal:", r["boot"]["boot_seal"]["state"],
      "| key proof:", (r.get("attestation_key") or {}).get("proof", "none"), "| failing:", ",".join(v["eac_linux_v2_platform_requirements"].get("failing") or []) or "none")
for c in r["checks"]:
    if c["status"].lower() != "pass":
        print(f"    {c['id']:7} {c['status']:8} {c['detail'][:140]}")
EOF
}

case "${1:-}" in
  registry)
    step "local registry"
    grep -q 'registry.tgos.lab' /etc/hosts || echo '127.0.0.1 registry.tgos.lab' >> /etc/hosts
    mkdir -p "$LAB_ROOT/registry" /etc/containers/registries.conf.d /etc/containers/registries.d
    printf '[[registry]]\nlocation = "%s"\ninsecure = true\n' "$REG" > /etc/containers/registries.conf.d/50-tgos-lab.conf
    printf 'docker:\n  %s:\n    use-sigstore-attachments: true\n' "$REG" > /etc/containers/registries.d/tgos-lab.yaml
    podman container exists tgos-registry || podman run -d --name tgos-registry -p 127.0.0.1:5000:5000 \
      -v "$LAB_ROOT/registry:/var/lib/registry:Z" docker.io/library/registry:2
    podman start tgos-registry >/dev/null
    for _ in $(seq 20); do curl -fs "http://$REG/v2/" >/dev/null && break; sleep 0.5; done
    curl -fsS "http://$REG/v2/" && echo "registry up at http://$REG"
    for k in tgos-lab-updates foreign; do
      if [[ ! -f "$KEYS/$k.private" ]]; then
        (umask 077; head -c 32 /dev/urandom | base64 > "$KEYS/$k.pass")
        skopeo generate-sigstore-key --output-prefix "$KEYS/$k" --passphrase-file "$KEYS/$k.pass" >/dev/null
      fi
      echo "key $k: public $(sha256sum < "$KEYS/$k.pub" | cut -c1-16)…"
    done ;;
  publish)
    SRC="${2:?publish SRC}"
    VER=$(podman image inspect "$SRC" --format '{{ index .Labels "io.tgos.version" }}')
    step "publish $SRC (tgos $VER) to $REG"
    pub() { skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 "$@"; }
    # Signatures are attached per manifest DIGEST (sigstore tag sha256-<digest>.sig), not per tag. The negative variants
    # must therefore be different images, or they would carry the signed image's signature: a one-label rebuild gives
    # each its own config and manifest digest while sharing every layer.
    variant() {
      local ctx; ctx=$(mktemp -d)
      printf 'FROM %s\nLABEL io.tgos.lab.update-test-variant=%s\n' "$SRC" "$1" > "$ctx/Containerfile"
      podman build -q --network=none --pull=never -t "localhost/tgos-update-test:$1" "$ctx" >/dev/null &&
        echo "localhost/tgos-update-test:$1"
      rm -f "$ctx/Containerfile"; rmdir "$ctx"
    }
    digest() { skopeo inspect --tls-verify=false "docker://$REG/tgos:$1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Digest"])'; }
    t0=$SECONDS
    pub --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
       "containers-storage:$SRC" "docker://$REG/tgos:$VER" && echo "tgos:$VER signed with the lab update key ($((SECONDS - t0))s)"
    U=$(variant unsigned) || die "cannot build the unsigned variant"
    pub "containers-storage:$U" "docker://$REG/tgos:unsigned" && echo "tgos:unsigned pushed without a signature ($U)"
    F=$(variant foreign) || die "cannot build the foreign variant"
    pub --sign-by-sigstore-private-key "$KEYS/foreign.private" --sign-passphrase-file "$KEYS/foreign.pass" \
       "containers-storage:$F" "docker://$REG/tgos:foreign" && echo "tgos:foreign signed with the untrusted key ($F)"
    dv=$(digest "$VER"); du=$(digest unsigned); df=$(digest foreign)
    echo "--- digests: $VER $dv | unsigned $du | foreign $df"
    [[ "$dv" != "$du" && "$dv" != "$df" && "$du" != "$df" ]] || die "variants share a manifest digest: the negative test would be meaningless"
    echo "--- tags: $(curl -fs "http://$REG/v2/tgos/tags/list")" ;;
  guest-trust)
    step "trust configuration in $VM (what a published TGOS image would ship in /etc)"
    gssh "sudo install -d -m 0755 /etc/pki/containers /etc/containers/registries.d /etc/containers/registries.conf.d" &&
    gssh "sudo tee /etc/pki/containers/tgos-lab-updates.pub >/dev/null" < "$KEYS/tgos-lab-updates.pub" &&
    gssh "printf '10.0.2.2 registry.tgos.lab\n' | sudo tee -a /etc/hosts >/dev/null; \
          printf '[[registry]]\nlocation = \"$REG\"\ninsecure = true\n' | sudo tee /etc/containers/registries.conf.d/50-tgos-lab.conf >/dev/null; \
          printf 'docker:\n  $REG:\n    use-sigstore-attachments: true\n' | sudo tee /etc/containers/registries.d/tgos-lab.yaml >/dev/null"
    gssh "sudo python3 - <<'EOF'
import json
p = '/etc/containers/policy.json'
d = json.load(open(p))
d['transports']['docker']['$REG/tgos'] = [{'type': 'sigstoreSigned', 'keyPath': '/etc/pki/containers/tgos-lab-updates.pub',
                                          'signedIdentity': {'type': 'matchRepository'}}]
json.dump(d, open(p, 'w'), indent=4)
print('policy for $REG/tgos:', json.dumps(d['transports']['docker']['$REG/tgos']))
print('default:', d['default'], '| docker catch-all:', d['transports']['docker'].get(''))
EOF" ;;
  negative)
    for t in unsigned foreign; do
      step "bootc switch to $REG/tgos:$t (must be refused)"
      gssh "sudo bootc switch --enforce-container-sigpolicy $REG/tgos:$t 2>&1 | tail -4; echo rc=\${PIPESTATUS[0]}"
      gssh "sudo bootc status --format=json | python3 -c 'import json,sys; s=json.load(sys.stdin)[\"status\"]; print(\"staged after refusal:\", s.get(\"staged\"))'"
    done ;;
  update)
    VER="${2:?update VERSION}"
    step "before the update"; verify "before-$VER"
    step "bootc switch --enforce-container-sigpolicy $REG/tgos:$VER"
    gssh "sudo bootc switch --enforce-container-sigpolicy $REG/tgos:$VER 2>&1 | tail -6; echo rc=\${PIPESTATUS[0]}"
    gssh "sudo bootc status 2>&1 | head -20"
    step "reboot into the new deployment (default entry)"; reboot_wait
    verify "after-$VER" ;;
  rollback)
    step "bootc rollback (previous deployment becomes the default)"
    gssh "sudo bootc rollback 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}"
    reboot_wait; verify "rolled-back"
    step "roll forward again (bootc rollback swaps back)"
    gssh "sudo bootc rollback 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}"
    reboot_wait; verify "rolled-forward" ;;
  fallback)
    VER="${2:?fallback VERSION}"; CHK=/etc/greenboot/check/required.d/50-tgos-lab-fallback.sh; LOGF=/var/lib/tgos-lab-fallback.log
    step "fallback: before the update to $VER"; verify "fallback-before-$VER"
    echo "--- greenboot: $(gssh 'rpm -q greenboot; systemctl is-enabled greenboot-healthcheck.service greenboot-set-rollback-trigger.service; grep -E "^GREENBOOT_MAX" /etc/greenboot/greenboot.conf' 2>&1 | tr '\n' ' ')"
    # /etc is merged into the new deployment and /var is shared, so every start of either version leaves one line in the log.
    gssh "sudo tee $CHK >/dev/null && sudo chmod 0755 $CHK && sudo rm -f $LOGF" <<EOF
#!/usr/bin/bash
# LAB ONLY (lab/image-update-test.sh fallback): TGOS $VER never passes its health check.
. /etc/os-release
if [[ "\$IMAGE_VERSION" == *"-tgos.$VER" ]]; then r=fail; else r=pass; fi
echo "\$(date -u +%FT%TZ) \$IMAGE_VERSION \$r \$(cat /proc/sys/kernel/random/boot_id)" >>$LOGF
sync
[[ \$r == pass ]]
EOF
    step "fallback: bootc switch --enforce-container-sigpolicy $REG/tgos:$VER"
    gssh "sudo bootc switch --enforce-container-sigpolicy $REG/tgos:$VER 2>&1 | tail -4; echo rc=\${PIPESTATUS[0]}"
    step "fallback: one restart by hand, the rest is up to the system"
    gssh "sudo systemctl reboot" >/dev/null 2>&1 || true
    t0=$SECONDS
    until gssh "grep -q ' pass ' $LOGF" >/dev/null 2>&1; do
      (( SECONDS - t0 < 1500 )) || { echo "the previous version did not come back within 1500s"; tail -40 "$(vm_dir "$VM")/logs/serial.log" 2>/dev/null; break; }
      sleep 5
    done
    echo "after $((SECONDS - t0))s; system state: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
    echo "--- health check results of every start"; gssh "cat $LOGF" 2>&1
    echo "--- grubenv: $(gssh 'sudo grub2-editenv - list' 2>&1 | tr '\n' ' ')"
    echo "--- what greenboot said in the last starts"
    gssh 'for b in -4 -3 -2 -1 0; do echo "start $b: $(journalctl -q -b $b -u greenboot-healthcheck -u greenboot-set-rollback-trigger -o cat 2>/dev/null | grep -v "^$" | tail -6 | tr "\n" "|" | cut -c1-500)"; done' 2>&1
    step "fallback: the system that came back"; verify "fallback-after-$VER"
    gssh "sudo rm -f $CHK $LOGF" ;;
  *) sed -n '2,22p' "$0"; exit 2 ;;
esac
