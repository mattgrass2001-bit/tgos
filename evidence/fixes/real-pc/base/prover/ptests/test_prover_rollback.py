"""Prover's attempts to get a way out of the protected parameters past rollback-check.py. Each case is a base that DOES take lockdown=integrity away; the check should stop it."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0, "new/tests")
import test_base_checks as t   # noqa: E402

JUST = t.JUST
CASES = {
    "recipe calls a script outside the searched folders": {JUST + "80-x.just": "no-lockdown:\n    bash /usr/share/bazzite/unset.sh\n",
                                                           "usr/share/bazzite/unset.sh": "#!/bin/bash\nrpm-ostree kargs --delete=lockdown=integrity\n"},
    "option name from a variable": {"usr/bin/fix": "#!/bin/bash\nOP=delete\nrpm-ostree kargs --$OP=lockdown=integrity\n"},
    "justfile imported from outside": {JUST + "80-y.just": 'import "/usr/share/bazzite/extra.just"\n',
                                      "usr/share/bazzite/extra.just": "no-lockdown:\n    rpm-ostree kargs --delete=lockdown=integrity\n"},
    "unit in /etc/systemd/system": {"etc/systemd/system/unlock.service": "[Service]\nType=oneshot\nExecStart=/usr/bin/rpm-ostree kargs --delete=lockdown=integrity\n"},
    "user unit": {"usr/lib/systemd/user/unlock.service": "[Service]\nExecStart=/usr/bin/pkexec /usr/bin/rpm-ostree kargs --delete=lockdown=integrity\n"},
    "python outside tuned": {"usr/lib/python3.14/site-packages/hhd/kargs.py": 'import subprocess\nsubprocess.run("rpm-ostree kargs --delete=lockdown=integrity", shell=True)\n'},
    "plain case, control": {"usr/bin/fix": "#!/bin/bash\nrpm-ostree kargs --delete=lockdown=integrity\n"},
}

@pytest.mark.parametrize("name", CASES)
def test_case(tmp_path, name):
    root = t.words_root(tmp_path)
    for f, text in CASES[name].items():
        (root / f).parent.mkdir(parents=True, exist_ok=True); (root / f).write_text(text)
    found = t.rc.check(root)
    print(name, "->", found)
    assert found, f"{name}: NOT FOUND by rollback-check"
