#!/usr/bin/env python3
"""r3 (status part): what the unmodified `tgos status --json` reports when the MEASURED sysctl.* values no longer hold
after boot (e.g. `ujust reisub enable` -> `systemctl restart systemd-sysctl` re-applies Bazzite's
/usr/lib/sysctl.d/10-default-yama-scope.conf, see r3_sysctl_rerun_in_image.txt; tgos-protected-sysctl.service is not
re-run because nothing ties it to systemd-sysctl.service), while /run/tgos/protected-sysctl.json still says "ok".

Run from the repo root in tgos-lab:  PYTHONPATH=src:tests python3 evidence/fixes/round3/review/image/r3_status_after_sysctl_drift.py
Same harness as r1 part B (fake root + genuine tgos-dev-protected measured boot); only runtime sysctl files differ.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import r1_mask_lock_unseen as R1  # noqa: E402

SYSCTL_OK = {"schema": "tgos-protected-sysctl/1", "time": 1796341152, "result": "ok", "errors": [], "applied": [
    {"sysctl": "kernel.yama.ptrace_scope", "measured": "1", "before": "0", "after": "1"},
    {"sysctl": "kernel.dmesg_restrict", "measured": "1", "before": "1", "after": "1"}],
    "boot_id": "6f2b6d7e-0e7d-4c2f-9d3a-5a1f0c9b8e21"}   # ROUND 4 ADAPTATION: the 0.1.2 image writes this boot's boot_id

CASES = {
    "as booted (tgos-protected-sysctl applied the measured values)": {},
    "after `systemctl restart systemd-sysctl` (sysctl.d: ptrace_scope = 0)": {"proc/sys/kernel/yama/ptrace_scope": "0\n"},
    "dmesg_restrict and ldisc_autoload lowered after boot": {"proc/sys/kernel/dmesg_restrict": "0\n",
                                                             "proc/sys/dev/tty/ldisc_autoload": "1\n"},
}


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        outputs = {}
        for i, (label, override) in enumerate(CASES.items()):
            root = R1.fake_root(Path(d) / str(i), lock_active=True)
            files = {"proc/sys/kernel/dmesg_restrict": "1\n", "proc/sys/dev/tty/ldisc_autoload": "0\n",
                     "run/tgos/protected-sysctl.json": json.dumps(SYSCTL_OK, indent=2)}
            files.update(override)
            for rel, content in files.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(content)
            code, text = R1.tgos_status_json(root)
            doc = json.loads(text)
            k9 = next(c for c in doc["checks"] if c["id"] == "K-9")
            pm2 = next((c for c in doc["checks"] if c["id"] == "PM-2"), None)   # ROUND 4 ADAPTATION: PM-2 shown
            print(f"[{label}]")
            print(f"    runtime: ptrace_scope={(root / 'proc/sys/kernel/yama/ptrace_scope').read_text().strip()} "
                  f"dmesg_restrict={(root / 'proc/sys/kernel/dmesg_restrict').read_text().strip()} "
                  f"ldisc_autoload={(root / 'proc/sys/dev/tty/ldisc_autoload').read_text().strip()}; "
                  f"/run/tgos/protected-sysctl.json result={json.loads((root / 'run/tgos/protected-sysctl.json').read_text())['result']}")
            print(f"    tgos status: exit {code}, verdict {doc['verdict']['state']}, K-9 {k9['status']}")
            print(f"    K-9 detail: {k9['detail'][:230]}")
            if pm2:
                print(f"    PM-2 {pm2['status']}: {pm2['detail'][:330]}")
            print(f"    'dmesg_restrict' or 'ldisc' anywhere in the status output: "
                  f"{'dmesg_restrict' in text or 'ldisc' in text}")
            outputs[label] = text
        a, c = list(outputs.values())[0], list(outputs.values())[2]
        print(f"\nstatus output identical for 'as booted' vs 'dmesg_restrict/ldisc_autoload lowered': {a == c}")
        import tgos.policy.checks as checks
        print(f"RuntimeState fields: {sorted(checks.RuntimeState.__dataclass_fields__)}")


if __name__ == "__main__":
    main()
