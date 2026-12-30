#!/usr/bin/env python3
"""What did the slow pictures of a game wait for? Reads a recording of bench/screenpace.py watch (RESULT.trace.gz) from a PC with a graphics card of AMD's.

  jobs.py RESULT.trace.gz

It counts the pieces of work the kernel gives the copy engine (sdma, mostly changes of the page tables) between two pictures, and says which work waited for which. E-1178, KI-775."""
import gzip,os,re,collections,bisect,sys
f=gzip.open(os.path.expanduser(sys.argv[1]),"rt",errors="replace")
flip=[]; q={}; run={}; done={}; ring={}; cl={}; dep=collections.defaultdict(list); n=collections.Counter()
rx=re.compile(r"(\d+\.\d+): (\w+): (.*)")
for l in f:
    m=rx.search(l)
    if not m: continue
    t=float(m[1]); e=m[2]; a=m[3]
    if e=="drm_vblank_event_delivered": flip.append(t); continue
    if not e.startswith("drm_sched"): continue
    k=re.search(r"fence=(\d+):(\d+)",a); k=(int(k[1]),int(k[2]))
    if e=="drm_sched_job_done": done[k]=t
    elif e=="drm_sched_job_unschedulable": d=re.search(r"unsignalled fence=(\d+):(\d+)",a); dep[k].append((t,(int(d[1]),int(d[2]))))
    else:
        r=re.search(r"ring=(\S+?),",a)[1]; c=re.search(r"client_id:(\d+)",a); ring[k[0]]=r; cl[k[0]]=c[1] if c else "kernel"
        (q if e=="drm_sched_job_queue" else run)[k]=t
cnt=collections.Counter(k[0] for k in run); print("who gives the card work (context, ring, client, pieces):",[(c,ring[c],cl[c],v) for c,v in cnt.most_common(9)])
game=max((c for c in cnt if ring[c].startswith("gfx") and cl[c] not in("0","kernel")),key=lambda c:sum(done.get(k,0)-run[k] for k in run if k[0]==c and k in done)); 
vm=[c for c in cnt if c!=game and ("sdma" in ring[c])]
print("game's context",game,"; contexts on the copy engine",[(c,cl[c],cnt[c]) for c in vm])
bl=collections.Counter(); blt=collections.defaultdict(float)
for k,v in dep.items():
    for t,d in v:
        w=(done.get(d,t)-t)*1000; key=(ring.get(k[0],"?"),"of the game" if k[0]==game else cl.get(k[0],"?"),"waits for",ring.get(d[0],"?"),"of the game" if d[0]==game else cl.get(d[0],"?")); bl[key]+=1; blt[key]+=max(0,w)
print("what waits for what:"); [print("  ",*k,v,"times, together",round(blt[k]),"ms") for k,v in bl.most_common(8)]
rt=sorted(run[k] for k in run if k[0] in vm); gaps=[(b,(b-a)*1000) for a,b in zip(flip,flip[1:])]; med=sorted(g for _,g in gaps)[len(gaps)//2]
# the card without work of the game, while pieces of the game are waiting
iv=sorted((run[k],done[k]) for k in run if k[0]==game and k in done); idle=[]; e=iv[0][1]
for a,b in iv:
    if a>e+.0005: idle.append((e,a))
    e=max(e,b)
wait=sorted((q[k],run[k]) for k in run if k[0]==game and k in q)
def ov(a,b,L): return sum(max(0,min(b,y)-max(a,x)) for x,y in L if x<b and y>a)
W=[]
for b,g in gaps:
    a=b-g/1000; i=bisect.bisect(rt,a-.004); j=bisect.bisect(rt,b); W.append((g,j-i,ov(a,b,idle)*1000,b))
def show(name,L):
    if L: print(f"{name:34}{len(L):6} pictures, {sum(x[0] for x in L)/len(L):5.1f} ms, page table jobs per picture {sum(x[1] for x in L)/len(L):7.0f}, card without game work {sum(x[2] for x in L)/len(L):5.1f} ms")
print(f"middle {med:.1f} ms"); show("normal (up to 1.3 x)",[x for x in W if x[0]<med*1.3]); show("long (1.6 x to 30 ms)",[x for x in W if med*1.6<x[0]<30]); show("very long (over 40 ms)",[x for x in W if x[0]>40])
for lo,hi in ((0,20),(20,100),(100,250),(250,500),(500,1000),(1000,99999)):
    L=[x for x in W if lo<=x[1]<hi and not 30<=x[0]<=40]
    if L: s=sorted(x[0] for x in L); print(f"   pictures with {lo:5} to {hi:5} page table jobs: {len(L):5}, middle {s[len(s)//2]:5.1f} ms, 95% {s[int(len(s)*.95)]:5.1f} ms, long ones {100*sum(x[0]>med*1.6 for x in L)/len(L):4.1f}%")
