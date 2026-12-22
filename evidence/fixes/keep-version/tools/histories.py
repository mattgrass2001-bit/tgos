#!/usr/bin/env python3
"""histories.py N HANDS CHOOSE: N random histories of up to 25 shutdowns each (the second reviewer's model, E-314 and E-315).

The real code of tgos-keep-version and tgos-failed-updates runs on a model of GRUB, greenboot 0.16.7, bootc, rpm-ostree and ostree: updates, extra packages,
kernel parameters, `back`, versions that hang or fail greenboot's check, starts of another entry (CHOOSE: how often), and, with HANDS=1, pins by hand.
After each start and shutdown it checks: A the running version is first after GRUB's choice; B2 no good image is listed while a working entry of it is
on the PC; C a version to go back to is left if there was one; D no pin of TGOS's after an ordinary update; E at most one, and a person's pin stays; F the PC
starts; G `back` reaches an older version. The space checks are switched off. PROGS=DIR takes the programs from another place."""
import hashlib, importlib.machinery, importlib.util, json, os, random, subprocess, sys, tempfile, types, collections
from pathlib import Path
sys.dont_write_bytecode = True
P = Path(os.environ.get("PROGS") or Path(__file__).resolve().parents[4] / "image/files/usr/libexec/tgos")
def mod(n, f):
    l = importlib.machinery.SourceFileLoader(n, str(P / f)); m = importlib.util.module_from_spec(importlib.util.spec_from_loader(n, l)); l.exec_module(m); return m
kv, fu = mod("kv", "tgos-keep-version"), mod("fu", "tgos-failed-updates")
H = lambda s: hashlib.sha256(s.encode()).hexdigest()
REF = "ostree-image-signed:docker://ghcr.io/x/tgos:stable"
class World:
    def __init__(s, seed, hands=True):
        s.r = random.Random(seed); s.t = Path(tempfile.mkdtemp()); s.hands = hands
        s.deps, s.ser, s.clock, s.env, s.log, s.com = [], 0, 10**18, {"boot_success": "1"}, [], {}
        s.badimg, s.badmod, s.badk = {}, {}, set(); s.latest = 8; s.journal = ""; s.prevj = ""; s.boot = 0; s.viol = []; s.theirs = set(); s.ran_ok = set()
        (s.t/"var").mkdir(); (s.t/"run/ostree").mkdir(parents=True); (s.t/"run/ob").touch(); (s.t/"mounts").write_text("x /boot ext4 rw 0 0\n"); (s.t/"bid").write_text("b0")
        kv.ostree = s.ostree; kv.ROOT = s.t/"deploy"; kv.NOTE = s.t/"var/kept.json"; kv.SKIPPED = fu.STATE = s.t/"var/failed.json"
        kv.short_of_space = lambda n, o: ""; kv.disk_short = lambda n: ""
        kv.log = fu.log = lambda p, m: s.log.append((p, m))
        fu.run = s.run; fu.ask = lambda c, timeout=10: "inactive\n"; fu.BEFORE = s.t/"run/tgos"; fu.OSTREE_BOOTED = s.t/"run/ob"; fu.STAGED = s.t/"run/ostree/staged"
        fu.LOCKED = s.t/"run/ostree/locked"; fu.MOUNTS = s.t/"mounts"; fu.GREENBOOT_CONF = s.t/"none"; fu.BOOT_ID = s.t/"bid"; fu.print = lambda *a, **k: None
        for i in (8, 7): s.add(i, (), 0)
        s.deps[0]["b"] = True; s.ran_ok |= {7, 8}
        s.hist = []
    def add(s, img, mods, k, staged=False):
        s.ser += 1; c = H(f"c{img}{mods}") ; s.com[c] = (img, mods); s.com[H(f"c{img}()")] = (img, ())
        d = dict(img=img, mods=mods, k=k, c=c, s=s.ser, b=False, st=staged, pin=False)
        w = kv.ROOT/"default/deploy"/f"{c}.{s.ser}"/"usr/lib"; w.mkdir(parents=True); (w/"os-release").write_text(f"OSTREE_VERSION='45.1-tgos.0.1.{img}'\n"); s.origin(d)
        s.deps.insert(0, d) if staged else s.deps.append(d)
        return d
    def origin(s, d):
        s.clock += 1; f = kv.ROOT/"default/deploy"/f"{d['c']}.{d['s']}.origin"; f.write_text("x"); os.utime(f, ns=(s.clock, s.clock))
    def stage(s, img, mods, k):
        s.deps = [d for d in s.deps if not d["st"]]; s.add(img, mods, k, True); fu.STAGED.touch()
    def unstage(s): s.deps = [d for d in s.deps if not d["st"]]; fu.STAGED.unlink(missing_ok=True)
    def menu(s): return " | ".join(f"v{d['img']}{'+' + '+'.join(d['mods']) if d['mods'] else ''}{'~k%d' % d['k'] if d['k'] else ''}{'*' if d['b'] else ''}{'(st)' if d['st'] else ''}{'p' if d['pin'] else ''}{'P' if d['s'] in s.theirs else ''}{'L' if H('d%d' % d['img']) in s.listed() else ''}" for d in s.deps)
    def listed(s):
        try: return {e["digest"][7:]: e for e in json.loads(fu.STATE.read_text())["entries"]}
        except FileNotFoundError: return {}
    def setdef(s, i):
        d = s.deps.pop(i); s.deps.insert(0, d)
        if not d["st"]: s.unstage()
    def ostree(s, *a, timeout=20):
        no = subprocess.CalledProcessError(1, a, stderr="refused")
        if a == ("admin", "status", "--json"):
            return json.dumps({"deployments": [dict(checksum=d["c"], serial=d["s"], stateroot="default", booted=d["b"], staged=d["st"], pinned=d["pin"], index=i, **{"finalization-locked": False}) for i, d in enumerate(s.deps)]})
        if a[0] == "rev-parse":
            c = a[2].rstrip("^")
            if not a[2].endswith("^"): return c
            if not s.com[c][1]: raise no
            return H(f"c{s.com[c][0]}()")
        if a[0] == "show":
            img, mods = s.com[a[-1]]
            if mods: raise no
            return f"'sha256:{H('d%d' % img)}'"
        if a[:2] == ("admin", "pin"):
            d = s.deps[int(a[-1])]; on = "--unpin" not in a
            if d["st"]: raise no
            if d["pin"] != on: d["pin"] = on; s.origin(d)
            return ""
        raise AssertionError(a)
    def run(s, cmd, timeout=30):
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            return json.dumps({"transaction": None, "deployments": [{"checksum": d["c"], "booted": d["b"], "staged": d["st"], "pinned": d["pin"], "version": f"45.1-tgos.0.1.{d['img']}", "container-image-reference": REF, "container-image-reference-digest": "sha256:" + H(f"d{d['img']}"), "requested-packages": list(d["mods"]), "serial": d["s"]} for d in s.deps]})
        if cmd[:3] == ["ostree", "admin", "set-default"]: s.setdef(int(cmd[3])); return ""
        if cmd[0] == "journalctl": return s.journal
        if cmd[0] == "grub2-editenv":
            if cmd[2] == "list": return "".join(f"{k}={v}\n" for k, v in s.env.items())
            if cmd[2] == "set": s.env.update(x.split("=", 1) for x in cmd[3:])
            if cmd[2] == "unset": [s.env.pop(k, None) for k in cmd[3:]]
            return ""
        if cmd[0] == "bootc":
            e = lambda d: None if d is None else {"image": None if d["mods"] else {"imageDigest": "sha256:" + H(f"d{d['img']}")}, "ostree": {"checksum": d["c"], "stateroot": "default"}}
            rest = [d for d in s.deps if not d["st"]]; bi = next(i for i, d in enumerate(rest) if d["b"]); oth = [d for d in rest if not d["b"]]
            return json.dumps({"status": {"staged": e(next((d for d in s.deps if d["st"]), None)), "booted": e(rest[bi]), "rollback": e(oth[0] if oth else None), "rollbackQueued": bool(oth) and bi > 0, "otherDeployments": [e(d) for d in oth[1:]]}})
        raise AssertionError(cmd)
    # greenboot
    def gid(s, d, bt): return ("sha256:" + H(f"d{d['img']}") if not d["mods"] else None) if not bt["mods"] else d["c"]
    def rollback(s):
        rest = s.deps; bi = next(i for i, d in enumerate(rest) if d["b"]); b = rest[bi]
        if not b["mods"]:
            oth = [d for d in rest if not d["b"]]
            if not oth or oth[0]["mods"]: return False
            s.deps = ([b, oth[0]] if bi > 0 else [oth[0], b]) + oth[1:]
        else:
            if bi + 1 < len(rest): s.setdef(bi + 1)
            elif bi > 0: s.setdef(bi)
            else: return False
        return True
    def broken(s, d): return s.badimg.get(d["img"]) or next((s.badmod[m] for m in d["mods"] if s.badmod.get(m)), None) or ("hang" if d["k"] in s.badk else None)
    def poweron(s, choice=None):
        for n in range(40):
            e = s.env; dflt = 0
            if e.get("boot_counter") and e.get("boot_success") == "0":
                if e["boot_counter"] in ("0", "-1"): dflt = 1; e["boot_counter"] = "-1"
                else: e["boot_counter"] = str(int(e["boot_counter"]) - 1)
            e["boot_success"] = "0"
            i = dflt if choice is None else choice(s, dflt) 
            i = min(i, len(s.deps) - 1)
            for d in s.deps: d["b"] = False
            d = s.deps[i]; d["b"] = True; bad = s.broken(d)
            s.hist.append(f"    start {i} (default {dflt}, counter {e.get('boot_counter')}): {s.menu()} {bad or 'ok'}")
            if bad == "hang":
                if n > 12: choice = lambda s, df: s.r.randrange(len(s.deps))
                s.journal = s.journal if False else ""; 
                continue
            s.boot += 1; fu.BOOT_ID.write_text(f"b{s.boot}"); prev, s.journal = s.journal, ""
            fu.unfinalized()
            exp = e.get("greenboot_next_deployment_id"); me = s.gid(d, d)
            if exp and exp != me:
                s.journal += f"GRUB kernel fallback detected: expected deployment {exp}, booted {me}\n"
                if s.rollback(): [e.pop(k, None) for k in ("greenboot_next_deployment_id", "fallback")]
                else: s.journal += "Failed to make\n"
            elif "Rollback successful" in prev: s.journal += "FALLBACK BOOT DETECTED! Default\n"
            else: e.pop("fallback", None)
            if bad:
                e["boot_success"] = "0"; c = e.get("boot_counter")
                if c is None: e["boot_counter"] = "3"
                elif int(c) > 0: pass
                elif e.get("greenboot_next_deployment_id") and s.rollback():
                    s.journal += "Rollback successful\n"; [e.pop(k, None) for k in ("greenboot_next_deployment_id", "boot_counter")]
                else: choice = lambda s, df: s.r.randrange(len(s.deps))
                continue
            grub = "GRUB kernel" in s.journal
            s.ran_ok.add(d["img"]); before = set(s.listed())
            rc = fu.main(["x", "record"])
            s.hist.append(f"      -> healthy: {s.menu()} {'GRUBLINE' if grub else ''}{'CAMEBACK' if 'DETECTED!' in s.journal else ''}")
            if rc: s.viol.append("record failed " + str(s.log[-1]))
            if grub and not s.deps[0]["b"]: s.viol.append("A first entry is not the running one after GRUB's choice")
            for x in set(s.listed()) - before:
                img = next(i for i in range(200) if H(f"d{i}") == x)
                sib = [d for d in s.deps if d["img"] == img and not s.broken(d)]
                if sib and not s.badimg.get(img): s.viol.append(f"B2 good image v{img} listed although a working entry of it is on the PC :: " + s.menu())
                elif not s.badimg.get(img) and img in s.ran_ok and os.environ.get("ALL"): s.viol.append(f"B good image v{img} listed ({'ran before' if img in s.ran_ok else 'never ran plain'})")
            e["boot_success"] = "1"; e.pop("boot_counter", None); e.pop("greenboot_next_deployment_id", None)
            return
        s.viol.append("F no healthy start in 40")
    def shutdown(s):
        new = next((d for d in s.deps if d["st"]), None); bt = next(d for d in s.deps if d["b"])
        old = [d for d in s.deps if not d["st"]]
        if new:
            i = s.gid(new, bt)
            if i: s.env["greenboot_next_deployment_id"] = i; s.env["fallback"] = "1"
        L = set(s.listed()); fu.arm(); fu.arm_next()
        fits = lambda ds: [d for d in ds if H(f"d{d['img']}") not in L and new and d["img"] != new["img"] and d["img"] <= max(bt["img"], 0) or (d["b"] and new and d["img"] != new["img"] and H(f"d{d['img']}") not in L)]
        had = fits([d for d in old if d["b"] or d["pin"] or d["img"] < bt["img"]])
        kv.main()
        if new:
            s.deps = [d for d in s.deps if d["st"] or d["b"] or d["pin"]]; new["st"] = False; fu.STAGED.unlink(missing_ok=True)
            if had and not fits(s.deps): s.viol.append("C no version left to go back to")
            if new["img"] != bt["img"] and H(f"d{bt['img']}") not in L and any(d["pin"] and d["s"] not in s.theirs for d in s.deps): s.viol.append("D TGOS pin after an ordinary update")
        mine = [d for d in s.deps if d["pin"] and d["s"] not in s.theirs]
        if len(mine) > 1: s.viol.append("E two pins")
        here = {d["s"] for d in s.deps if d["pin"]}
        if s.theirs - here: s.viol.append("E a person's pin is gone")
        s.theirs &= here
    def uptime(s):
        r = s.r; bt = next(d for d in s.deps if d["b"]); base = s.deps[0] if (bt["mods"] or s.deps[0]["mods"]) else bt
        if s.broken(base): base = dict(base, mods=tuple(m for m in base["mods"] if m not in s.badmod), k=0)
        L = s.listed()
        if r.random() < .15:
            p = fu.plan(fu.status(), {"sha256:" + x for x in L})
            older = [d for d in s.deps if d["img"] < bt["img"] and H(f"d{d['img']}") not in L]
            if isinstance(p, dict):
                same = any(e.get("by") == "user" and e["digest"] == fu.digest(p["bad"]) for e in L.values()) and not p["moves"]
                if older and p["good"].get("booted") and H(f"d{next(d['img'] for d in s.deps if 'sha256:' + H(f'd%d' % d['img']) == fu.digest(p['bad']))}") in L: s.viol.append(f"G back does not reach v{older[0]['img']}: " + s.menu())
                if not same: fu.back_now(fu.digest(p["bad"]), p["good"]["checksum"]); s.hist.append("  back: " + s.menu())
            elif older: s.viol.append("G back refuses: " + str(p)[:90] + " :: " + s.menu())
            L = s.listed(); base = s.deps[0]; base = dict(base, mods=tuple(m for m in base["mods"] if m not in s.badmod), k=0 if s.broken(base) else base["k"])
        x = r.random()
        if x < .35:
            s.latest += 1
            y = r.random()
            if y < .3: s.badimg[s.latest] = r.choice(["hang", "check"])
        if x < .5:
            if H(f"d{s.latest}") not in L and s.latest != base["img"]: s.stage(s.latest, base["mods"], base["k"])
        elif x < .75:
            m = f"p{r.randrange(1000)}"
            if r.random() < .3: s.badmod[m] = r.choice(["hang", "check"])
            s.stage(base["img"], (base["mods"] + (m,)) if len(base["mods"]) < 2 and r.random() < .8 else (), base["k"])
            if s.deps[0]["mods"] == base["mods"] and False: s.unstage()
        elif x < .85:
            k = r.randrange(1, 10**6)
            if r.random() < .3: s.badk.add(k)
            s.stage(base["img"], base["mods"], k)
        if s.hands and r.random() < .06:
            i, d = r.choice([(i, d) for i, d in enumerate(s.deps) if not d["st"]])
            if d["pin"]: s.ostree("admin", "pin", "--unpin", str(i))
            if d["s"] in s.theirs: s.theirs.discard(d["s"])
            else: s.ostree("admin", "pin", str(i)); s.theirs.add(d["s"])
        s.hist.append("  running: " + s.menu())
def sim(seed, steps=25, hands=True, choose=.12):
    w = World(seed, hands); out = []
    for _ in range(steps):
        w.uptime(); w.shutdown()
        w.hist.append("  written: " + w.menu())
        w.poweron((lambda s, df: s.r.randrange(len(s.deps)) if s.r.random() < .6 else df) if w.r.random() < choose else None)
        if w.viol: break
    subprocess.run(["rm", "-rf", str(w.t)])
    return w
if __name__ == "__main__":
    n = int(sys.argv[1]); hands = sys.argv[2] == "1"; ch = float(sys.argv[3]); c = collections.Counter(); ex = {}
    for i in range(n):
        w = sim(i, hands=hands, choose=ch)
        for v in w.viol[:1]:
            k = v.split(":")[0].replace("v", "")[:46]; k = "".join("N" if ch_.isdigit() else ch_ for ch_ in k); c[k] += 1
            if k not in ex or len(w.hist) < len(ex[k].hist): ex[k] = w
    for k, v in c.most_common(): print(v, k)
    for k, w in ex.items(): print("=====", k, "|", w.viol[0]); print("\n".join(w.hist[-14:]))
