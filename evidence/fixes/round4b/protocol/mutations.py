r"""Round 4b protocol engineer: are the new tests load-bearing? Each mutation undoes ONE property of the fixes in a private copy of
the tree (pre-round-4b snapshot + only my changed files, mktree.sh), runs my new tests there and must make at least one fail.
The unmutated copy runs first and must pass. Never touches the shared repo.
usage (tgos-lab, root): python3 -B mutations.py
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE, MUT = Path("/srv/tgos-lab/r4b-protocol/mut-base"), Path("/srv/tgos-lab/r4b-protocol/mut")
TESTS = ["tests/test_round4b_protocol.py", "tests/test_dashboard_packaging.py"]
SVC, CLI, UNIT = "src/tgos/verifier/service.py", "src/tgos/cli.py", "packaging/dashboard/tgos-status.service"
M = [
    ("DS-1 the round-4 token regex (a closing quote is required)", SVC,
     r'''(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)''', r'''"|[\[\]{}]', re.DOTALL)'''),
    ("DS-1 no DOTALL (an escaped newline ends the token early)", SVC,
     r'''(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)''', r'''(?:"|\\?\Z)|[\[\]{}]')'''),
    ("P-SESS no per-address session limit", SVC, "            if mine >= self.max_sessions_per_client:", "            if False:"),
    ("P-SESS the HTTP front end does not pass the address", SVC, "verifier.create_session(body, client=client)",
     "verifier.create_session(body)"),
    ("P-SESS no early capacity check (an address at its limit still has its body parsed)", SVC,
     "                    verifier.check_session_capacity(client)   # limit is refused before the body is buffered",
     "                    pass"),
    ("P-SESS every peer is the same client", SVC, "    if ip.is_loopback:\n", "    if True:\n"),
    ("P-SESS a local client multiplies its limits with loopback addresses", SVC, "    if ip.is_loopback:\n", "    if False:\n"),
    ("P-SESS serve() leaves glibc's malloc at its defaults", SVC, "    give_freed_bodies_back()\n", ""),
    ("P-SESS no per-address connection limit", SVC,
     "            if not verifier.client_slots.acquire(client, self.client_slot_wait):", "            if False:"),
    ("P-SESS an address at its connection limit is refused at once (no NAT margin)", SVC,
     "verifier.client_slots.acquire(client, self.client_slot_wait)", "verifier.client_slots.acquire(client, 0)"),
    ("P-SESS the connection limit is never switched off (reverse proxy)", SVC,
     "                                        if self.max_connections_per_client < max_connections else None)",
     "                                        if True else None)"),
    ("P-SESS released slots wake nobody", SVC, "            self._changed.notify_all()", "            pass"),
    ("P-SESS one address may use every server thread", SVC, "        if not self.client_threads.acquire(client):  ",
     "        if False:  "),
    ("P-SESS serve() sets no per-address thread bound", SVC,
     "                               max_threads_per_client=(4 * verifier.max_connections_per_client\n"
     "                                                       if verifier.client_slots.limit is not None else None))",
     "                               max_threads_per_client=None)"),
    ("P-SESS fixed CLI defaults (a lowered global limit switches the per-address limit off)", CLI,
     "max(1, args.max_connections // 2) if", "8 if"),
    ("P-SESS the per-address refusal is a 503 like the global one", SVC, "self._refuse(429 if per_client else 503,",
     "self._refuse(503,"),
    ("DV-R07 the snapshot does not wait for plymouth-quit-wait.service", UNIT, " plymouth-quit-wait.service\n", "\n"),
    ("DV-R07 the snapshot does not wait for plymouth-quit.service (plymouth-quit-wait may be masked)", UNIT,
     " plymouth-quit.service plymouth-quit-wait.service\n", " plymouth-quit-wait.service\n"),
    ("DV-R07 the snapshot REQUIRES plymouth", UNIT, "StartLimitIntervalSec=60", "Wants=plymouth-quit-wait.service\nStartLimitIntervalSec=60"),
    ("DV-R07 the snapshot is ordered before the units that end the splash", UNIT, "StartLimitIntervalSec=60",
     "Before=systemd-user-sessions.service\nStartLimitIntervalSec=60"),
]


def run(tree: Path) -> tuple[bool, str]:
    env = dict(os.environ, PYTHONPATH="src:tests", PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rf", *TESTS],
                       cwd=tree, env=env, capture_output=True, text=True, timeout=900)
    failed = [re.sub(r"^FAILED tests/test_\w+\.py::(\S+).*", r"\1", ln) for ln in p.stdout.splitlines() if ln.startswith("FAILED")]
    return p.returncode == 0, f"{p.stdout.strip().splitlines()[-1]}" + (f": {', '.join(failed)}" if failed else "")


def main() -> int:
    print(subprocess.run(["bash", str(HERE / "mktree.sh")], env=dict(os.environ, T=str(BASE)), capture_output=True,
                         text=True, check=True).stdout, end="")
    ok, text = run(BASE)
    print(f"unmutated: {text}")
    survived = [] if ok else ["(unmutated tree fails)"]
    for label, path, old, new in M:
        shutil.rmtree(MUT, ignore_errors=True)
        shutil.copytree(BASE, MUT, symlinks=True)
        f = MUT / path
        text_ = f.read_text(encoding="utf-8")
        if text_.count(old) != 1:
            print(f"NOT APPLIED  {label}: the text occurs {text_.count(old)} times")
            survived.append(label)
            continue
        f.write_text(text_.replace(old, new), encoding="utf-8")
        ok, text = run(MUT)
        print(f"{'SURVIVED' if ok else 'killed  '}  {label}\n            {text}", flush=True)
        if ok:
            survived.append(label)
    shutil.rmtree(MUT, ignore_errors=True)
    shutil.rmtree(BASE, ignore_errors=True)
    print(f"RESULT: {len(M) - len(survived)} of {len(M)} mutations killed" + (f"; SURVIVED: {survived}" if survived else ""))
    return bool(survived)


if __name__ == "__main__":
    sys.exit(main())
