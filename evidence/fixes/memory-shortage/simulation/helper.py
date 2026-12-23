"""A helper maps the same files as the game. A short shortage: the kernel takes files of both, the game reads its own back, the helper does not (it is idle). Then the game changes level and gives files back (addresses too).
Later a browser needs PART of what is really left, the helper's resident files not counted as left. Nothing runs away."""
import sys
from sim import *
HP="helper"
def run(program, seed, share_of=None, verbose=False, level=True):
    r=random.Random(seed); ram=r.choice([16384,32768]); swap=min(ram/2,16384); hot=r.uniform(.04,.09)*ram; f=share_of or r.uniform(.5,1)
    pc=base(ram, free_swap=swap*r.uniform(.03,.09), game=ram*.15, hot=hot, avail=r.uniform(.01,.03)*ram, use=bool(program), share=r.choice([.1,.3,.5]), blind=r.choice([.3,1]), module=program)
    if pc is None: return None
    g=pc.groups[G]; g.vm=ram; pc.noise=4; x={"hot":f*hot,"cold":0.0,"seen":hot,"cold_seen":0.0}; gives=hot*r.uniform(.4,.85); read=pc.read
    def patched(path):
        if path==f"{APPS}/{G}/cgroup.procs": return f"{G}\n{HP}\n"
        if path==f"/proc/{HP}/status": return f"Name:\tx\nVmSize:\t {(int(hot)+700)*1024} kB\nRssAnon:\t {100*1024} kB\nRssFile:\t {int((x['hot']+x['cold'])*1024)} kB\nRssShmem:\t 0 kB\n"
        return read(path)
    pc.read=patched; T=24+r.random()*2; st={}
    def follow(pc):
        if g.hot<x["seen"]-1e-6 and not st.get("now"): x["hot"]*=g.hot/x["seen"]                # the kernel took a page: it is gone for both
        if g.cold<x["cold_seen"]-1e-6: x["cold"]*=g.cold/x["cold_seen"]
        if level and pc.t>=T and not st.get("level"):
            st["level"]=1; part=gives/hot; y=max(g.hot-(hot-gives),0); x["cold"]+=x["hot"]*part; x["hot"]*=1-part; g.cold+=y; g.hot-=y; g.want_hot=hot-gives; g.vm=ram-gives
        x["seen"]=g.hot; x["cold_seen"]=g.cold
    pc.hooks.append(follow)
    left0=pc.truth(); pc.outside_todo=[(10,13,left0+hot*r.uniform(.4,.8)),(14,15,-(left0+hot*.8))]
    pc.outside_todo[1]=(14,15,-pc.outside_todo[0][2])
    wait=r.choice([5,20,60]); seconds,part=r.choice([4,8,15]),r.uniform(.4,.95); note={}
    def browser(pc):
        left=pc.truth(pc.groups[B])-x["cold"]; note.update(left=round(left),needs=round(left*part),hot=round(g.hot),want=round(g.want_hot),helper=round(x["hot"]+x["cold"]))
        if program: l=pc.last; note["missed"]=round((l.missed if not isinstance(l.missed,dict) else sum(l.missed.values()))/MIB)
        pc.groups[B].todo=[(pc.t,pc.t+seconds,left*part)]
    pc.hooks.append(at(T+wait,browser)); pc.run(T+wait+seconds+15,seed)
    return pc, B in pc.ended, note, (ram,round(hot),round(gives),round(f,2),wait,seconds)
n = int(sys.argv[1])
for program in [*sys.argv[2:], None]:
    ended, ex, k, hung = 0, [], 0, 0
    for seed in range(n):
        y = run(program, seed)
        if y is None: continue
        k += 1; hung += y[0].lost_time
        if y[1]: ended += 1; ex.append((seed, y[2], y[3], y[0].ended[B][:2]))
        assert G not in y[0].ended or program is None, seed
    print(program and program.rsplit("/")[-1], "browser ended in", ended, "of", k, "; game under half of its files for", round(hung, 1), "s in all", flush=True)
    for e in ex[:4]: print("   ", e)
