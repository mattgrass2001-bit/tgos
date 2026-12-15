# Second audit of 2026-12-15: the update path (U-1, U-2, U-3)

The auditor's report, as handed over by the project's coordinator, with only the paths of the proof tests changed to this
folder. **Read-only audit of `dev` at `eb8bf1e` (0.1.8, unreleased). Level: UNIT.** A cloud container, without a VM, a lab, a
polkitd or a TPM. The polkit rules were evaluated with node standing in for polkitd's JavaScript engine. What a real system
must show is named in each finding.

The auditor's tests are kept as they ran, in [proof-tests/updates/](proof-tests/updates/): `test_u1_rpm_ostree_polkit.py`
(evaluates the polkit rules with node, when it is installed), `test_u2_update_rule_encoding.py`,
`test_u3_update_rule_keys.py`, and [go/main.go](proof-tests/updates/go/main.go) with its output
[go-invalid-utf8.txt](proof-tests/updates/go-invalid-utf8.txt). Run them from the repository's root with
`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/second-audit/proof-tests/updates/`.
On `dev` `cf58885` (the base of the fix, which has the same files as `eb8bf1e` for these findings) three fail and one, the
control, passes ([output](fixes/proof-tests-on-old.txt)).

The fix and its record: [fixes/updates.md](fixes/updates.md).

## U-1, medium: a desktop program can change what the next start runs, without a password

The base's `/usr/share/polkit-1/rules.d/org.projectatomic.rpmostree1.rules` allows, without authentication, actions including
rollback, cleanup, install-uninstall-packages, upgrade and cancel (the repository's record of the image lists them:
[r1_actors_in_image.txt](../../fixes/round3/review/image/r1_actors_in_image.txt)). TGOS ships no override: its only rules file
is `packaging/dashboard/50-tgos-dashboard.rules`. Any process of the logged-in administrator (the installer's first account
is in `wheel`) can:

- `rpm-ostree rollback`: the previous, older signed TGOS becomes the next start. The remote verdict ignores the version
  (KI-29), so it still gets `met`.
- `rpm-ostree cleanup -p`: drops the update that uupd loaded. Done daily, the PC never gets a fix.
- `rpm-ostree install <pkg>`: layers packages, which moves the PC to the rpm-ostree update path, where the emergency brake
  stops at a base change (D-014).

Also, `rpm-ostree upgrade` outside uupd skips `tgos-update-kargs` (KI-08). That gives `not_met`, not a false `met`.

Suggested fix: ship `image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules`, which sorts before the base's file and
returns `polkit.Result.AUTH_ADMIN_KEEP` for rollback, cleanup, install-uninstall-packages and cancel. Consider the others in
the list too (deploy, rebase, override, bootconfig/kargs, finalize-deployment, install-local-packages, client-management,
repo-refresh, reload-daemon) and decide each with a reason.

Test: `test_u1_rpm_ostree_polkit.py`. It rebuilds the base's rule from the recorded list of actions, with the most
restrictive plausible conditions (active, local, `wheel`), because only the list is recorded.

## U-2, low: `tgos-update-rule` fails open on a policy file with one byte that is not UTF-8

`image/files/usr/libexec/tgos/tgos-update-rule`, lines 58-60: `read_text()` sits outside the `try`, so a
`UnicodeDecodeError` stops the program with a traceback; nothing is written or logged. The docstring says that a file that
cannot be read is left alone because nothing can be loaded with it. But Go's `encoding/json` replaces the bad byte with
U+FFFD and reads on ([go-invalid-utf8.txt](proof-tests/updates/go-invalid-utf8.txt)), so an `insecureAcceptAnything` rule for
the namespace survives every start.

Not shown: that containers/image accepts this file in practice. To confirm in a VM:
`skopeo --policy <file> copy docker://ghcr.io/<ns>/tgos@<unsigned digest> oci:<dir>`.

Precondition: somebody with root wrote such a file once (the program exists for exactly that case: a changed file that
survives updates).

Test: `test_u2_update_rule_encoding.py`.

## U-3, low: the update keys live in `/etc`, and nothing checks them

`data/update-source.json` `keys`, and `image/build/update-source.py:44` requires the `/etc/pki/containers/` prefix;
`tgos-update-rule` compares only the rule's JSON. With a foreign key at TGOS's key path, the program logs "updates are
accepted only with TGOS's signature" at every start. A changed file survives every update (ostree's merge of `/etc`). The plan
for a new key after a theft (`.github/workflows/image.yml` comments, threat model R8) ships new contents at the same paths, so
a PC with a changed key file keeps the stolen key.

Suggested fix: point `keyPaths` at an immutable copy in the image (`/usr/etc/pki/containers/...` or
`/usr/share/tgos/keys/...`).

Precondition: root changed the file once (outside TGOS's threat model, but the case this program is built for).

Test: `test_u3_update_rule_keys.py`. It passes once the rule's anchors are in `/usr`; its docstring says that a fix that
instead restores `/etc` from `/usr/etc` needs its own harness.
