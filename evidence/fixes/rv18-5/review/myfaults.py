import os, shutil, subprocess, sys
from pathlib import Path
REPO=Path("/tmp/rv185-review/repo"); OUT=Path("/tmp/rv185-review/mf")
FILES=["tests/test_bootpath_r4.py","tests/test_audit_policy.py","tests/test_round4c.py","tests/test_verdict_r4b.py","tests/test_image_runtime.py"]
M="src/tgos/policy/measured.py"; C="src/tgos/policy/cmdline.py"
F=[("G1 marker after kernel -> not post-boot",M,"if bp.kernel is not None and idx > bp.kernel.index:","if False and bp.kernel is not None and idx > bp.kernel.index:"),
("G2 pre-shim apps ignored",M,"    if shim_pos:\n        bp.preboot = apps[:shim_pos]","    if False:\n        bp.preboot = apps[:shim_pos]"),
("G3 iommu_weakening returns []",C,"def iommu_weakening(cmd: KernelCmdline) -> list[str]:","def iommu_weakening(cmd: KernelCmdline) -> list[str]:\n    return []\n\ndef _unused_iw(cmd):"),
("G4 kernel_loads!=1 not an anomaly",M,"if mb.bootloader != \"grub\" or mb.kernel_loads != 1:","if mb.bootloader != \"grub\":"),
]
env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
for n,rel,old,new in F:
    w=OUT/"w"; shutil.rmtree(w,ignore_errors=True); w.mkdir(parents=True)
    shutil.copytree(REPO/"src",w/"src"); os.symlink(REPO/"data",w/"data")
    p=w/rel; t=p.read_text(); assert t.count(old)==1,(n,t.count(old)); p.write_text(t.replace(old,new))
    env["PYTHONPATH"]=str(w/"src")
    r=subprocess.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider",*FILES],cwd=REPO,env=env,capture_output=True,text=True)
    fl=[l for l in r.stdout.splitlines() if l.startswith("FAILED ")]
    f18=[l for l in fl if "0.1.8" in l]; f11=[l for l in fl if "0.1.1" in l]; other=[l for l in fl if l not in f18 and l not in f11]
    print(n,"|",r.stdout.strip().splitlines()[-1],"| 0.1.8:",len(f18),"0.1.1:",len(f11),"unparam:",len(other))
    for l in other[:5]: print("   ",l[:150])
    # test names failing on 0.1.1 but not 0.1.8
    s=lambda L:{l.split("::")[1].split("[")[0] for l in L}
    print("   only-0.1.1 test fns:",sorted(s(f11)-s(f18))[:8])
