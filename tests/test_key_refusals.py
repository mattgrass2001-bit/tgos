"""lab/key-cases.py: a version counts as refused only when this very try was refused for the reason that the case names (criteria 9.6 to 9.8, E-723).

The PC is a stand-in. Its question before an update is TGOS's own (tgos-failed-updates, `offered`), bootc's words are those of
evidence/edge-cases-1.0/vm/the-registry-answers-with-old-or-wrong-data.txt, and the case's own command searches the journal.
"""
import json
import re
import subprocess

import pytest

from test_ask_first import UNWANTED, Net
from test_edge_cases_lab import ec, kc
from test_failed_updates import BAD, GOOD, dep, fu, on, v  # noqa: F401

FAILS = '{"level":"ERROR","msg":"module_fail","module":"system","exit_code":1,"output":"error: Upgrading: Preparing import: Fetching manifest: failed to invoke method OpenImage: %s\\n","cli":""}'
OTHER_KEY = "cryptographic signature verification failed: invalid signature when validating ASN.1 encoded signature"
SAYS = {"unsigned": "A signature was required, but no signature exists", "mixed-up": "Signature for digest sha256:2a77409a1f6e does not match"}
NO_REGISTRY = "pinging container registry ghcr.io: dial tcp 10.0.2.2:443: connect: connection refused"
NUMBER = {n: i for i, n in enumerate(kc.VERSIONS, 1)}


class Shop:
    def name(self, n):
        return "sha256:" + f"{NUMBER[n]:02x}" * 32

    def public(self, k):
        return f"key {k}\n".encode()

    def json(self, digest):
        return {"config": {"digest": digest, "Labels": {"version": "45-tgos.0.1.4"}}}


class Pc(kc.Pc):
    """DOWN: the version at whose turn bootc fails for another reason, INSTEAD. `judged`: the versions whose signature bootc has looked at."""

    def __init__(self, path, fu, down="", instead=NO_REGISTRY):  # noqa: F811
        super().__init__(ec.Report(path), Shop())
        self.fu, self.down, self.instead, self.journal, self.judged, self.clock = fu, down, instead, [], [], 100
        self.now, self.staged, self.stable, self.asks_first = "one", "", "one", True

    def serve(self, n):
        self.stable = n
        return self.images[n]

    def write(self, text):
        self.clock += 1
        self.journal.append((self.clock, text))

    def daily_update(self):
        n = self.stable
        if self.asks_first:
            on(self.fu, type("Registry", (Net,), {"names": (BAD, v(f"0.1.{NUMBER[n]}"))})([dep(v(f"0.1.{NUMBER[self.now]}"), GOOD, booted=True)]))
            self.fu.logged.clear()
            answer = self.fu.main(["x", "offered", "bootc"])
            for _, line in self.fu.logged:
                self.write(line)
            if answer == UNWANTED:
                return 0
        if n == self.down:
            self.write(FAILS % self.instead)
            return 1
        self.judged.append(n)
        if set(kc.VERSIONS[self.now][0][:2]) & set(kc.VERSIONS[n][1]):       # the third key is for the developer builds only
            self.staged = n
            return 0
        self.write(FAILS % SAYS.get(n, OTHER_KEY))
        return 1

    def ssh(self, command, timeout=900):
        assert subprocess.run(["bash", "-n", "-c", command]).returncode == 0
        if command == "rpm-ostree status --json":
            return 0, json.dumps({"deployments": [{"version": "x", "container-image-reference-digest": self.images[n], "booted": n == self.now, "staged": n == self.staged}
                                                  for n in dict.fromkeys(filter(None, (self.staged, self.now)))]})
        if "systemctl start uupd.service" in command:
            return 0, f"exit {self.daily_update()}"
        if "90-lab.conf" in command:
            self.asks_first = ec.DO_NOT_ASK not in command
        if command == "date +%s":
            self.clock += 1
            return 0, str(self.clock)
        if m := re.fullmatch(r"sudo journalctl -b(?: -S @(\d+))? --no-pager -o cat (\| grep .+)", command):
            lines = [text for at, text in self.journal if at >= int(m[1] or 0)]
            return 0, subprocess.run(["bash", "-c", "cat " + m[2]], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True).stdout.strip()
        if "cat tgos-updates.pub" in command:
            return 0, "".join(f"key {k}\n" for k in kc.VERSIONS[self.now][0]).strip()
        if command == "sudo cat /etc/containers/policy.json":
            return 0, json.dumps({"transports": {"docker": json.loads(kc.rules(kc.VERSIONS[self.now][0], {"transports": {"docker": {}}})[kc.RULE_FILES[1]])}})
        if "ujust tgos-updates" in command and "updates back" not in command:
            self.staged = "dev-build" if "tgos-updates dev" in command else self.stable
        if m := re.search(r"bootc switch .*:(\S+) 2>&1", command):
            self.staged = "three" if m[1] == "0.1.4" else self.stable
        if "bootc upgrade" in command and not set(kc.VERSIONS[self.now][0][:2]) & set(kc.VERSIONS[self.stable][1]):
            return 0, FAILS % OTHER_KEY
        return (3 if "tgos status" in command else 0), ""

    def restart(self):
        self.now, self.staged, self.journal = self.staged or self.now, "", []


@pytest.fixture
def play(tmp_path, fu, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)

    def run(case, down="", **other):
        pc = Pc(tmp_path / f"{down or 'all'}.txt", fu, down, **other)
        kc.CASES[case][0](pc)
        return pc, (tmp_path / f"{down or 'all'}.txt").read_text()
    return run


REFUSED = {"the-registry-answers-with-old-or-wrong-data": ["two", "unsigned", "mixed-up"], "a-key-is-revoked-while-its-update-is-loaded": ["thief"], "off-during-two-changes-of-keys": ["four"],
           "no-key-for-tested-versions-on-github": ["eight", "old-thief", "dev-thief"], "the-version-with-new-keys-is-withdrawn": ["old-thief"]}


@pytest.mark.parametrize("case", REFUSED)
def test_the_rule_for_signatures_is_what_refuses_each_wrong_version(case, play):
    """A version that TGOS leaves out for its lower number says nothing about its signature: since D-305 that is what happened to "two". The case ends with an update that is loaded."""
    pc, said = play(case)
    assert pc.r.good and not pc.r.bad, said
    assert list(dict.fromkeys(n for n in pc.judged if n in REFUSED[case])) == REFUSED[case], "bootc was never asked for one of them"


@pytest.mark.parametrize("case, name", [(case, name) for case, names in REFUSED.items() for name in names])
def test_a_registry_that_is_down_is_no_refusal(case, name, play):
    """Nothing is loaded then either, and the reason of the try before still stands in the journal of this start."""
    pc, said = play(case, down=name)
    assert name not in pc.judged and "+++ FAILED: and the journal says" in said, said


@pytest.mark.parametrize("case, name", [(case, name) for case, names in REFUSED.items() for name in names])
def test_a_refusal_for_another_reason_does_not_count(case, name, play):
    """A version without a signature that is refused for its key was not refused for what the case names, and the other way around."""
    _, said = play(case, down=name, instead=OTHER_KEY if name in SAYS else SAYS["unsigned"])
    assert said.count("+++ FAILED: and the journal says") == 1, said
