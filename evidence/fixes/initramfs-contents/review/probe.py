import sys, gzip, tempfile, pathlib
sys.path[:0]=["/tmp/review-e268/work/src","/tmp/review-e268/work/tests"]
import test_initramfs_contents as t
ir=t.ir
F,L=t.FILE,t.LINK
tmp=pathlib.Path(tempfile.mkdtemp(dir="/tmp/review-e268"))
def run(label, extra=None, drop=()):
    tree=t.good_tree()
    for d in drop: tree.pop(d)
    for k,v in (extra or {}).items():
        tree[k]=(F|0o644,v) if isinstance(v,bytes) else (L|0o777,v.encode())
    p=t.problems(tmp,tree)
    print(f"{'PASS' if not p else 'STOP'}  {label}  {p[:2]}")
U="usr/lib/systemd/system"; E="etc/systemd/system"
off=b"[Unit]\nConditionPathExists=/nonexistent\n"
run("type drop-in service.d", {U+"/service.d/zz.conf":off})
run("type drop-in etc service.d", {E+"/service.d/zz.conf":b"[Service]\nExecStartPre=\n"})
run("emergency: later drop-in resets ExecStartPre", {U+"/emergency.service.d/zz.conf":b"[Service]\nExecStartPre=\n"})
run("emergency: /etc same-name drop-in masks cap", {E+"/emergency.service.d/tgos-pcr-cap.conf":"/dev/null"})
run("rescue: /run same-name empty", {"run/systemd/system/rescue.service.d/tgos-pcr-cap.conf":b""})
run("dracut- prefix drop-in", {U+"/dracut-.service.d/zz.conf":b"[Service]\nExecStartPre=\n"})
run("pcrphase-initrd: /etc same name", {E+"/systemd-pcrphase-initrd.service.d/tgos-protected.conf":b""})
run("pcrphase-initrd: later drop-in", {U+"/systemd-pcrphase-initrd.service.d/zz.conf":off})
run("pcrphase-initrd masked", {E+"/systemd-pcrphase-initrd.service":"/dev/null"})
run("systemd- prefix drop-in", {U+"/systemd-.service.d/zz.conf":off})
run("symlinked conf drop-in CrashShell=yes", {"etc/systemd/system.conf.d/zz.conf":"/usr/share/x.conf","usr/share/x.conf":b"[Manager]\nCrashShell=yes\n"})
run("symlinked main conf freeze, ours emptied", {"etc/systemd/system.conf":"/usr/share/x.conf","usr/share/x.conf":b"[Manager]\nCrashAction=freeze\n"})
run("CrashReboot=no later", {U+".conf.d/x":b"", "usr/lib/systemd/system.conf.d/zz.conf":b"[Manager]\nCrashReboot=no\n"})
run("CrashShell=false (same meaning)", {"usr/lib/systemd/system.conf.d/zz.conf":b"[Manager]\nCrashShell=false\n"})
run("main conf in usr/local/lib", {"usr/local/lib/systemd/system.conf":b"[Manager]\nCrashAction=freeze\n"})
run("wants masked in etc, good in usr", {E+"/sysinit.target.wants/tgos-rawio-lock.service":"/dev/null", U+"/sysinit.target.wants/tgos-rawio-lock.service":"../tgos-rawio-lock.service"})
run("system.control replace", {"etc/systemd/system.control/tgos-rawio-lock.service":"/dev/null"})
run("no systemd-pcrphase-initrd.service / ostree-prepare-root.service (baseline tree has none)")
run("no bash")
run("program as symlink", {"usr/bin/sleep":"coreutils"})
