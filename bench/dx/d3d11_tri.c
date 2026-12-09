/* TGOS bench - Direct3D 11 functional test (+ optional present loop for frame-time capture).
 *   d3d11_tri.exe                          offscreen draw + readback check
 *   d3d11_tri.exe --present N --csv FILE   additionally present N frames (1280x720 window, sync interval 0)
 *                                          and write per-frame CPU-side present-to-present times (ms) to FILE
 * Under Wine with DXVK this exercises DXBC->SPIR-V translation, pipeline creation, rendering, copies, mapping
 * and (with --present) the DXGI swapchain -> Vulkan WSI path.
 */
#define COBJMACROS
#include <initguid.h>
#include "common.h"
#include <d3d11.h>
#include <dxgi.h>

static HRESULT compile(PFN_D3DCOMPILE c, const char *entry, const char *target, ID3DBlob **blob)
{
    ID3DBlob *err = NULL;
    HRESULT hr = c(TGOS_HLSL, sizeof(TGOS_HLSL) - 1, "tgos.hlsl", NULL, NULL, entry, target, 0, 0,
                   (void **)blob, (void **)&err);
    if (FAILED(hr) && err) tgos_add("compile_error", "%.300s", (char *)ID3D10Blob_GetBufferPointer(err));
    if (err) ID3D10Blob_Release(err);
    return hr;
}

int main(int argc, char **argv)
{
    int present_frames = 0;
    const char *csv = NULL;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--present") && i + 1 < argc) present_frames = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--csv") && i + 1 < argc) csv = argv[++i];
    }

    ID3D11Device *dev = NULL; ID3D11DeviceContext *ctx = NULL;
    D3D_FEATURE_LEVEL want[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0}, got = 0;
    HRESULT hr = D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, want, 2, D3D11_SDK_VERSION,
                                   &dev, &got, &ctx);
    if (FAILED(hr)) return tgos_finish("d3d11", 0, "D3D11CreateDevice", hr);
    tgos_add("feature_level", "0x%x", got);

    IDXGIDevice *dxgi_dev = NULL; IDXGIAdapter *adapter = NULL;
    if (SUCCEEDED(ID3D11Device_QueryInterface(dev, &IID_IDXGIDevice, (void **)&dxgi_dev)) &&
        SUCCEEDED(IDXGIDevice_GetAdapter(dxgi_dev, &adapter))) {
        DXGI_ADAPTER_DESC d; char name[256];
        if (SUCCEEDED(IDXGIAdapter_GetDesc(adapter, &d))) {
            tgos_wide_to_utf8(d.Description, name, sizeof(name));
            tgos_add("adapter", "%s", name);
            tgos_add("vendor_device", "%04x:%04x", d.VendorId, d.DeviceId);
        }
    }

    PFN_D3DCOMPILE comp = tgos_d3dcompile();
    if (!comp) return tgos_finish("d3d11", 0, "load d3dcompiler_47", E_FAIL);
    ID3DBlob *vsb = NULL, *psb = NULL;
    if (FAILED(hr = compile(comp, "vs_main", "vs_5_0", &vsb))) return tgos_finish("d3d11", 0, "compile vs", hr);
    if (FAILED(hr = compile(comp, "ps_main", "ps_5_0", &psb))) return tgos_finish("d3d11", 0, "compile ps", hr);
    ID3D11VertexShader *vs = NULL; ID3D11PixelShader *ps = NULL;
    if (FAILED(hr = ID3D11Device_CreateVertexShader(dev, ID3D10Blob_GetBufferPointer(vsb), ID3D10Blob_GetBufferSize(vsb), NULL, &vs)))
        return tgos_finish("d3d11", 0, "CreateVertexShader", hr);
    if (FAILED(hr = ID3D11Device_CreatePixelShader(dev, ID3D10Blob_GetBufferPointer(psb), ID3D10Blob_GetBufferSize(psb), NULL, &ps)))
        return tgos_finish("d3d11", 0, "CreatePixelShader", hr);

    D3D11_TEXTURE2D_DESC td;
    memset(&td, 0, sizeof(td));
    td.Width = td.Height = RT_SIZE; td.MipLevels = td.ArraySize = 1; td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT; td.BindFlags = D3D11_BIND_RENDER_TARGET;
    ID3D11Texture2D *rt = NULL, *staging = NULL; ID3D11RenderTargetView *rtv = NULL;
    if (FAILED(hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &rt))) return tgos_finish("d3d11", 0, "CreateTexture2D rt", hr);
    td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    if (FAILED(hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &staging))) return tgos_finish("d3d11", 0, "CreateTexture2D staging", hr);
    if (FAILED(hr = ID3D11Device_CreateRenderTargetView(dev, (ID3D11Resource *)rt, NULL, &rtv))) return tgos_finish("d3d11", 0, "CreateRenderTargetView", hr);

    const float blue[4] = {0.0f, 0.0f, 1.0f, 1.0f};
    D3D11_VIEWPORT vp = {0, 0, RT_SIZE, RT_SIZE, 0, 1};
    ID3D11DeviceContext_OMSetRenderTargets(ctx, 1, &rtv, NULL);
    ID3D11DeviceContext_RSSetViewports(ctx, 1, &vp);
    ID3D11DeviceContext_ClearRenderTargetView(ctx, rtv, blue);
    ID3D11DeviceContext_IASetPrimitiveTopology(ctx, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D11DeviceContext_IASetInputLayout(ctx, NULL);
    ID3D11DeviceContext_VSSetShader(ctx, vs, NULL, 0);
    ID3D11DeviceContext_PSSetShader(ctx, ps, NULL, 0);
    ID3D11DeviceContext_Draw(ctx, 3, 0);
    ID3D11DeviceContext_CopyResource(ctx, (ID3D11Resource *)staging, (ID3D11Resource *)rt);
    D3D11_MAPPED_SUBRESOURCE m;
    if (FAILED(hr = ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)staging, 0, D3D11_MAP_READ, 0, &m)))
        return tgos_finish("d3d11", 0, "Map", hr);
    const unsigned char *pin = (const unsigned char *)m.pData + IN_Y * m.RowPitch + IN_X * 4;
    const unsigned char *pout = (const unsigned char *)m.pData + OUT_Y * m.RowPitch + OUT_X * 4;
    int ok = tgos_px_eq(pin, 255, 0, 0) && tgos_px_eq(pout, 0, 0, 255);
    tgos_add("pixel_in", "%02x%02x%02x%02x", pin[0], pin[1], pin[2], pin[3]);
    tgos_add("pixel_out", "%02x%02x%02x%02x", pout[0], pout[1], pout[2], pout[3]);
    ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)staging, 0);
    if (!ok) return tgos_finish("d3d11", 0, "pixel check", S_OK);

    if (present_frames > 0) {
        /* Present loop: a real swapchain on a 1280x720 window, sync interval 0 (no vsync). */
        HWND hwnd = tgos_window(1280, 720, 1);
        IDXGIFactory *factory = NULL; IDXGISwapChain *sc = NULL;
        if (!hwnd || !adapter || FAILED(hr = IDXGIAdapter_GetParent(adapter, &IID_IDXGIFactory, (void **)&factory)))
            return tgos_finish("d3d11", 0, "present: factory/window", hr);
        DXGI_SWAP_CHAIN_DESC sd;
        memset(&sd, 0, sizeof(sd));
        sd.BufferDesc.Width = 1280; sd.BufferDesc.Height = 720; sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        /* An explicit refresh rate: headless X servers (Xvfb) report 0 Hz, and a zero denominator anywhere in the
         * DXGI path must not be what this test measures. */
        sd.BufferDesc.RefreshRate.Numerator = 60; sd.BufferDesc.RefreshRate.Denominator = 1;
        sd.SampleDesc.Count = 1; sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; sd.BufferCount = 2;
        sd.OutputWindow = hwnd; sd.Windowed = TRUE; sd.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
        if (FAILED(hr = IDXGIFactory_CreateSwapChain(factory, (IUnknown *)dev, &sd, &sc)))
            return tgos_finish("d3d11", 0, "CreateSwapChain", hr);
        ID3D11Texture2D *bb = NULL; ID3D11RenderTargetView *bbv = NULL;
        IDXGISwapChain_GetBuffer(sc, 0, &IID_ID3D11Texture2D, (void **)&bb);
        if (!bb || FAILED(hr = ID3D11Device_CreateRenderTargetView(dev, (ID3D11Resource *)bb, NULL, &bbv)))
            return tgos_finish("d3d11", 0, "backbuffer RTV", hr);
        D3D11_VIEWPORT vp2 = {0, 0, 1280, 720, 0, 1};
        LARGE_INTEGER f, t0, t;
        QueryPerformanceFrequency(&f);
        double *ms = (double *)calloc((size_t)present_frames, sizeof(double));
        HRESULT phr = S_OK;
        QueryPerformanceCounter(&t0);
        for (int i = 0; i < present_frames; i++) {
            float c[4] = {0.0f, (float)(i % 256) / 255.0f, 1.0f, 1.0f};
            ID3D11DeviceContext_OMSetRenderTargets(ctx, 1, &bbv, NULL);
            ID3D11DeviceContext_RSSetViewports(ctx, 1, &vp2);
            ID3D11DeviceContext_ClearRenderTargetView(ctx, bbv, c);
            ID3D11DeviceContext_Draw(ctx, 3, 0);
            phr = IDXGISwapChain_Present(sc, 0, 0);
            if (FAILED(phr)) break;
            tgos_pump();
            QueryPerformanceCounter(&t);
            ms[i] = (double)(t.QuadPart - t0.QuadPart) * 1000.0 / (double)f.QuadPart;
            t0 = t;
        }
        if (FAILED(phr)) return tgos_finish("d3d11", 0, "Present", phr);
        if (csv) {
            FILE *fp = fopen(csv, "w");
            if (fp) {
                fprintf(fp, "frame,frametime_ms\n");
                for (int i = 0; i < present_frames; i++) fprintf(fp, "%d,%.4f\n", i, ms[i]);
                fclose(fp);
            }
        }
        double sum = 0;
        for (int i = 0; i < present_frames; i++) sum += ms[i];
        tgos_add("present_frames", "%d", present_frames);
        tgos_add("present_mean_ms", "%.3f", sum / present_frames);
    }
    return tgos_finish("d3d11", 1, "done", S_OK);
}
