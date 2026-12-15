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
