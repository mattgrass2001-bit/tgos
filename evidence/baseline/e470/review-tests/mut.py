import subprocess,sys
from pathlib import Path
R=Path('/tmp/scratch470/review-tests/tree')
M=[('own-judge accepts met_on_virtual_tpm','src/tgos/cli.py','    if own["state"] != "met":','    if own["state"] == "not_met":'),
('unicode digits','src/tgos/cli.py','r"[1-9][0-9]{0,3}", text)','r"[1-9]\\d{0,3}|\\d", text)'),
('non-str id crashes','src/tgos/policy/baseline.py','isinstance(d.get("id"), str):','d.get("id") is not None:'),
('signed version None accepted','src/tgos/cli.py','signed.get("version") != version:','signed.get("version", version) != version:'),
('criteria list emptied of note','src/tgos/policy/baseline.py','"note": baseline.note}','"note": ""}'),
]
for n,f,o,new in M:
    p=R/f; s=p.read_text(); assert s.count(o)==1,n; p.write_text(s.replace(o,new))
    r=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests/test_baseline.py','tests/test_verify_result_require.py'],cwd=R,env={'PYTHONPATH':'src','PYTHONDONTWRITEBYTECODE':'1','PATH':'/usr/bin:/bin'},capture_output=True,text=True)
    p.write_text(s); print(n,'SURVIVES' if r.returncode==0 else 'caught',r.stdout.strip().splitlines()[-1])
