import sys, json
sys.path.insert(0,'/tmp/scratch470/review-tests/tree/src'); sys.path.insert(0,'/tmp/scratch470/review-tests/tree/tests')
from pathlib import Path
import test_baseline as t
from tgos import cli
from tgos.policy import baseline as b
d=Path('/tmp/scratch470/review-tests/p'); d.mkdir(exist_ok=True)
def go(label,res):
    rc=cli.main(['verify-result',t.write(d,res),'--public-key',t.PUB,'--require-baseline','1']); print(label,'->',rc)
m=t.meeting()
for hw in ('virtual','untrusted',None):
    r=t.result(m); r['verdicts']['hardware_trust']=hw; go(f'hardware_trust={hw}',r)
for ver in (True,1.0):
    r=t.result(m); r['verdicts']['tgos_baseline_v1']['version']=ver; go(f'version={ver!r}',r)
extra=[t.check('MB-3','fail','runtime'),t.check('VIRT-1','warn','runtime'),t.check('CPU-1','fail','runtime'),t.check('K-7','fail','runtime')]
r=t.result([c for c in m if c['id']!='K-7']+extra); go('MB-3/CPU-1/K-7 fail, VIRT-1 warn',r)
for f in ['evidence/physical/first-start-0.1.8-2026-12-16/attest/attest-protected.cleaned.json','evidence/physical/attest-dev-2026-12-16/attest-protected.cleaned.json']:
    j=json.load(open('/tmp/wt-470/'+f)); x=j.get('result',j); v=b.judge(x['checks']); print(f.split('/')[2],v['state'],v['reasons'])
