#!/usr/bin/env bash
# The first step of the workflow's jobs (.github/scripts/base-rule.sh) with podman 4.9 of Fedora 39, the version line of GitHub's machine (Ubuntu 24.04: podman 4.9.3).
# Runs in a container of localhost/base-podman49, in which "sudo" only runs the command.
set -uo pipefail
ok=0; bad=0
fact() { if [[ "$2" == "$3" ]]; then echo "  ok    $1: $2"; ok=$((ok + 1)); else echo "  WRONG $1: $2 (expected $3)"; bad=$((bad + 1)); fi; }
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) $(podman --version), $(grep -aoE 'containers/image/v5@?[^a-z]{0,3}v5\.[0-9.]+' /usr/bin/podman | sort | uniq -c | sort -rn | head -1)"
echo; echo "## 1. before the first step: this machine's own rule"; tr -d ' \n' </etc/containers/policy.json | cut -c1-160; echo
echo; echo "## 2. .github/scripts/base-rule.sh"
bash /repo/.github/scripts/base-rule.sh 2>&1 | sed 's/^/  | /'; fact "base-rule.sh returns" "${PIPESTATUS[0]}" 0
echo; echo "## 3. the rule that it left"; cat /etc/containers/policy.json | cut -c1-200; cat /etc/containers/registries.d/ublue-os.yaml
echo; echo "## 4. what podman 4.9 does with it (storage as in common.sh: --root on a real folder)"
pull() { podman --root /mnt/tgos/host pull --quiet "$1" 2>&1 | tail -1 | cut -c1-330; return "${PIPESTATUS[0]}"; }
SMALL=ghcr.io/ublue-os/config@sha256:b7464c991152399a40ff5ce8991b3456c3bc0622cdbe51ca247cac8671b103ca
out=$(pull "$SMALL"); rc=$?; echo "  | $out"; fact "a small image with Universal Blue's signature (ublue-os/config): podman pull returns" "$rc" 0
UNSIGNED=ghcr.io/ublue-os/bazzite@sha256:033605cd6bd9af0456fc1159f0ac7721e990d1c431c551dc4ee3c1d61c871a64
out=$(pull "$UNSIGNED"); rc=$?; echo "  | $out"; fact "an object of ublue-os/bazzite without a signature: podman pull returns" "$rc" 125
out=$(pull registry.fedoraproject.org/fedora:39); rc=$?; echo "  | $out"; fact "an image of somebody else: podman pull returns" "$rc" 125
echo; echo "## 5. the step must stop when podman does not read the rule (here: root has a rule of its own in its home that takes everything)"
mkdir -p ~/.config/containers; echo '{"default":[{"type":"insecureAcceptAnything"}]}' > ~/.config/containers/policy.json
sed "s|^TOOLS=.*|TOOLS=$SMALL|" /repo/.github/scripts/common.sh >/tmp/common.sh; sed 's|source .*common.sh"|source /tmp/common.sh|' /repo/.github/scripts/base-rule.sh >/tmp/base-rule.sh; sed -i 's|^REPO=.*|REPO=/repo|' /tmp/common.sh
bash /tmp/base-rule.sh 2>&1 | sed 's/^/  | /'; fact "base-rule.sh (with the small image as the tools) returns" "${PIPESTATUS[0]}" 1
echo; echo "facts: $ok ok, $bad wrong"; [[ $bad == 0 ]] && echo "RESULT: PASS" || echo "RESULT: FAIL"
