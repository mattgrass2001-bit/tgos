import sys, tempfile, gzip
from pathlib import Path
sys.path[:0]=["/tmp/review2-e268/src","/tmp/review2-e268/tests"]
import test_initramfs_contents as t
from tgos.policy import initramfs as ir
tmp=Path(tempfile.mkdtemp(dir="/tmp/review2-e268-work"))
F,L,D=t.FILE,t.LINK,t.DIR
S=ir.UNITS
def run(label, extra):
    try: print(label, "->", t.problems(tmp, t._with(t.good_tree(), extra)) or "PASS")
    except Exception as e: print(label,"EXC",type(e).__name__,e)
crash=b"[Manager]\nCrashAction=freeze\n"
run("conf trailing backslash at EOF", {"usr/lib/systemd/system.conf.d/zz.conf": b"[Manager]\nCrashAction=freeze\\"})
run("conf trailing backslash + nl", {"usr/lib/systemd/system.conf.d/zz.conf": b"[Manager]\nCrashShell=yes \\\n"})
run("BOM", {"usr/lib/systemd/system.conf.d/zz.conf": b"\xef\xbb\xbf[Manager]\nCrashShell=yes\n"})
run("symlinked dropin dir", {"etc/systemd/system/emergency.service.d":"/usr/share/x", "usr/share/x/zz.conf": b"[Service]\nExecStartPre=\n"})
run("symlinked type dropin dir", {f"{S}/service.d":"/usr/share/x", "usr/share/x/zz.conf": b"[Unit]\nConditionPathExists=/no\n"})
run("symlinked conf.d dir", {"etc/systemd/system.conf.d":"/usr/share/c", "usr/share/c/zz.conf": crash})
run("symlinked unit dir", {"usr/local/lib/systemd/system":"/usr/share/u", "usr/share/u/emergency.service": b"[Service]\nExecStart=/bin/sh\n"})
run("symlinked etc/systemd", {"etc/systemd/system.conf.d":"../../usr/share/c", "usr/share/c/zz.conf": crash})
run("empty base unit (mask)", {f"{S}/emergency.service": b""})
run("empty base barrier unit", {f"{S}/systemd-pcrphase-initrd.service": b""})
run("empty /etc .wants regular file", {"etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service": b""})
run("masked sysinit.target", {"etc/systemd/system/sysinit.target":"/dev/null"})
run("masked initrd-root-fs.target", {"etc/systemd/system/initrd.target":"/dev/null"})
run("target dropin", {"etc/systemd/system/sysinit.target.d/x.conf":b"[Unit]\nRefuseManualStart=no\n"})
run(".conf dir in conf.d", {"usr/lib/systemd/system.conf.d/zz.conf/a":b"x"})
run("interp rel", {})
# linked unit (target outside search path) with dropins
run("alias name via higher dir link", {"etc/systemd/system/foo.service":f"/{S}/emergency.service", "etc/systemd/system/foo.service.d/x.conf":b"[Service]\nExecStartPre=\n"})
run("alias of alias", {f"{S}/a.service":"b.service", f"{S}/b.service":"emergency.service", f"{S}/a.service.d/x.conf":b""})
run("hidden conf", {"etc/systemd/system.conf.d/.zz.conf": crash})
run("hidden dropin", {f"{S}/emergency.service.d/.zz.conf": b""})
