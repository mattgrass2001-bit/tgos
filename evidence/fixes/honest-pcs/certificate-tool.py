"""What tpm2_getekcertificate writes with and without -x, for a TPM that stores a certificate for its ECC key only (KI-542, D-468).

A software TPM and a web service on this machine stand in for the chip and its maker. Run from the repository's root, with the version of the tool to look
at first in PATH:  PYTHONPATH=src:tests python3 -m pytest -q -s -p no:cacheprovider evidence/fixes/honest-pcs/certificate-tool.py
The output of the image's 5.8 and of 5.6 is in certificate-tool.txt. For 5.8 the unpacked base (tools/unpack-base.py) was used, through chroot."""
import base64
import json
import os
import subprocess

import test_maker_certificate_service as T

from tgos.agent import agent

pc, maker = T.pc, T.maker


def test_look(pc, tmp_path, monkeypatch):
    pc._tool("tpm2_nvread", "0x01c00002", "-o", str(tmp_path / "nv"))
    certificate = agent._first_der((tmp_path / "nv").read_bytes())
    pc._tool("tpm2_nvundefine", "-C", "p", "0x01c00002")                          # the certificate for the RSA key; the one for the ECC key stays
    pc.state_file()
    w = tmp_path / "w"
    w.mkdir()
    for name, value in (("PATH", f"{pc.base}/tools:{os.environ['PATH']}"), ("TPM2TOOLS_TCTI", pc.tcti), ("no_proxy", "127.0.0.1")):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(agent, "STATE", tmp_path / "var")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none")
    agent.prepare_keys(w)
    web = T.Web()
    sent = base64.urlsafe_b64encode(certificate).decode().replace("=", "%3D")
    web.answers = {"INTC": json.dumps({"pubhash": "x", "certificate": sent}, separators=(",", ":")).encode(), "AMD": certificate}
    print("\n" + subprocess.run(["tpm2_getekcertificate", "--version"], cwd=w, capture_output=True, text=True).stdout.strip())
    for who, letter in (("INTC", "i"), ("AMD", "a")):
        for name, extra in (("without -x", []), ("with -x", ["-x"])):
            (w / "o").unlink(missing_ok=True)
            r = subprocess.run(["tpm2_getekcertificate", *extra, "-E", letter, "-u", "ek.pub", "-o", "o", f"{web.url}/{who}/"], cwd=w, capture_output=True, text=True)
            raw = (w / "o").read_bytes() if (w / "o").exists() else b""
            print(f"{who:5}{name:11} exit code {r.returncode}, {len(raw)} bytes, the agent reads the certificate: {agent._sent_certificate(raw) == certificate}")
