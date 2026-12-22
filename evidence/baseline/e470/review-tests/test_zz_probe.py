import test_baseline as t, test_ima_seal as seal
from pm2_support import enforcement_ok

def test_probe(tmp_path):
    for extra in (True, False):
        d = tmp_path / str(extra)
        tpm=t.QNTPM(d/'tpm'); tr=t.ekcert.TrustStore(); tr.add_file(tpm.ca_path,'physical',label='x')
        v=t.service.Verifier(tr,seal.WK,d/'state')
        log,ima,pcrs,body=seal.protected_boot()
        rt={**seal.protected_runtime(body),**enforcement_ok(body)}
        rt.update(virtualization='kvm', cpu_flags=['fpu'], selinux='permissive')
        if extra: rt['proc_cmdline'] += ' extra=1'
        r=v.appraise(*seal.evidence_body((tpm,v),'fc45-generic',log,pcrs,ima,runtime=rt))['result']
        print({c['id']:c['status'] for c in r['checks'] if c['id'] in ('MB-3','VIRT-1','CPU-1','K-7','PM-2')},
              r['verdicts']['tgos_baseline_v1']['state'], r['verdicts']['tgos_baseline_v1']['reasons'])
