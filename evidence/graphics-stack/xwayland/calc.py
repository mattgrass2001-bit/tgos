# KWin 6.8.4 arithmetic: output->geometry() = round(px/scale); toXNative = round(scale*logical); std::round/qRound half away from zero
import math
def r(x): return math.floor(x+0.5)
for (w,h) in ((3840,2160),(2560,1440)):
    for s in (1.25,1.5,1.7,1.75,1.8,2.0,2.2):
        lw,lh=r(w/s),r(h/s); xw,xh=r(lw*s),r(lh*s)
        # surface size = buffer/scale; device rect = round(size*scale)
        print(w,h,s,'logical',lw,lh,'X11 fullscreen',xw,xh,'OK' if (xw,xh)==(w,h) else 'WRONG','raw %.3f %.3f'%(lw*s,lh*s),'device rect',r(xw/s*s),r(xh/s*s))
# CVT (libxcvt, not reduced): constants from VESA CVT 1.1
def cvt(h,v,rate):
    H_GRAN=8; MIN_V_PORCH=3; MIN_VSYNC_BP=550.0; HSYNC_PCT=8; CLOCK_STEP=250
    M=600*128/256.; C=((40-20)*128/256.)+20
    h=h-h%H_GRAN if h%8==0 else h+8-h%8
    vsync=5 if v*16/9==h else 10
    hperiod=(1000000.0/rate-MIN_VSYNC_BP)/(v+MIN_V_PORCH)
    vsbp=int(MIN_VSYNC_BP/hperiod)+1
    vsbp=max(vsbp,vsync+MIN_V_PORCH)
    vtot=v+vsbp+MIN_V_PORCH
    pct=max(C-M*hperiod/1000.0,20)
    hbl=int(h*pct/(100-pct)); hbl-=hbl%(2*H_GRAN)
    ht=h+hbl
    clk=int(ht*1000.0/hperiod); clk-=clk%CLOCK_STEP
    hz=clk*1000
    return ht,vtot,clk,hz, hz/(ht*vtot), (hz%2**32)/(ht*vtot)
for m in ((3840,2160,240.0),(3840,2160,239.99),(3840,2160,270),(3840,2160,280),(3840,2160,300),(3840,2160,360),(5120,2160,240)):
    ht,vt,clk,hz,rr,seen=cvt(*m); print(m,'htotal',ht,'vtotal',vt,'clock MHz %.2f'%(clk/1000),'fits' if hz<2**32 else 'OVERFLOW','refresh %.3f'%rr,'seen by X11 %.3f'%seen)
