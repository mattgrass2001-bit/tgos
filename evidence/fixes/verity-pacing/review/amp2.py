import importlib.machinery,importlib.util,os,random,subprocess,sys,threading,time,json
from pathlib import Path
prog="/tmp/review-e269/copy/image/files/usr/libexec/tgos/tgos-verity-migrate"
l=importlib.machinery.SourceFileLoader("v",prog);s=importlib.util.spec_from_loader("v",l);m=importlib.util.module_from_spec(s);l.exec_module(m)
W=Path("/tmp/review-e269/work");img,mnt=W/"a.img",W/"mnt"
def sh(*a): return subprocess.run(a,check=True,capture_output=True,text=True).stdout.strip()
class No:
    def __init__(s,fd): s.syncs,s.waited,s.off=0,0.0,None
    def tick(s): pass
N=int(sys.argv[1]);ATTR=os.urandom(int(sys.argv[2]))
def st(d,n):
    fd=os.open(n,os.O_RDONLY,dir_fd=d)
    while os.read(fd,1<<20): pass
    os.setxattr(fd,"user.x",ATTR);os.close(fd);return "enabled"
def one(paced,writer):
    img.unlink(missing_ok=True);sh("truncate","-s","12G",str(img));sh("mkfs.btrfs","-q","-f",str(img));mnt.mkdir(exist_ok=True)
    sh("mount","-o","loop",str(img),str(mnt))
    try:
        r=random.Random(1);o=mnt/"repo/objects"
        for i in range(N):
            d=o/f"{i%256:02x}"
            if i<256:d.mkdir(parents=True)
            (d/(f"{r.getrandbits(128):062x}.file")).write_bytes(os.urandom(min(int(r.lognormvariate(8.5,1.3)),4<<20)))
        os.sync();Path("/proc/sys/vm/drop_caches").write_text("3\n")
        dev=os.path.basename(sh("findmnt","-no","SOURCE",str(mnt)))
        wr=lambda:int(Path(f"/sys/block/{dev}/stat").read_text().split()[6])*512
        stop=threading.Event();put=[0];dm=[0]
        def smp():
            while not stop.wait(.1): dm[0]=max(dm[0],m.system_dirty())
        ts=[threading.Thread(target=smp)]
        code="import os,sys,time\nb=os.urandom(1<<20)\nf=open(sys.argv[1],'wb',0)\nwhile f.tell()<3000<<20:\n f.write(b);time.sleep(0.01)\n"
        child=subprocess.Popen([sys.executable,"-I","-c",code,str(mnt/"dl")]) if writer else None
        rem=[]
        def pr():
            while not stop.wait(1.0):
                t=time.monotonic();subprocess.run(["mount","-o","remount,rw",str(mnt)],capture_output=True);rem.append(time.monotonic()-t)
        ts.append(threading.Thread(target=pr))
        b=wr()
        for t in ts:t.start()
        t0=time.monotonic();c=m.enable_objects(mnt/"repo",st,m.Pacer if paced else No);el=time.monotonic()-t0
        stop.set()
        if child:
            put[0]=(mnt/"dl").stat().st_size>>20;child.kill();child.wait()
        for t in ts:t.join()
        os.sync()
        tot=wr()-b
        print(json.dumps(dict(N=N,attr=len(ATTR),paced=paced,writer=writer,walk_s=round(el,1),syncs=c["syncs"],sync_s=c["sync_s"],written_mib=tot>>20,writer_mib=put[0],dirty_max=dm[0]>>20,remount_max=round(max(rem,default=0),2))),flush=True)
    finally:
        sh("umount",str(mnt));img.unlink()
for wrt in (False,True):
    for p in (False,True): one(p,wrt)
