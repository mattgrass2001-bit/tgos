"""(Copy of the prover's tools/keyfile.py; only the scratch folder differs.) Attacks on tgos.bootentries.sync_key_file with a real mount at <boot>/efi. usage: keyfile.py <tree> <case>"""
import os, sys, stat, pathlib, subprocess, threading, time
tree = pathlib.Path(sys.argv[1]); case = sys.argv[2]
sys.path.insert(0, str(tree / "src"))
from tgos import bootentries as be
W = pathlib.Path("/tmp/menu-eng/mnt"); boot = W / "boot"; esp = boot / "efi"; root = W / "root"
def der(body): return b"\x30\x82" + len(body).to_bytes(2, "big") + body
CERT, OTHER = der(b"ublue kernel " * 110), der(b"someone else " * 110)
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
def setup(size="1m"):
    sh("umount", "-l", str(esp)); esp.mkdir(parents=True, exist_ok=True)
    r = sh("mount", "-t", "tmpfs", "-o", f"size={size}", "tmpfs", str(esp)); assert r.returncode == 0, r.stderr
    c = root / "usr/etc/pki/akmods/certs/akmods-ublue.der"; c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(CERT)
def show(res): print("result:", res)
def ls(): print("ESP:", sorted((p.name, stat.filemode(p.lstat().st_mode), p.lstat().st_size) for p in esp.iterdir()))
if case == "symlink-at-tmp":
    setup(); victim = W / "victim.txt"; victim.write_bytes(b"precious data\n")
    os.symlink(victim, esp / "TGOS-KERNEL-KEY.tmp")
    show(be.sync_key_file(boot, [root])); ls()
    print("victim now:", victim.read_bytes()[:20], "len", victim.stat().st_size, "(was b'precious data\\n')")
elif case == "dir-at-tmp":
    setup(); (esp / "TGOS-KERNEL-KEY.cer").write_bytes(OTHER); (esp / "TGOS-KERNEL-KEY.tmp").mkdir()
    for _ in range(2): show(be.sync_key_file(boot, [root]))
    print("key file is the image's cert:", (esp / "TGOS-KERNEL-KEY.cer").read_bytes() == CERT); ls()
elif case == "full-with-other":
    setup("64k"); (esp / "TGOS-KERNEL-KEY.cer").write_bytes(OTHER)
    filler = esp / "filler"
    fd = os.open(filler, os.O_WRONLY | os.O_CREAT)
    try:
        while True: os.write(fd, b"\0" * 512)
    except OSError as e: print("filled:", e.strerror)
    os.close(fd)
    show(be.sync_key_file(boot, [root]))
    print("key file is the image's cert:", (esp / "TGOS-KERNEL-KEY.cer").read_bytes() == CERT,
          "| still the other cert:", (esp / "TGOS-KERNEL-KEY.cer").read_bytes() == OTHER); ls()
elif case == "fifo-at-key":
    setup(); os.mkfifo(esp / "TGOS-KERNEL-KEY.cer")
    t = threading.Thread(target=lambda: show(be.sync_key_file(boot, [root])), daemon=True); t0 = time.time(); t.start(); t.join(10)
    print(f"sync_key_file still running after {time.time()-t0:.1f}s:", t.is_alive())
elif case == "efi-symlink":
    sh("umount", "-l", str(esp)); real = W / "realesp"; real.mkdir(exist_ok=True)
    sh("mount", "-t", "tmpfs", "tmpfs", str(real))
    if esp.is_symlink(): esp.unlink()
    elif esp.exists(): esp.rmdir()
    esp.symlink_to(real); c = root / "usr/etc/pki/akmods/certs/akmods-ublue.der"; c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(CERT)
    show(be.sync_key_file(boot, [root])); print("file written:", (real / "TGOS-KERNEL-KEY.cer").exists())
    esp.unlink(); sh("umount", "-l", str(real))
elif case == "concurrent":
    setup(); stop = time.time() + 20; seen = {}; fails = []; lock = threading.Lock()
    def watcher():
        while time.time() < stop:
            try: d = (esp / "TGOS-KERNEL-KEY.cer").read_bytes()
            except FileNotFoundError: d = None
            k = "absent" if d is None else ("CERT" if d == CERT else f"OTHER len={len(d)}")
            with lock: seen[k] = seen.get(k, 0) + 1
    def deleter():
        while time.time() < stop:
            try: (esp / "TGOS-KERNEL-KEY.cer").unlink()
            except FileNotFoundError: pass
            time.sleep(0.001)
    def runner():
        n = 0
        while time.time() < stop:
            r = be.sync_key_file(boot, [root]); n += 1
            if r["state"] not in ("written", "current"):
                with lock: fails.append(r)
    ts = [threading.Thread(target=f) for f in (watcher, deleter, runner, runner, runner)]
    [t.start() for t in ts]; [t.join() for t in ts]
    print("contents seen at the key file's name:", seen); print("runs not written/current:", len(fails), fails[:2])
    ls()
elif case == "dir-at-key-name":          # added by the engineer (the prover's log has this case, its tool not)
    setup(); (esp / "TGOS-KERNEL-KEY.cer").mkdir()
    for _ in range(2): show(be.sync_key_file(boot, [root]))
    print("ESP:", [p.name for p in esp.iterdir()], "is dir:", (esp / "TGOS-KERNEL-KEY.cer").is_dir())
sh("umount", "-l", str(esp))
