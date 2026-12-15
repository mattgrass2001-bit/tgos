# Second audit: the dashboard's privilege boundary (findings H-1 to H-3)

2026-12-15. An auditor read `dev` at `eb8bf1e` (0.1.8, unreleased) read-only, in a cloud container, level **UNIT**: no polkitd,
no systemd as PID 1, no lab VM, no real PC. The polkit rule was evaluated by node with a stand-in `polkit` object. The auditor's
proof tests are kept as they were written, in [proof-tests/helper/](proof-tests/helper/) (`polkit_harness.js` and three test
files); they ran on `eb8bf1e` and fail there where they name a finding. This page is the auditor's findings text. The fixes
are recorded in [fixes/dashboard.md](fixes/dashboard.md) (E-153).

## H-1, medium: the polkit rule for the two units grants every job mode (KI-95; THEORETICAL on systemd's side)

`packaging/dashboard/50-tgos-dashboard.rules:6-13` grants `org.freedesktop.systemd1.manage-units` for `start` and `restart`
of `tgos-status.service` and `tgos-attest.service` to the active local user. systemd passes polkit only `unit` and `verb`,
so the YES also covers every job mode:

- `systemctl start --job-mode=flush` cancels every queued job on the system. A program that watches logind's
  `PrepareForShutdown` can cancel root's reboot and leave a half-stopped system. After `tgos-mode general --reboot` returned
  0, this leaves General armed with no undo (the undo case of INV-14).
- `replace-irreversibly` makes reboot and poweroff transactions fail while the job runs. `tgos-attest` can run for minutes,
  and may be started 5 times in 300 s.
- `ignore-dependencies` starts the unit without its ordering.

Shown: the rule evaluated in node answers YES on unit and verb alone; the manage-units details of systemd 255 (the
container's) are only unit and verb. Not shown: systemd 262 (TGOS's), a real PID 1.

Suggested fix: drop the manage-units rule. Add a pkexec trigger `/usr/libexec/tgos/tgos-dashboard-trigger status|attest`
(`python3 -I`, fixed grammar) that runs `systemctl start --job-mode=replace ...` itself, by the absolute path of systemctl;
its polkit action `allow_active=yes`, `allow_inactive` and `allow_any` `no`, `exec.path` pinned. Drop the `restart` verb,
which the dashboard never uses.

## H-2, low: the dashboard trusts `--attestation-conf` and `--attestation-file` (KI-98)

`src/tgos/dashboard/sources.py` (about lines 214 to 226) and `__main__.py` (about lines 24 to 26) take both options as they
come, and `model.py`'s `UNTRUSTED_SOURCES` does not cover them. A user can add them through a
`~/.local/share/applications` override of `org.tgos.Dashboard.desktop`, an alias or an autostart entry. The pinned key then
comes from a file the user chose and the result from another, so a forged result shows "MET - physical TPM", signature
valid, current, next to "Root status helper". Run attestation and the mode switches stay enabled, and the Games page uses
the result. With `--attestation-file` alone, a genuine fresh result from another PC signed by the same verifier works when
the reset counters match: nothing binds the result to this PC's AK.

Suggested fix: treat these options like `--status-file` (an untrusted source: never shown as usable or current, privileged
actions off), or read both files only when they are root-owned and not writable by others (as `read_root_json` does). If
cheap and robust, compare the result's `subject.ak_name` with this PC's AK.

## H-3, low: the way from a button to the administrator's password is not pinned (KI-99)

(a) `packaging/dashboard/org.tgos.dashboard.policy:12,19` gives one fixed message for `pkexec /usr/bin/tgos` with ANY
arguments, and so hides them. polkit's default for pkexec shows `$(command_line)`. A program running as the same user can
get, under the same familiar text: `tgos attest --verifier http://ATTACKER --allow-insecure-http` (root sends the EK
certificate and the event log, and overwrites `latest.json`), `tgos verifier --host 0.0.0.0 --state ~/x`,
`tgos mode general --boot ~/x`.

(b) Programs are found through PATH: the window runs `pkexec` and `systemctl` by name, and `tgos` through `shutil.which`
(`actions.py` about lines 51 to 78, `sources.py` about lines 156 to 158, `app.py` about line 639). A `pkexec` in
`~/.local/bin` receives the click on "Restart into General mode".

Both need the owner to type the password, and a program running as the same user has other ways to fake a dialog: low.

Suggested fix: put `$(command_line)` in the message (or drop the custom message so that polkit's default applies), and/or
narrow what the action allows (a dedicated helper per operation with a fixed grammar, like H-1's trigger). Run
`/usr/bin/pkexec`, `/usr/bin/systemctl` and `/usr/bin/tgos` by absolute path, and adapt the `argv[:1] == ["pkexec"]` checks.
