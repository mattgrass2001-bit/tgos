#!/usr/bin/env python3
"""tools/update-keys.py `make` and `check` with the Python and skopeo of an unpacked base (tools/unpack-base.py), on a real terminal (E-700, E-703, E-706). As root, in a throw-away machine:

  terminal.py SCRATCH-FOLDER UNPACKED-BASE

First `make` for two sticks, then `make --one-stick` and `copy`. A window of 80 columns. Two loop-mounted file systems stand for the sticks. They are really taken away and mounted again when the program asks for it. "gh" is a stand-in that writes down what it is asked, and has a secret TGOS_SIGNING_KEY.
Every key is made here. A copy of the program takes a loop device for a USB stick (`usb_disk()` looks for "/usb" in the device's path), and the addresses of GitHub's files and images are a small server
here that has no file, and one developer build with the first keys. Nothing else is changed. The answers are typed by this script. A folder stands for the cloud drive."""
import fcntl, gzip, hashlib, http.server, io, json, os, pathlib, pty, re, select, shutil, struct, subprocess, sys, tarfile, termios, threading, time, zipfile
S, B = sys.argv[1], sys.argv[2]
T, REPO = B + "/tmp/keytest", pathlib.Path(__file__).resolve().parents[3]
for d in (f"{B}/dev", f"{B}/run/media/t/SAFE", f"{B}/run/media/t/WORK", f"{B}/run/user/0", T + "/bin", T + "/home"):
    os.makedirs(d, exist_ok=True)
pathlib.Path(f"{B}/dev/null").touch()                                              # the unpacked base has no devices, and the program starts gh with an empty input
ch=lambda *a,**k: subprocess.run(["chroot",B,*a],check=True,capture_output=True,**k)
src=(REPO / "tools/update-keys.py").read_text()
assert src.count('"/usb" in str(node)')==1; src=src.replace('"/usb" in str(node)','"/loop" in str(node)')
layer=io.BytesIO(); digest=lambda b: "sha256:"+hashlib.sha256(b).hexdigest()
with tarfile.open(fileobj=layer,mode="w") as t:
    for name in ("etc/containers/policy.json","usr/share/tgos/update-rules.json","etc/pki/containers/tgos-updates.pub"): i=tarfile.TarInfo(name); i.size=2; t.addfile(i,io.BytesIO(b"{}"))
layer=gzip.compress(layer.getvalue(),mtime=0); build=json.dumps({"layers":[{"mediaType":"x.tar+gzip","digest":digest(layer)}]}).encode()
pages={"token":b'{"token": "t"}',"latest":build,digest(build):build,digest(layer):layer}
class Web(http.server.BaseHTTPRequestHandler):                                     # stands for raw.githubusercontent.com, where the project has no new keys yet, and for ghcr.io, whose newest developer build has the first ones
    def do_GET(self):
        page=pages.get(self.path.split("?")[0].rsplit("/",1)[1]); asked.append(self.path)
        if page is None: return self.send_error(404)
        self.send_response(200); self.send_header("Content-Length",str(len(page))); self.end_headers(); self.wfile.write(page)
    def log_message(self,*a): pass
asked=[]; web=http.server.ThreadingHTTPServer(("127.0.0.1",0),Web); threading.Thread(target=web.serve_forever,daemon=True).start()
for address in ("https://raw.githubusercontent.com","https://ghcr.io"): assert src.count(address)==1; src=src.replace(address,f"http://127.0.0.1:{web.server_port}")
pathlib.Path(T+"/update-keys.py").write_text(src)
pathlib.Path(T+"/bin/gh").write_text('''#!/bin/bash
cd /tmp/keytest; echo "gh ${*:1:3}" >>gh.log
case "$2" in set) cat >>gh.stdin; date -u +%FT%TZ >gh.time ;;
  list) echo "[{\\"name\\":\\"TGOS_SIGNING_KEY\\",\\"updatedAt\\":\\"2026-12-01T00:00:00Z\\"}$([ ! -f gh.time ] || echo ",{\\"name\\":\\"TGOS_DEV_SIGNING_KEY\\",\\"updatedAt\\":\\"$(cat gh.time)\\"}")]" ;; esac
'''); os.chmod(T+"/bin/gh",0o755)
sticks={"safe":(f"{S}/safe.img",f"{B}/run/media/t/SAFE"),"working":(f"{S}/work.img",f"{B}/run/media/t/WORK")}
mount=lambda k: subprocess.run(["mount","-o","loop",*sticks[k]],check=True); umount=lambda k: subprocess.run(["umount",sticks[k][1]],check=True)
for k,(img,_) in sticks.items():
    pathlib.Path(img).unlink(missing_ok=True); subprocess.run(["truncate","-s","40M",img],check=True); subprocess.run(["mkfs.ext4","-q",img],check=True); mount(k)
subprocess.run(["mount","-t","sysfs","-o","ro","sysfs",B+"/sys"],check=True)      # where the program looks up which disk a stick is
papers={}; log=open(S+"/pty.log","w")
def run(args,rules):
    pid,fd=pty.fork()
    if pid==0:
        os.chroot(B); os.chdir("/"); os.environ.clear(); os.environ.update(HOME="/tmp/keytest/home",PATH="/tmp/keytest/bin:/usr/bin",TERM="xterm",LANG="C.UTF-8")
        os.execv("/usr/bin/python3",["python3","-I",*args])
    fcntl.ioctl(fd,termios.TIOCSWINSZ,struct.pack("4H",24,80,0,0)); buf=""; end=time.time()+60
    while time.time()<end:
        if select.select([fd],[],[],1)[0]:
            try: d=os.read(fd,65536).decode(errors="replace")
            except OSError: break
            if not d: break
            buf+=d; log.write(d); log.flush()
        for pat,act in rules:
            m=re.search(pat,buf,re.S)
            if m:
                buf=buf[m.end():]; r=act(m)
                if r is not None: os.write(fd,(r+"\n").encode())
                break
    return os.waitstatus_to_exitcode(os.waitpid(pid,0)[1])
def paper(m): papers[m[1].lower()]=m[2]; return ""
def out(m): k={"SAFE":"safe","WORK":"working"}.get(m[2],m[1]); umount(k); time.sleep(1.5); mount(k)
def upload(m): shutil.copy(D+"/"+os.listdir(D)[0],T+"/cloud/"); return ""
def download(m):
    print("  files in Downloads before this download:",len(os.listdir(D))); time.sleep(0.1); n=os.listdir(T+"/cloud")[0]
    for f in os.listdir(D): os.remove(D+"/"+f)
    shutil.copy(T+"/cloud/"+n,D); return ""
answers=[(r"Type (yes|replace) and press Enter[^:]*: ",lambda m:m[1]),(r"passphrase of the (\w+) (?:stick|copy).*?\n\s{6}(\S+)\s.*?from the screen: ",paper),(r"Type it from the (?:first |second )?paper \((\w+) (?:stick|copy)\): ",lambda m:papers[m[1]].lower().replace("-"," ")),
 (r"Press Enter when it is plugged in and open: ",lambda m:""),(r"  1  (\w+) .*?nothing to look again: ",lambda m:"1"),
 (r"take the (?:NEW )?(\w+) stick (?:\((\w+)\) )?out[^\n]*plug it in again\.",out),(r"Passphrase of the (?:NEW )?(\w+) (?:stick|copy)[^:]*: ",lambda m:papers[m[1]]),(r"Send it now[^\]]*\] ",lambda m:""),
 (r"Press Enter when the upload is complete[^:]*: ",upload),(r"Press Enter when it is downloaded(?:[^)]*\) |, or type skip: )",download),(r"Type working or safe: ",lambda m:new)]
rc=run(["/tmp/keytest/update-keys.py","make"],answers)
print("Python and skopeo of the base:", ch("python3","-c","import platform;print(platform.python_version())",text=True).stdout.strip(), ch("skopeo","--version",text=True).stdout.split()[2])
print("make: exit",rc)
print("sticks:",{k:sorted(os.listdir(d+"/TGOS-update-keys")) for k,(_,d) in sticks.items()})
print("gh:",open(T+"/gh.log").read().strip(),"| secret:",len(open(T+"/gh.stdin").read()),"bytes")
doc=json.load(open(T+"/home/update-keys.json")); print("public halves:",list(doc["public"]))
for k,(_,d) in sticks.items():
    print("check",k,": exit",run([d.removeprefix(B)+"/TGOS-update-keys/update-keys.py","check"],[(r"Passphrase of the (\w+) stick, from the paper: ",lambda m:papers[m[1]])]))
print("check with the other paper: exit",run(["/run/media/t/WORK/TGOS-update-keys/update-keys.py","check"],[(r"Passphrase of the (\w+) stick, from the paper: ",lambda m:papers["safe"])]))
print("--- make --one-stick, and a new stick from the file")
D=T+"/home/Downloads"; P="/run/media/t/WORK/TGOS-update-keys/update-keys.py"
for k in sticks: shutil.rmtree(sticks[k][1]+"/TGOS-update-keys")
umount("safe"); os.remove(T+"/home/update-keys.json"); os.makedirs(D); os.makedirs(T+"/cloud"); new="working"
print("make: exit",run(["/tmp/keytest/update-keys.py","make","--one-stick"],answers))
print("asked for the newest developer build, because GitHub has a developer key from the first make:",sum(a.endswith("/latest") for a in asked),"time")
print("stick:",sorted(os.listdir(sticks["working"][1]+"/TGOS-update-keys")))
print("file:",os.listdir(T+"/cloud"),{i.filename:i.file_size for i in zipfile.ZipFile(T+"/cloud/"+os.listdir(T+"/cloud")[0]).infolist()})
F="/tmp/keytest/home/Downloads/"+os.listdir(D)[0]
print("check of the stick, and of a new download: exit",run([P,"check"],answers))
print("check of the file with the other paper: exit",run([P,"check","--keys",F],[(r"Passphrase of the (\w+) (?:stick|copy), from the paper: ",lambda m:papers["working"])]))
umount("working"); mount("safe"); old=papers["working"]
print("the stick is lost. copy of the file onto a new working stick, with the program from elsewhere: exit",run(["/tmp/keytest/update-keys.py","copy","--keys",F],answers))
N="/run/media/t/SAFE/TGOS-update-keys/"
print("new stick:",sorted(os.listdir(B+N)),"| another passphrase:",papers["working"]!=old,"| check of it, and of a new download: exit",run([N+"update-keys.py","check"],answers))
print("the old file is lost. copy of that stick onto another one: exit",(subprocess.run(["mkfs.ext4","-q","-F",sticks["working"][0]],check=True),mount("working"),run([N+"update-keys.py","copy","--keys",N],answers))[-1])
print("third stick:",sorted(os.listdir(sticks["working"][1]+"/TGOS-update-keys")))
umount("safe"); umount("working")
subprocess.run(["umount",B+"/sys"],check=True)
