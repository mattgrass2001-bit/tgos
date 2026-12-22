"""vramfull.py's whole run in the cloud container: Weston, lavapipe, a made-up /sys. Weston is stopped for 1.2 s in turns A.

    python3 evidence/fixes/vram-full/container-run/run.py EMPTY_FOLDER OUT        from the repository's root
"""
import os, signal, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, "bench")
import vramfull
R="drm/0000:03:00.0/vram"; FULL=768<<20
root=Path(sys.argv[1]); out=Path(sys.argv[2])
def w(p,t): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(t)
dev=root/"sys/devices/0000:03:00.0"
w(dev/"mem_info_vram_total",str(4<<30)); w(dev/"mem_info_vram_used",str(730<<20)); w(dev/"mem_info_gtt_used","0")
(root/"sys/class/drm/card0").mkdir(parents=True); (root/"sys/class/drm/card0/device").symlink_to(dev)
w(root/"sys/fs/cgroup/dmem.capacity",f"{R} {FULL}\n")
u=root/"sys/fs/cgroup/user.slice/user-0.slice/user@0.service"
for g,l,c in (("session.slice",0,5<<20),("session.slice/plasma-kwin_wayland.service",0,5<<20),("app.slice",FULL,0)): w(u/g/"dmem.low",f"{R} {l}\n"); w(u/g/"dmem.current",f"{R} {c}\n")
w(root/"proc/meminfo","MemAvailable: 12000000 kB\n")
pc=vramfull.Pc(str(root),0)
os.environ.update(XDG_RUNTIME_DIR="/tmp/xdg",WAYLAND_DISPLAY="wl-e",VK_ICD_FILENAMES="/opt/lavapipe/lvp_icd.json")
wes=subprocess.Popen(["weston","--backend=headless","--renderer=pixman","--socket=wl-e","--width=800","--height=600"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1.5)
def scope(name,prog,*a):
    # The tool reads the memory limit back for both of its programs.
    g=pc.app/f"{name}.scope"; w(g/"memory.max",str(vramfull.PROGRAM_CAP))
    if prog.endswith("vkload"):
        w(g/"dmem.low",f"{R} 0\n"); w(g/"dmem.current",f"{R} 1\n"); a=(*a,"--software","--touch","1")
        if pc.low(pc.session)==0:
            def stop(): time.sleep(4); wes.send_signal(signal.SIGSTOP); time.sleep(1.2); wes.send_signal(signal.SIGCONT)
            threading.Thread(target=stop,daemon=True).start()
    return [sys.executable,"-m",prog,*a]
vramfull.scope=scope; vramfull.count_messages=lambda a,b:{k:0 for k in vramfull.MESSAGES}
try: vramfull.run(pc,out,2,7,64)
finally: wes.terminate()
