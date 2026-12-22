"""Planted faults in the L-1 to L-5 fixes: each one undoes or weakens one part of a fix, and tests/test_audit2_local.py
must fail for it. Run from anywhere: python3 -I local_mutants.py > local-mutants.txt

Each mutant is one exact text replacement in a copy of src/ (the repository is not changed).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
TESTS = REPO / "tests" / "test_audit2_local.py"

MUTANTS = [
    ("L-1 the listener is never judged", "src/tgos/agent/agent.py",
     "        problem = listener_problem(self.sock)\n", "        problem = None\n"),
    ("L-1 any uid is trusted", "src/tgos/agent/agent.py",
     "    if uid not in _trusted_listener_uids():\n", "    if False:\n"),
    ("L-1 a closed (TIME_WAIT) end counts", "src/tgos/agent/agent.py",
     "int(fields[3], 16) in (TCP_ESTABLISHED, TCP_SYN_RECV)", "True"),
    ("L-1 the listening port is judged, not this connection", "src/tgos/agent/agent.py",
     "int(fields[3], 16) in (TCP_ESTABLISHED, TCP_SYN_RECV) and _proc_net_endpoint(fields[1]) == there\n"
     "                        and _proc_net_endpoint(fields[2]) == here",
     "_proc_net_endpoint(fields[1]) == there"),
    ("L-1 IPv4-mapped server ends are not recognised", "src/tgos/agent/agent.py",
     "    raw = b\"\".join(struct.pack(\"=I\", int(addr[i:i + 8], 16)) for i in range(0, len(addr), 8))\n"
     "    ip = ipaddress.ip_address(raw)\n    if ip.version == 6 and ip.ipv4_mapped:\n        ip = ip.ipv4_mapped\n",
     "    raw = b\"\".join(struct.pack(\"=I\", int(addr[i:i + 8], 16)) for i in range(0, len(addr), 8))\n"
     "    ip = ipaddress.ip_address(raw)\n"),
    ("L-1 the allowance does not reach the connection", "src/tgos/agent/agent.py",
     "    check_listener = not allow_insecure_http\n", "    check_listener = True\n"),
    ("L-1 localhost is accepted again", "src/tgos/evidence.py",
     "and not allow_insecure_http and host.lower() == \"localhost\":", "and False:"),
    ("L-2 the answer is read whole", "src/tgos/agent/agent.py",
     "            body = resp.read(MAX_ANSWER + 1)\n", "            body = resp.read()\n"),
    ("L-2 the size check is gone", "src/tgos/agent/agent.py",
     "        if len(body) > MAX_ANSWER:\n", "        if False:\n"),
    ("L-2 refusal text not cut", "src/tgos/agent/agent.py",
     "{_cut(str(reason or exc.reason))}", "{reason or exc.reason}"),
    ("L-2 refusal body read whole", "src/tgos/agent/agent.py",
     "exc.read(MAX_ERROR_BODY)", "exc.read()"),
    ("L-2 session refusal text not cut", "src/tgos/agent/agent.py",
     "+ _cut(str(sess.get(\"error\")) if isinstance(sess, dict) else repr(sess)))",
     "+ (str(sess.get(\"error\")) if isinstance(sess, dict) else repr(sess)))"),
    ("L-2 latest.json written without a bound", "src/tgos/agent/agent.py",
     "    data = _bounded_json(result, MAX_SAVED)\n", "    data = json.dumps(result, indent=2).encode()\n"),
    ("L-2 tgos status reads latest.json whole", "src/tgos/cli.py",
     "            raw = f.read(MAX_SAVED + 1)\n", "            raw = f.read()\n"),
    ("L-3 an ended task is counted again", "src/tgos/status/collectors.py",
     "                    continue                   # the task ended", "                    pass                   # the task ended"),
    ("L-3 any ENOENT skips the task, listed or not", "src/tgos/status/collectors.py",
     " and not os.path.lexists(task):", ":"),
    ("L-3 ESRCH is not taken as ended", "src/tgos/status/collectors.py",
     "exc.errno in (errno.ENOENT, errno.ESRCH)", "exc.errno == errno.ENOENT"),
    ("L-4 no output is read as none", "src/tgos/status/collectors.py",
     "        if answer == \"none\" or (out.returncode == 0 and answer):\n            return answer\n",
     "        return answer or \"none\"\n"),
    ("L-4 any output is taken whatever the exit code", "src/tgos/status/collectors.py",
     "(out.returncode == 0 and answer)", "answer"),
    ("L-5 an unclear ONLINE_EK_CERT counts as yes", "src/tgos/attestconf.py",
     "    return word in YES\n", "    return word not in NO\n"),
    ("L-5 keys are case-sensitive", "src/tgos/attestconf.py",
     "key, value = m.group(1).upper(), m.group(2).strip()", "key, value = m.group(1), m.group(2).strip()"),
    ("L-5 quotes are kept", "src/tgos/attestconf.py",
     "        if len(value) >= 2 and value[0] == value[-1] and value[0] in \"'\\\"\":\n            value = value[1:-1]\n", ""),
    ("L-5 an unreadable file keeps the lookup on", "src/tgos/attestconf.py",
     "present=True, online_ek_cert=False, problems", "present=True, problems"),
    ("L-5 unknown keys are not reported", "src/tgos/attestconf.py",
     "            conf.problems.append(f\"{path}:{n}: unknown key", "            (f\"{path}:{n}: unknown key"),
]


def run(mutant: tuple[str, str, str] | None) -> tuple[int, list[str], str]:
    """The tests against a copy of the repository's src/ (the other top-level folders linked, so data/ is found),
    with `mutant` (file, old, new) applied. Returns (exit code, failing tests, last line), or (-1, ...) if the text to
    replace is not there exactly once."""
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        for entry in REPO.iterdir():
            if entry.name not in ("src", ".git"):
                (Path(tmp) / entry.name).symlink_to(entry)
        shutil.copytree(REPO / "src", Path(tmp) / "src")
        if mutant:
            rel, old, new = mutant
            target = Path(tmp) / rel
            text = target.read_text()
            if text.count(old) != 1:
                return -1, [], f"the text to replace occurs {text.count(old)} times"
            target.write_text(text.replace(old, new))
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", str(TESTS)],
                           cwd=tmp, env={"PYTHONPATH": str(Path(tmp) / "src"), "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True, timeout=900)
        failed = [line.split("::", 1)[1].split(" ")[0] for line in p.stdout.splitlines() if line.startswith("FAILED")]
        return p.returncode, failed, (p.stdout.strip().splitlines() or [""])[-1]


def main() -> int:
    rc, failed, last = run(None)
    print(f"unchanged copy: {last}")
    if rc != 0:
        print(f"the unchanged copy does not pass ({failed}): no mutant is judged")
        return 1
    caught = 0
    for name, rel, old, new in MUTANTS:
        rc, failed, last = run((rel, old, new))
        if rc == -1:
            print(f"NOT APPLIED  {name}: {last}")
        elif rc != 0:
            caught += 1
            print(f"caught       {name}: {len(failed)} failing, e.g. {failed[0] if failed else last}")
        else:
            print(f"NOT CAUGHT   {name}")
    print(f"{caught} of {len(MUTANTS)} planted faults caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
