import sys; sys.path.insert(0, "/tmp/e261/wt/tests")
from test_verify_result_require import *

def test_tpm1_fail_still_passes_require_pass(tmp_path, capsys):
    res = result("not_met", "untrusted", checks=[check("PM-1"), check("K-10"), check("TPM-1", "fail", "tpm")])
    code, out = run(capsys, write(tmp_path, res), *PIN, "--require-pass", "PM-1", "--require-pass", "K-10")
    print(out); assert code == 0

def test_long_text(tmp_path, capsys):
    res = result("met", "physical", checks=[check("K-10", "x"*5000)])
    code, out = run(capsys, write(tmp_path, res), *PIN, "--require-pass", "K-10"); print(len(out)); assert len(out) < 400

def test_nonstring_id_dict_unhashable(tmp_path, capsys):
    res = result(checks=[{"id": {"a":1}, "status":"pass","basis":"tpm"}, check("K-10")])
    res["verdicts"]["hardware_trust"] = ["x"]
    code, out = run(capsys, write(tmp_path, res), *PIN, "--require-pass", "K-10", "--require-met"); print(out); assert code == 1
