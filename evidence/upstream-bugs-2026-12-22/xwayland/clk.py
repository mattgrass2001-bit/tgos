# Which modes overflow? CVT as libxcvt computes it, called through the library itself.
import ctypes,sys
l=ctypes.CDLL('libxcvt.so.0')
class M(ctypes.Structure): _fields_=[('hdisplay',ctypes.c_uint32),('vdisplay',ctypes.c_uint32),('vrefresh',ctypes.c_float),('hsync',ctypes.c_float),('dot_clock',ctypes.c_uint64),('hsync_start',ctypes.c_uint16),('hsync_end',ctypes.c_uint16),('htotal',ctypes.c_uint16),('vsync_start',ctypes.c_uint16),('vsync_end',ctypes.c_uint16),('vtotal',ctypes.c_uint16),('mode_flags',ctypes.c_uint32)]
l.libxcvt_gen_mode_info.restype=ctypes.POINTER(M); l.libxcvt_gen_mode_info.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_float,ctypes.c_bool,ctypes.c_bool]
for w,h,r in [(3840,2160,240),(3840,2160,280),(3840,2160,320),(3840,2160,360),(3840,2160,480),(5120,2160,165),(5120,2160,240),(5120,1440,240),(5120,1440,360),(7680,2160,120),(7680,2160,240),(7680,4320,60),(7680,4320,120),(2560,1440,540),(2560,1440,720),(2560,1440,1000),(1920,1080,1000),(3440,1440,480),(5120,2880,165),(6144,3456,120)]:
    o=[]
    for red in (False,True):
        m=l.libxcvt_gen_mode_info(w,h,r,red,False)
        if not m: o.append('none'); continue
        m=m.contents; hz=m.dot_clock*1000; wr=hz&0xffffffff; o.append('%6.0f MHz -> %.1f Hz seen%s'%(hz/1e6,wr/(m.htotal*m.vtotal),'  OVERFLOW' if wr!=hz else ''))
    print(f'{w}x{h}@{r}:  normal {o[0]};  reduced {o[1]}')
