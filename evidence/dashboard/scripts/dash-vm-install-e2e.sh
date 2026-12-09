#!/usr/bin/env bash
# End-to-end test of the dashboard packaging on the dashboard agent's own VM (dash-fc45, VIRTUAL platform):
# deploy tgos (incl. tgos.dashboard), run packaging/dashboard/install.sh DESTDIR=/, then exercise the real units:
# tgos-status.service (root, hardened) -> /run/tgos/status.json; tgos-attest.service -> lab verifier.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
VM=dash-fc45
ssh_() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "===== $* ====="; }
step "deploy tgos (src/tgos incl. dashboard) to $VM"
"$REPO/lab/deploy-tgos.sh" "$VM" 2>&1 | tail -2
step "install packaging/dashboard with install.sh (DESTDIR=/)"
tar -C "$REPO/packaging" -cf - dashboard | ssh_ 'rm -rf /tmp/pkg && mkdir -p /tmp/pkg && tar -C /tmp/pkg -xf -'
ssh_ 'sudo env TGOS_PYTHONPATH=/usr/local/lib/tgos/src TGOS_BIN=/usr/local/bin/tgos bash /tmp/pkg/dashboard/install.sh /'
ssh_ 'sudo systemctl daemon-reload && sudo systemd-tmpfiles --create /usr/lib/tmpfiles.d/tgos-dashboard.conf && sudo systemctl restart polkit && ls -l /usr/libexec/tgos/ /usr/lib/systemd/system/tgos-*.service /usr/lib/systemd/system/multi-user.target.wants/tgos-status.service /usr/share/polkit-1/actions/org.tgos.dashboard.policy && sudo ls -l /usr/share/polkit-1/rules.d/50-tgos-dashboard.rules'
step "systemd-analyze verify"
ssh_ 'sudo systemd-analyze verify /usr/lib/systemd/system/tgos-status.service /usr/lib/systemd/system/tgos-attest.service; echo "verify exit=$?"'
step "polkit sees the action (pkaction) and loaded the rule without errors"
ssh_ 'pkaction --action-id org.tgos.dashboard.run-tgos --verbose; sudo journalctl -u polkit -b --no-pager | grep -iE "tgos|error|loading rules" | tail -5'
step "kernel command line of this boot"
ssh_ 'cat /proc/cmdline'
step "tgos-status.service (root, hardened) -> /run/tgos/status.json"
ssh_ 'sudo rm -f /run/tgos/status.json; sudo systemctl start tgos-status.service; echo "start exit=$?"; systemctl show -p Result,ExecMainStatus tgos-status.service; ls -l /run/tgos/; sudo journalctl -u tgos-status.service -b --no-pager -n 3 -o cat'
step "hardening does not change results: unit snapshot vs unhardened sudo tgos status --json"
ssh_ 'sudo tgos status --json > /tmp/direct.json; python3 - <<PY
import json
a = json.load(open("/run/tgos/status.json")); b = json.load(open("/tmp/direct.json"))
meta = a.pop("meta")
print("meta:", json.dumps({k: meta[k] for k in ("format","generated_at","euid","status_exit_code","boot_id","boot_time","tpm_clock","tpm_clock_error","kernel_release","os","virtualization","error")}))
print("identical checks/verdict/last_attestation:", a == b)
if a != b:
    for x, y in zip(a["checks"], b["checks"]):
        if x != y: print("DIFF", x["id"], x["detail"], "|", y["detail"])
PY'
step "systemd-analyze security (exposure)"
ssh_ 'sudo systemd-analyze security tgos-status.service --no-pager | tail -1; sudo systemd-analyze security tgos-attest.service --no-pager | tail -1'
step "attestation configuration + tgos-attest.service"
KEY="$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')"
ssh_ "sudo mkdir -p /etc/tgos && printf 'VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY=%s\n' '$KEY' | sudo tee /etc/tgos/attestation.conf"
ssh_ 'sudo systemctl start tgos-attest.service; echo "start exit=$?"; cat /run/tgos/attest-last.json; sudo journalctl -u tgos-attest.service -b --no-pager -n 2 -o cat; python3 - <<PY
import json
s = json.load(open("/run/tgos/status.json"))
a = s["last_attestation"]["result"]
print("snapshot last_attestation:", a["verdicts"]["eac_linux_v2_platform_requirements"]["state"], "mode", a["boot"]["mode"],
      "quote reset_count", a["quote"]["clock"]["reset_count"], "| current TPM reset_count", s["meta"]["tpm_clock"])
PY'
step "unprivileged SSH (remote, not an active local session) may NOT start the unit without authentication"
ssh_ 'systemctl start --no-ask-password tgos-status.service; echo "exit=$?"; loginctl show-session $XDG_SESSION_ID -p Remote -p Active -p Seat 2>/dev/null'
step "dashboard view-model as the unprivileged user, from the real snapshot (--dump-model, no GTK)"
ssh_ 'tgos-dashboard --dump-model > /tmp/model.json; echo "exit=$?"; python3 - <<PY
import json
m = json.load(open("/tmp/model.json"))
print("source:", m["source"]["kind"], m["source"]["generated_at_text"], "stale:", m["source"]["stale"])
print("verdict:", m["verdict"]["label"], "| mode:", m["mode"]["label"])
a = m["attestation"]
print("attestation:", a["headline"], "| signature:", a["signature_text"], "| pinned:", a["key_pinned"], "| same_boot:", a["same_boot"], "|", a["freshness_text"])
print("actions:", [(x["id"], x["enabled"], " ".join(x["command"])) for x in m["actions"]])
PY'
ssh_ 'sudo cat /run/tgos/status.json' > "$REPO/tests/fixtures/snapshot-dash-fc45-protected.json"
echo "saved real helper snapshot -> tests/fixtures/snapshot-dash-fc45-protected.json ($(wc -c < "$REPO/tests/fixtures/snapshot-dash-fc45-protected.json") bytes)"
