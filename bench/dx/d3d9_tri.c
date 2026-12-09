/* TGOS bench - Direct3D 9 functional test: device on a (hidden) window, fixed-function pre-transformed triangle,
 * GetRenderTargetData readback, pixel check, one Present. Needs a display (Xvfb in headless labs). */
#define COBJMACROS
#include <initguid.h>
#include "common.h"
#include <d3d9.h>

struct vtx { float x, y, z, rhw; DWORD color; };

int main(void)
{
    HRESULT hr;
    IDirect3D9 *d3d = Direct3DCreate9(D3D_SDK_VERSION);
    if (!d3d) return tgos_finish("d3d9", 0, "Direct3DCreate9", E_FAIL);
    D3DADAPTER_IDENTIFIER9 id;
    if (SUCCEEDED(IDirect3D9_GetAdapterIdentifier(d3d, D3DADAPTER_DEFAULT, 0, &id))) {
        tgos_add("adapter", "%s", id.Description);
        tgos_add("vendor_device", "%04lx:%04lx", (unsigned long)id.VendorId, (unsigned long)id.DeviceId);
    }
    HWND hwnd = tgos_window(RT_SIZE, RT_SIZE, 0);
    if (!hwnd) return tgos_finish("d3d9", 0, "CreateWindow", E_FAIL);

    D3DPRESENT_PARAMETERS pp;
    memset(&pp, 0, sizeof(pp));
    pp.Windowed = TRUE; pp.SwapEffect = D3DSWAPEFFECT_DISCARD; pp.BackBufferFormat = D3DFMT_X8R8G8B8;
    pp.BackBufferWidth = RT_SIZE; pp.BackBufferHeight = RT_SIZE; pp.hDeviceWindow = hwnd;
    pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
    IDirect3DDevice9 *dev = NULL;
    if (FAILED(hr = IDirect3D9_CreateDevice(d3d, D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, hwnd,
                                            D3DCREATE_HARDWARE_VERTEXPROCESSING, &pp, &dev)))
        return tgos_finish("d3d9", 0, "CreateDevice", hr);

    /* Lower-left triangle in pixel space: (0,64) (0,0) (64,64). */
    struct vtx tri[3] = {
        {0.0f, (float)RT_SIZE, 0.5f, 1.0f, 0xffff0000},
        {0.0f, 0.0f, 0.5f, 1.0f, 0xffff0000},
        {(float)RT_SIZE, (float)RT_SIZE, 0.5f, 1.0f, 0xffff0000},
    };
    IDirect3DDevice9_SetRenderState(dev, D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_LIGHTING, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice9_Clear(dev, 0, NULL, D3DCLEAR_TARGET, 0xff0000ff, 1.0f, 0);
    if (FAILED(hr = IDirect3DDevice9_BeginScene(dev))) return tgos_finish("d3d9", 0, "BeginScene", hr);
    IDirect3DDevice9_SetFVF(dev, D3DFVF_XYZRHW | D3DFVF_DIFFUSE);
    if (FAILED(hr = IDirect3DDevice9_DrawPrimitiveUP(dev, D3DPT_TRIANGLELIST, 1, tri, sizeof(struct vtx))))
        return tgos_finish("d3d9", 0, "DrawPrimitiveUP", hr);
    IDirect3DDevice9_EndScene(dev);

    IDirect3DSurface9 *bb = NULL, *sys = NULL;
    if (FAILED(hr = IDirect3DDevice9_GetRenderTarget(dev, 0, &bb))) return tgos_finish("d3d9", 0, "GetRenderTarget", hr);
    if (FAILED(hr = IDirect3DDevice9_CreateOffscreenPlainSurface(dev, RT_SIZE, RT_SIZE, D3DFMT_X8R8G8B8,
                                                                 D3DPOOL_SYSTEMMEM, &sys, NULL)))
        return tgos_finish("d3d9", 0, "CreateOffscreenPlainSurface", hr);
    if (FAILED(hr = IDirect3DDevice9_GetRenderTargetData(dev, bb, sys))) return tgos_finish("d3d9", 0, "GetRenderTargetData", hr);
    D3DLOCKED_RECT lr;
    if (FAILED(hr = IDirect3DSurface9_LockRect(sys, &lr, NULL, D3DLOCK_READONLY))) return tgos_finish("d3d9", 0, "LockRect", hr);
    DWORD in = *(const DWORD *)((const unsigned char *)lr.pBits + IN_Y * lr.Pitch + IN_X * 4);
    DWORD out = *(const DWORD *)((const unsigned char *)lr.pBits + OUT_Y * lr.Pitch + OUT_X * 4);
    IDirect3DSurface9_UnlockRect(sys);
    unsigned char pin[4] = {(unsigned char)(in >> 16), (unsigned char)(in >> 8), (unsigned char)in, 255};
    unsigned char pout[4] = {(unsigned char)(out >> 16), (unsigned char)(out >> 8), (unsigned char)out, 255};
    int ok = tgos_px_eq(pin, 255, 0, 0) && tgos_px_eq(pout, 0, 0, 255);
    tgos_add("pixel_in", "%02x%02x%02x%02x", pin[0], pin[1], pin[2], pin[3]);
    tgos_add("pixel_out", "%02x%02x%02x%02x", pout[0], pout[1], pout[2], pout[3]);
    hr = IDirect3DDevice9_Present(dev, NULL, NULL, NULL, NULL);
    tgos_add("present_hr", "0x%08lx", (unsigned long)hr);
    if (FAILED(hr)) return tgos_finish("d3d9", 0, "Present", hr);
    return tgos_finish("d3d9", ok, ok ? "done" : "pixel check", S_OK);
}
