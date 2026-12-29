# TGOS Security — packaging

GTK4 + libadwaita (PyGObject) dashboard that shows the platform-integrity state measured by the TGOS policy
engine, the last remote attestation, the current boot mode and per-game platform readiness. Its pages are Overview, All checks,
Games, Updates (on `dev`, D-155), Problems (on `dev`, D-255) and Attestation. The overview also has cards for this PC's TPM, its board and BIOS, and (on `dev`) its Secure Boot
certificates; they are shown only and never part of the verdict.

The window has two views of the same results (on `dev`, D-325). The **simple** one is what everybody sees first: the pages Overview, Games, Updates
and Problems, with the result, what is wrong and what to do in everyday words (`tgos.dashboard.simple`). The switch **Advanced** in the header bar shows all pages
as described here. The choice is kept as an empty file in the user's own settings, `~/.config/tgos/dashboard-advanced`; without it the view is simple.
`--view simple|advanced` opens one view without changing the choice. `--screenshot` draws the Advanced view unless `--view simple` is given.
Code: `src/tgos/dashboard/` (part of the `tgos` Python package). Start: `tgos-dashboard` or
`python3 -m tgos.dashboard`; `--dump-model` prints the view-model as JSON without GTK.

## Privilege model

| Component | Runs as | What it does |
|---|---|---|
| `tgos-dashboard` (GUI) | the desktop user (unprivileged) | Reads `/run/tgos/status.json` (a fixed path: only a root-owned file that nobody else can write, in a root-owned directory that nobody else can write, is used and labeled "Root status helper"; anything else is refused with an error notice), the attestation result, `games.yaml`, `/etc/tgos/attestation.conf` and, for the Games page, the user's own game libraries (Steam and the launchers of `src/tgos/launchers.py`; never root's by default); re-verifies the attestation signature; renders. Never measures or infers anything itself. An open window looks every ten seconds whether one of these files changed or something on it expired, and is then built again (KI-205). `TGOS_RUN_DIR` is ignored unless `--testing-env-run-dir` is given, and data read that way is shown as UNTRUSTED TEST DATA with privileged actions disabled. A result or key named with `--attestation-file` or `--attestation-conf` is shown as UNTRUSTED TEST DATA too and never used; Run attestation and the mode switches are then off (KI-98). It runs `/usr/bin/pkexec` and the programs behind it by absolute paths, never through `PATH` (KI-99). |
| the page Updates (`tgos.dashboard.updates`) | the desktop user (unprivileged) | Each time it comes into view, on Refresh, and every 15 s while an update runs: `/usr/libexec/tgos/tgos-failed-updates status --json`, which only reads (rpm-ostree, systemd, the list of skipped versions). Its button runs `/usr/bin/pkexec /usr/libexec/tgos/tgos-failed-updates back-now DIGEST ENTRY [ENTRY]` after a question (an entry is one of the boot menu, by its name `CHECKSUM.SERIAL`); the program plans again as root and does nothing if the version that goes, the entry that stays, or the loaded copy that goes (the last word) are not the ones of the question (D-376). A restart, after its own question, is `/usr/bin/systemctl reboot` as the user. Not with `--status-file` or `--testing-env-run-dir` (D-155, E-310). |
| the page Problems (`tgos.problems`, D-255) | the desktop user (unprivileged) | Each time it comes into view, and every ten seconds while it is in view when a report was added: reads the saved reports about games that closed (`~/.local/state/tgos/problems`, the player's own) and about crashes of the PC (`/var/lib/tgos/problems`, only from a folder and files that belong to root and that nobody else can write). Shows every text as plain text. One button copies a report to the clipboard, another switches the notices about games and the graphics card off and on (the mark `~/.config/tgos/no-game-notices`). |
| `tgos-dashboard --crash-notice` (user unit `tgos-crash-notice.service`, D-251) | the desktop user (unprivileged) | Once after the login, if there is a report of a crash: reads the reports in `/var/lib/tgos/problems` as the page Problems does, shows one notice about the newest crash of the last seven days that this user has not been told about (a PC that went off from heat or a hardware error goes before a newer crash, D-389; more than one crash in that time is counted), waits with it while a program fills the screen, six hours at most (D-386), and when it was on the screen notes it in `~/.local/state/tgos/crash-told`. A click opens the page Problems. In the desktop's settings it is one of the "TGOS Warnings". |
| polkit action `org.tgos.updates.back` (in the image, not in this package: `image/files/usr/share/polkit-1/actions/`) | polkitd | An administrator's password every time, for that program with `back-now` as its first argument only (`exec.argv1`), with a text that says what it does (D-155). |
| `tgos-status.service` | root (hardened, no network) | `tgos-dashboard-helper status`: runs exactly `tgos status --json` (tgos.status.collectors + tgos.policy.checks) in-process, adds a `meta` block (the time at which the check began and how long the PC had slept until then, boot id, boot time, TPM reset counter via `tpm2_readclock`, kernel, virtualization, and whether this is General mode because the TPM did not record the last protected start, D-460) and writes `/run/tgos/status.json` (0644) atomically, one check at a time (`/run/tgos/.status.json.lock`, D-373). Enabled at boot (`multi-user.target`), re-run after every sleep and on demand. At boot it runs after the splash: plymouthd predates the Protected Gaming Mode capability drop and holds CAP_SYS_RAWIO until it exits, which fails PM-2. The unit is ordered after the units that end the splash (`After=plymouth-quit.service plymouth-quit-wait.service`, ordering only). They are over a moment before the process is, so the helper then waits for the processes that `/run/tgos/protected-hardening.json` recorded at the drop: only during the start (three minutes, or as long as systemd is starting the system), 15 s at most, and the journal says for which and how long. One that stays is counted by PM-2. Without plymouth there is nothing to wait for. |
| `tgos-status-after-sleep.service` | root | After every sleep (`suspend.target` and the three others, KI-206): lets the count of starts of `tgos-status.service` begin anew and restarts it, so that neither ten checks in the minute before nor one that was running takes the check after the sleep away (KI-414, D-373). |
| `tgos-attest.service` | root | `tgos-dashboard-helper attest`: remote attestation (`tgos.agent.agent.attest`) to `VERIFIER_URL` from `/etc/tgos/attestation.conf`, run record in `/run/tgos/attest-last.json`, then refreshes the snapshot. On demand only, and it does not wait for a network: without one it fails at once (KI-415, D-375). |
| `org.tgos.LoginNotice.desktop` (XDG autostart, `/etc/xdg/autostart`) | the desktop user (unprivileged) | `tgos-dashboard --login-notice` (`tgos.dashboard.notice`): at the login, waits up to 180 s for the `/run/tgos/status.json` of this start (root's only, as for the GUI, and `meta.boot_id` of this boot) and, if the verdict is `not_met`, shows one notice through `org.freedesktop.Notifications` with the failed checks (General mode: that a restart brings Protected Gaming Mode back, or that the security chip gives no answer or did not record the last start, D-460); its `default` action (a click) and `open` action (a button, where shown) open the dashboard for 30 minutes. Nothing for `met` and `met_on_virtual_tpm`; without a trusted result it says that the check did not finish. It waits while a program fills the screen, also with a window on a second screen in front (`tgos.dashboard.covered`), and stays for a minute (D-386). `tgos.dashboard.notice.set_login_notice` switches it off for one person (`Hidden=true` in a file of the same name in `~/.config/autostart`). One per start and login (a mark in `$XDG_RUNTIME_DIR/tgos`, made when the notice was on the screen). Measures and changes nothing (D-062, E-135). |
| `org.tgos.UpdateNotice.desktop` (XDG autostart, `/etc/xdg/autostart`) | the desktop user (unprivileged) | `tgos-dashboard --update-notice` (`tgos.dashboard.notice.update_main`): at the login, waits up to 600 s for `/run/tgos/update-notice.json`, which `tgos-failed-updates record` writes under greenboot after every healthy start (root's only, `boot_id` of this boot), and shows one notice when this is the first healthy start of a newer TGOS version (D-156, E-311), when greenboot went back to the previous version after failed start-up checks (whether updates skip the version left, and which packages went with it), GRUB started the previous version instead of the loaded update, or a count of starts that did not finish ended (an update's first starts, D-112, or the running version's next starts, D-135), when this start did not pass its checks, when a change of the person's own did not start, or when no daily update has worked for two weeks (D-387). A click opens the Updates page (`tgos-dashboard --page updates`) for 30 minutes. Nothing for any other start. One per start and login (its own mark in `$XDG_RUNTIME_DIR/tgos`). It waits like the one above; news that nobody saw before the PC was switched off is kept in `~/.local/state/tgos/update-notice.json` and shown after the next start of the same version, if that has none of its own (D-386). Measures and changes nothing else (D-110, E-222). |
| `tgos-dashboard-trigger` (`/usr/libexec/tgos`) | root, through pkexec | `pkexec /usr/libexec/tgos/tgos-dashboard-trigger status\|attest`: runs `/usr/bin/systemctl --no-ask-password start --job-mode=fail` for `tgos-status.service` or `tgos-attest.service` and waits for it (`fail`: a start that would reverse a job already queued, such as a stop job of a shutdown or an isolate, fails instead). Exactly one of the two words; anything else is refused (exit 2). How the dashboard's Refresh and Run attestation start the units (D-073). |
| polkit action `org.tgos.dashboard.trigger` | polkitd | `yes` for the user of the **active local** session, `no` for everybody else (no dialog either), for the trigger only (`exec.path`). There is no polkit rule for systemd's `manage-units`: systemd gives a rule only the unit and the verb, never the job mode, so a yes there would also allow `--job-mode=flush`, which cancels every queued job of the system (KI-95). |
| polkit action `org.tgos.dashboard.run-tgos` | polkitd | Labels `pkexec <TGOS_BIN> …` (admin authentication, same as polkit's default for pkexec; the dialog shows the whole command line, KI-99): used for `tgos mode protected|general --reboot` where the image's helper `/usr/libexec/tgos/tgos-mode` (polkit action `org.tgos.mode.switch`, which the dashboard uses on TGOS) is absent, as a fallback for `tgos status --json` / `tgos attest` when the units or the trigger are absent, and by `ujust tgos-status` and `ujust tgos-mode`. |

## Files installed by `install.sh DESTDIR`

```
/usr/bin/tgos-dashboard                                   GUI launcher (python3 -I)
/usr/libexec/tgos/tgos-dashboard-helper                   root helper launcher (python3 -I)
/usr/libexec/tgos/tgos-dashboard-trigger                  pkexec helper that starts the two units (python3 -I)
/usr/lib/systemd/system/tgos-status.service               + multi-user.target.wants symlink, preset
/usr/lib/systemd/system/tgos-status-after-sleep.service   + symlinks in {suspend,hibernate,hybrid-sleep,suspend-then-hibernate}.target.wants, preset
/usr/lib/systemd/system/tgos-attest.service
/usr/lib/systemd/system-preset/80-tgos-dashboard.preset
/usr/lib/tmpfiles.d/tgos-dashboard.conf                   /run/tgos, /var/lib/tgos{,/attestation} (0755)
/usr/share/polkit-1/actions/org.tgos.dashboard.policy     the actions run-tgos and trigger
/usr/share/applications/org.tgos.Dashboard.desktop
/usr/share/applications/org.tgos.Warnings.desktop        "TGOS Warnings", the sender of the notices about lost data and danger; not in the start menu
/usr/share/knotifications6/org.tgos.Warnings.notifyrc    lists it in System Settings, Notifications, Application Settings
/etc/xdg/autostart/org.tgos.LoginNotice.desktop          the login notice (tgos-dashboard --login-notice)
/etc/xdg/autostart/org.tgos.UpdateNotice.desktop         the update notice (tgos-dashboard --update-notice)
/usr/share/icons/hicolor/scalable/apps/org.tgos.Dashboard.svg
/usr/share/doc/tgos-dashboard/{README.md,attestation.conf.example}
```

Variables: `PREFIX`, `BINDIR`, `LIBEXECDIR`, `UNITDIR`, `PYTHON`, `TGOS_PYTHONPATH` (directory containing the
`tgos` package if it is not in python3's site-packages; the launchers also probe `/usr/lib/tgos/src`,
`/usr/share/tgos/src`, `/usr/local/lib/tgos/src`), `TGOS_BIN` (path of the `tgos` CLI; default `$BINDIR/tgos`).
The window runs the trigger at `/usr/libexec/tgos/tgos-dashboard-trigger` and the CLI at `/usr/bin/tgos` or
`/usr/local/bin/tgos`, whichever exists first: with another `LIBEXECDIR` it falls back to `pkexec` of the CLI, which asks
for an administrator's password.

The image build must also install the `tgos` package (including `tgos/dashboard/` with its `icons/` directory)
and the data files `data/wellknown-keys/`, `data/reference/`, `data/protected-kargs.conf` and `data/games/games.yaml` next to it (`<root>/src/tgos` +
`<root>/data`, the layout `tgos.policy.wellknown` already uses), or at `/usr/share/tgos/data/games/games.yaml`.

## Dependencies

All present in the pinned base image `ghcr.io/ublue-os/bazzite@sha256:b0c3d992…` (checked with `rpm -q` and a
PyGObject import inside the image: `evidence/dashboard/bazzite-base-deps.txt`), so **no extra packages are needed**. The
bases of 0.1.8 (Bazzite 45.20261207, desktop and NVIDIA) have them too, and GTK 4.24 and Adw 1.10 can be loaded there; no
window was opened (`evidence/fixes/real-pc/base/builds/dashboard-needs.txt`):

| Package | Why | In base image |
|---|---|---|
| python3 (3.15), python3-gobject (3.58) | language, GTK bindings | yes |
| gtk4 (4.24), libadwaita (1.10) | UI toolkit | yes |
| python3-cryptography | Ed25519 signature check of attestation results | yes |
| python3-pyyaml | `games.yaml` | yes |
| polkit (pkexec) | privileged actions | yes |
| tpm2-tools | `tpm2_readclock` (boot counter) and the attestation agent | yes |
| systemd ≥ 256 (`tpm2.target`) | units | yes (262) |

Status icons are shipped inside the package (`tgos/dashboard/icons/`), so the UI looks the same with the
Breeze (KDE) and Adwaita icon themes.

## Attestation configuration

`/etc/tgos/attestation.conf` (not installed; see `attestation.conf.example`):

```
VERIFIER_URL=https://verifier.example
VERIFIER_PUBLIC_KEY=<base64 Ed25519 key of that verifier, obtained out of band>   # REQUIRED
#ALLOW_INSECURE_HTTP=yes   # lab networks only: plain http:// to a non-loopback verifier
```

With neither `VERIFIER_URL` nor `VERIFIER_PUBLIC_KEY` the page Attestation says that no remote check is set up and that this
is normal ([D-258](../../docs/decisions.md#d-258)). With only one of them the "Run attestation" action is disabled with an
explanation. A result is used (shown as valid, used for per-game readiness, Signature row PASS) only when its
Ed25519 signature verifies with the pinned `VERIFIER_PUBLIC_KEY`; an unpinned result is shown as UNAUTHENTICATED and
ignored, because anyone able to answer for the verifier could have produced it. Plain `http://` to a non-loopback
verifier is refused (EK certificate and event log in clear) unless `ALLOW_INSECURE_HTTP=yes`. Plain `http://` to a
loopback verifier must name the address (`127.0.0.1`, `[::1]`, not `localhost`), and the agent sends nothing unless the
socket that answers belongs to root (D-070): any local user can listen on a loopback port, and the user of the active
session may start `tgos-attest.service` without a password. The file's syntax and safe defaults are in
`attestation.conf.example`; `tgos attest`, `tgos status`, `tgos verify-result` and the dashboard read it with the one
parser, `tgos.attestconf` (KI-105).

## Honesty rules the UI enforces

* Every status is a policy-check result; each row shows its basis (MEASURED / RUNTIME / TPM / MEASURED+RUNTIME, and
  in verifier results ATTESTER-REPORTED / MEASURED+ATTESTER-REPORTED: sent by the attesting machine's software, not
  bound to the TPM quote, able only to add failures) and provenance (LOCAL verification vs. attested by VERIFIER).
* Rows that count in the "EAC Linux v2 platform requirements" verdict carry a COUNTS IN VERDICT badge. The list comes
  from `tgos.policy.checks` (decision D-009: Epic's published list plus K-6, PM-2 on TGOS protected boots, and
  K-10, D-106, which is unknown on any other boot, D-330); the dashboard keeps no copy. K-6 (boot parameters), PM-2 (Protected Gaming Mode enforcement) and
  K-10 (kernel and initrd) also have overview tiles.
* K-11, K-12, K-13, K-14, K-15 and SB-5 do not count. They begin with plain words (`src/tgos/dashboard/plain.py`) and carry DOES NOT
  COUNT; their own title, status and text open with a click. Only cases that the policy engine names in the evidence look
  milder than their status: `only_unproven` and `only_unsealed` (D-258), `seal_coming` (D-383), `only_unlisted` (D-380), and K-15 while `overdue` is
  false: a repair of the kernel that has been out for up to 30 days is a gray line, after that a warning (D-381).
* Virtual platforms (VIRT-1 WARN or FAIL, vTPM) are labeled VIRTUAL on the banner, verdict, tiles and games. A VIRT-1
  UNKNOWN (the attester reports no hypervisor) is shown as "virtualization: the attester reports none (not TPM-bound,
  not proof of bare metal)", never as virtual and never as bare metal.
* Attestation results are shown only after the Ed25519 signature verifies with the pinned `VERIFIER_PUBLIC_KEY`
  (no pin: UNAUTHENTICATED, not shown; on a PC without any verifier it is only said that an unused result is saved), together with verifier name, mode (DEVELOPMENT), TPM trust and the verifier's
  disclaimer verbatim; virtualization, kernel and OS from the result are labeled attester-reported. Results from
  another boot (TPM reset counter in the signed quote ≠ current, else the boot_id the agent recorded) or another boot
  mode are marked as such.
* A result is CURRENT only within its signed lifetime (`expires_at`, by this machine's clock) and for this boot and
  boot mode, also while there is no snapshot of this start. A result without a valid `expires_at` (older TGOS verifiers did not set one) is shown as history with
  "NOT CURRENT" (status FAIL); an expired one with "EXPIRED - run attestation again" (WARN). Neither is used for
  per-game attested readiness.
* Nothing is green over an old check: one of another start, from before a sleep, or older than 15 minutes (KI-205, KI-414). Its words stay, with "(when last measured)" behind them.
* Games: "Platform requirements satisfied (locally verified)" and the publisher-authorization status are separate
  facts; no game is ever labeled playable or supported because platform checks pass.
