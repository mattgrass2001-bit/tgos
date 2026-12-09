"""PROVER ADAPTATION of review/experiments2.py (minimal): pair GRUB's 'grub_cmd: linux' event with the rewritten
kernel_cmdline (the fixed verifier's label-independent PCR 8 grammar requires it, as a real GRUB produces both from the
same argv), and give the remote EvalContext the IMA boot_aggregate seal state a real verifier would compute
('ok' for these PRE-boot scenarios, 'mismatch' for the post-boot append U1)."""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "experiments2.py"
s = p.read_text(encoding="utf-8")
BS = "\\"
reps = [
    ('    evs[i] = lb.mk(8, tcg.EV_IPL, b"kernel_cmdline: " + measured_cmdline.encode() + b"' + BS + 'x00", measured_cmdline.encode())\n'
     '    return evs\n',
     '    evs[i] = lb.mk(8, tcg.EV_IPL, b"kernel_cmdline: " + measured_cmdline.encode() + b"' + BS + 'x00", measured_cmdline.encode())\n'
     '    argv = _ARGV_OF.get(measured_cmdline)\n'
     '    if argv is not None:   # PROVER ADAPTATION: the paired GRUB \'linux\' command (same argv)\n'
     '        j = max(k for k in range(i) if evs[k].pcr == 8 and evs[k].text().startswith("grub_cmd: linux "))\n'
     '        body = ("linux " + " ".join(argv)).encode()\n'
     '        evs[j] = lb.mk(8, tcg.EV_IPL, b"grub_cmd: " + body + b"' + BS + 'x00", body)\n'
     '    return evs\n'),
    ('def with_cmdline(events, measured_cmdline):\n',
     '# PROVER ADAPTATION (2026-12-03): see patch_experiments2.py\n'
     'SEAL = "ok"\n'
     '_ARGV_OF = {}\n'
     '_orig_grub_cmdline = kparse.grub_cmdline\n\n\n'
     'def _grub_cmdline(argv):\n'
     '    m = _orig_grub_cmdline(argv)\n'
     '    _ARGV_OF[m] = list(argv)\n'
     '    return m\n\n\n'
     'kparse.grub_cmdline = _grub_cmdline\n\n\n'
     'def with_cmdline(events, measured_cmdline):\n'),
    ('                          mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)\n',
     '                          mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv, boot_seal=SEAL)\n'),
    ('                      mok_binding=measured.bind_mok_variables(mb, GEN.mokv), mok_variables=GEN.mokv)\n',
     '                      mok_binding=measured.bind_mok_variables(mb, GEN.mokv), mok_variables=GEN.mokv, boot_seal=SEAL)\n'),
    ("IO-1={by['IO-1'].status:5} K-6={by['K-6'].status:5}",
     "IO-1={by['IO-1'].status:5} K-6={by['K-6'].status if 'K-6' in by else 'absent':5}"),
    ('run(UKI, mbU, FORGED, show=("MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1"))\n',
     'SEAL = "mismatch"  # PROVER ADAPTATION: post-boot extension -> the real boot_aggregate disagrees with the forged replay\n'
     'run(UKI, mbU, FORGED, show=("MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1"))\n'
     'SEAL = "ok"\n'),
]
for old, new in reps:
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched", p)
