"""Which color properties the planes of the PC's AMD card offer to a program such as KWin. It only reads: the capabilities it asks for hold for its own opened file and end with it.
Run it as the person at the screen: python3 -I planes.py. It needs libdrm."""
import ctypes as C
import glob
import os

drm = C.CDLL("libdrm.so.2", use_errno=True)
UNIVERSAL_PLANES, ATOMIC, PLANE_COLOR_PIPELINE, PLANE = 2, 3, 7, 0xEEEEEEEE


class Planes(C.Structure):
    _fields_ = [("count", C.c_uint32), ("ids", C.POINTER(C.c_uint32))]


class Properties(C.Structure):
    _fields_ = [("count", C.c_uint32), ("ids", C.POINTER(C.c_uint32)), ("values", C.POINTER(C.c_uint64))]


class Property(C.Structure):
    _fields_ = [("id", C.c_uint32), ("flags", C.c_uint32), ("name", C.c_char * 32)]


drm.drmModeGetPlaneResources.restype = C.POINTER(Planes)
drm.drmModeObjectGetProperties.restype = C.POINTER(Properties)
drm.drmModeGetProperty.restype = C.POINTER(Property)
drm.drmSetClientCap.argtypes = [C.c_int, C.c_uint64, C.c_uint64]

for card in sorted(glob.glob("/dev/dri/card*")):
    if "0x1002" not in open(f"/sys/class/drm/{os.path.basename(card)}/device/vendor").read():
        continue
    fd = os.open(card, os.O_RDWR | os.O_CLOEXEC)
    for cap in UNIVERSAL_PLANES, ATOMIC:
        if drm.drmSetClientCap(fd, cap, 1):
            raise SystemExit("the card gives no planes")
    refused = drm.drmSetClientCap(fd, PLANE_COLOR_PIPELINE, 1)
    print("an AMD card; the capability PLANE_COLOR_PIPELINE:", f"refused ({os.strerror(C.get_errno())})" if refused else "accepted")
    planes = drm.drmModeGetPlaneResources(fd).contents
    for plane in planes.ids[:planes.count]:
        found = drm.drmModeObjectGetProperties(fd, plane, PLANE).contents
        said = {drm.drmModeGetProperty(fd, i).contents.name.decode(): v for i, v in zip(found.ids[:found.count], found.values[:found.count])}
        if said.get("CRTC_ID"):
            print(f"plane in use, type {said['type']} (1 primary, 2 cursor), {said['CRTC_W']}x{said['CRTC_H']}:", ", ".join(n for n in said if n == "COLOR_PIPELINE" or n.startswith("AMD_")) or "no color properties")
