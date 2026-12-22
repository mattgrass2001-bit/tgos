# Sources read for E-223 (2026-12-15)

Copied as they were on that day, to check what `ujust tgos-updates status` says about the daily update. They are Universal Blue's
files, which Bazzite installs; the copies on an installed TGOS PC were not read (no PC run for E-223).

| File | From | Commit |
|---|---|---|
| `uupd.timer`, `uupd.service` | `https://raw.githubusercontent.com/ublue-os/uupd/main/` | `c8edb31e5a2d` |
| `toggle-updates.just` | lines 84 to 124 of `packages/ublue-os-just/src/recipes/10-update.just` in `https://github.com/ublue-os/packages` | `7b4e5dfc1948` |

What they show:

- `uupd.timer` runs at 04:00 with `Persistent=true` and up to 15 minutes of random delay, so systemd knows its next run as a time of day
  (`NextElapseUSecRealtime`).
- `uupd.service` is a oneshot with `Restart=on-failure` and `RestartSec=60s`: after a failed run it waits a minute in the state
  `activating` (sub-state `auto-restart`) and tries again.
- `ujust toggle-updates` runs `systemctl enable uupd.timer` or `systemctl disable uupd.timer`, both without `--now`. So after it the timer
  stays as it is until the next start. It does not unmask a masked timer, and `systemctl enable` refuses a masked unit.

## The image itself (E-313)

Read on 2026-12-22 out of the published `ghcr.io/mattgrass2001-bit/tgos-dev:latest`
(`sha256:5bd05a5525872f6949bd05a3c9d5f9740143647bba9e8aaf60064c6a236e1e21`), whose base
`sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f` is also the base of 0.1.8: `/usr/share/ublue-os/justfile` and the
30 recipe files that Bazzite puts under `/usr/share/ublue-os/just/`. None has `toggle-updates` or `auto-update`, and none names
`uupd.timer`. `10-update.just` there is Bazzite's own file with `update`, `changelogs` and `changelogs-testing`. So `toggle-updates.just`
above is not on a TGOS PC. The stability thread of the project found this by listing the recipes in the unpacked image.
