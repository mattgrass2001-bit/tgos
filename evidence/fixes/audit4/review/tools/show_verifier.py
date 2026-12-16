import sys
sys.path[:0] = ["/tmp/rv-a4-report/proof-tests", "/tmp/rv-a4/tests", "/tmp/rv-a4/src"]
import importlib.util, pytest
spec = importlib.util.spec_from_file_location("rv_conftest", "/tmp/rv-a4-report/proof-tests/conftest.py")
import test_ra4_1_rescue_mode as R
import test_ima_seal as S
from test_bootpath_r4 import honest, verdict
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier
from pathlib import Path
import tempfile
work = Path(tempfile.mkdtemp())
tpm = S.SimTPM(work); trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
vfy = (tpm, Verifier(trust, S.WK, work / "state"))
for name, log in [("genuine", R.LOG), ("A-relabelled", R.form_a(**R.FORMS_A["relabelled"])),
                  ("B-http-firmware-log", R.form_b(**R.FORMS_B["http-firmware-log"]))]:
    res = honest(vfy, R.T.V018, log)
    print(name, "K-10:", S.by_id(res)["K-10"]["status"], "verdict:", verdict(res)["state"], "failing:", verdict(res)["failing"])
