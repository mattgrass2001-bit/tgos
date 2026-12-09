"""Prover: FF3-4 on the GENUINE MokManager boot vector (tests/vectors/fc45-mokmanager) through the real Verifier, plus
the PCR 4 application list, to check what MB-2/K-1 say about it (and which PCR 4 index they call GRUB)."""
import tempfile
from pathlib import Path
import test_ima_seal as S
from tgos.eventlog import tcg
from tgos.policy import measured
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

work = Path(tempfile.mkdtemp(prefix='ff34-'))
tpm = S.SimTPM(work); trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, 'virtual', label='prover')
h = (tpm, Verifier(trust, S.WK, work / 'state'))
for vm in ('fc45-mokmanager', 'fc45-generic'):
    raw = S.raw_log(vm)
    mb = measured.interpret(tcg.parse(raw), bound_pcrs=set(range(10)) | {14})
    print(f'=== {vm}: PCR 4 applications ' + ', '.join(f'#{a.index} {a.path.split(chr(92))[-1] or a.type_name} {a.sha256[:12]}' for a in mb.boot_apps))
    res = S.appraise(h, vm, raw, S.quoted_pcrs(vm), S.raw_ima(vm))
    c = S.by_id(res); v = res['verdicts']['eac_linux_v2_platform_requirements']
    print(f'    verdict {v["state"]} failing={v["failing"]} unverified={v["unverified"]}')
    for i in ('MB-2', 'K-1', 'SB-2'):
        print(f'    {i} {c[i]["status"]}: {c[i]["detail"][:420]}')
