"""The reviewer's planted faults (review/local/mutants.py) plus three for the round-2 fixes, run against this repository.
Each is one exact replacement in a copy of the tree; tests/test_audit2_local.py must fail. Run: python3 -I local_mutants_round2.py"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BRANCH = Path(__file__).resolve().parents[4]
A, E, C, K = "src/tgos/agent/agent.py", "src/tgos/evidence.py", "src/tgos/status/collectors.py", "src/tgos/attestconf.py"
M = [
    ("L-1 accept any uid", A, "    if uid not in _trusted_listener_uids():\n", "    if False:\n"),
    ("L-1 pick the client end (own socket, root)", A,
     "_proc_net_endpoint(fields[1]) == there\n                        and _proc_net_endpoint(fields[2]) == here",
     "_proc_net_endpoint(fields[1]) == here\n                        and _proc_net_endpoint(fields[2]) == there"),
    ("L-1 count TIME_WAIT/FIN_WAIT2 too", A, "in (TCP_ESTABLISHED, TCP_SYN_RECV)", "in (TCP_ESTABLISHED, TCP_SYN_RECV, 5, 6)"),
    ("L-1 an end the kernel does not list is accepted", A,
     "    if uid is None:\n        return (", "    if uid is None:\n        return None\n        return ("),
    ("L-1 tcp6 is never read", A, 'for name in ("tcp", "tcp6"):', 'for name in ("tcp",):'),
    ("L-1 words read big-endian", A, 'struct.pack("=I"', 'struct.pack(">I"'),
    ("L-1 the handler skips the check unless asked", A,
     'getattr(req, "check_listener", True)', 'getattr(req, "check_listener_x", False)'),
    ("L-1 localhost refusal case-sensitive", E, 'host.lower() == "localhost"', 'host == "localhost"'),
    ("L-1 localhost refusal dropped", E, 'and not allow_insecure_http and host.lower() == "localhost":', "and False:"),
    ("L-2 no 4 MiB cap", A, "MAX_ANSWER = 4 * 1024 * 1024", "MAX_ANSWER = 1 << 40"),
    ("L-2 no saved-size cap", A, "MAX_SAVED = MAX_ANSWER ", "MAX_SAVED = 1 << 40 "),
    ("L-2 error body cap huge", A, "MAX_ERROR_BODY = 64 * 1024", "MAX_ERROR_BODY = 1 << 40"),
    ("L-2 reason not cut", A, "MAX_REASON = 300", "MAX_REASON = 1 << 40"),
    ("L-3 ENOENT always means gone", C, "and not os.path.lexists(task):", ":"),
    ("L-4 exit code read instead of output", C,
     'if answer == "none" or (out.returncode == 0 and answer):\n            return answer',
     'if out.returncode in (0, 1):\n            return answer or "none"'),
    ("L-4 exit 0 with no output is none", C,
     'if answer == "none" or (out.returncode == 0 and answer):\n            return answer',
     'if answer == "none" or out.returncode == 0:\n            return answer or "none"'),
    ("L-5 ONLINE_EK_CERT on for unclear values", K,
     "conf.online_ek_cert = clear_yes = _switch(conf, f\"{path}:{n}\", key, value)",
     "conf.online_ek_cert = clear_yes = value.lower() not in NO"),
    ("L-5 ALLOW_INSECURE_HTTP on for unclear values", K,
     "conf.allow_insecure_http = _switch(conf, f\"{path}:{n}\", key, value)",
     "conf.allow_insecure_http = value.lower() not in NO"),
    ("RL-1 a proxy is let through", A, "        if checked and req.has_proxy():\n", "        if False:\n"),
    ("RL-2 no byte-order-mark strip", K, 'text.removeprefix("\\ufeff")', "text"),
    ("RL-2 a file with problems keeps the lookup on", K, "    if conf.problems and not clear_yes:\n", "    if False:\n"),
    ("L-5 unreadable file keeps lookup on", K, "present=True, online_ek_cert=False,", "present=True, online_ek_cert=True,"),
]


# Equivalent, not a defect: "L-1 localhost refusal case-sensitive" (urlsplit().hostname is already lower case, so
# host.lower() changes nothing); it is kept below the list as a note and not run.
EQUIVALENT = ["L-1 localhost refusal case-sensitive"]
M = [m for m in M if m[0] not in EQUIVALENT]


def run(tree: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_audit2_local.py"],
                       cwd=tree, env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"}, capture_output=True, text=True,
                       timeout=600)
    failed = [ln.split("::", 1)[1].split(" ")[0] for ln in p.stdout.splitlines() if ln.startswith("FAILED")]
    return p.returncode, failed[0] if failed else p.stdout.strip().splitlines()[-1]


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tree = Path(d) / "t"
        shutil.copytree(BRANCH, tree, ignore=shutil.ignore_patterns(".git", "evidence"))
        rc, last = run(tree)
        print(f"unchanged copy: rc={rc} {last}")
        caught = 0
        for name, f, old, new in M:
            path = tree / f
            orig = path.read_text()
            assert orig.count(old) == 1, (name, orig.count(old))
            path.write_text(orig.replace(old, new))
            try:
                rc, what = run(tree)
            finally:
                path.write_text(orig)
            ok = rc != 0
            caught += ok
            print(f"{'caught    ' if ok else 'NOT CAUGHT'}  {name}: {what}", flush=True)
        print(f"{caught} of {len(M)} caught")
    return 0


if __name__ == "__main__":
    sys.exit(main())
