import math
# KWin: output logical size = mode/scale (float); geometry() rounds; toXNative = round(scale * v)
modes=[(1920,1080),(1920,1200),(2560,1440),(2560,1600),(3440,1440),(3840,1600),(3840,2160),(5120,1440),(5120,2160),(2880,1800),(2256,1504),(2880,1920),(1280,800)]
def rnd(x): return math.floor(x+0.5)
for w,h in modes:
    bad=[]
    for p in range(105,305,5):
        # KWin stores scale as a multiple of 1/120
        s=round(p/100*120)/120
        X=rnd(rnd(w/s)*s); Y=rnd(rnd(h/s)*s)
        if (X,Y)!=(w,h): bad.append(f"{p}%:{X}x{Y}")
    print(f"{w}x{h}: {len(bad)}/40 ", " ".join(bad))
