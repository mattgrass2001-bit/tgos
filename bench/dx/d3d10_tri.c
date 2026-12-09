/* TGOS bench - Direct3D 10 functional test (SM4 shaders, draw, copy to staging, map, pixel check).
 * Under Wine + DXVK, Wine's d3d10.dll forwards device creation to DXVK's d3d10core.dll. */
#define COBJMACROS
#include <initguid.h>
#include "common.h"
#include <d3d10.h>

static HRESULT compile(PFN_D3DCOMPILE c, const char *entry, const char *target, ID3D10Blob **blob)
{
    ID3D10Blob *err = NULL;
    HRESULT hr = c(TGOS_HLSL, sizeof(TGOS_HLSL) - 1, "tgos.hlsl", NULL, NULL, entry, target, 0, 0,
                   (void **)blob, (void **)&err);
    if (FAILED(hr) && err) tgos_add("compile_error", "%.300s", (char *)ID3D10Blob_GetBufferPointer(err));
    if (err) ID3D10Blob_Release(err);
    return hr;
}

int main(void)
{
    ID3D10Device *dev = NULL;
    HRESULT hr = D3D10CreateDevice(NULL, D3D10_DRIVER_TYPE_HARDWARE, NULL, 0, D3D10_SDK_VERSION, &dev);
    if (FAILED(hr)) return tgos_finish("d3d10", 0, "D3D10CreateDevice", hr);

    IDXGIDevice *dxgi_dev = NULL; IDXGIAdapter *adapter = NULL;
    if (SUCCEEDED(ID3D10Device_QueryInterface(dev, &IID_IDXGIDevice, (void **)&dxgi_dev)) &&
        SUCCEEDED(IDXGIDevice_GetAdapter(dxgi_dev, &adapter))) {
        DXGI_ADAPTER_DESC d; char name[256];
        if (SUCCEEDED(IDXGIAdapter_GetDesc(adapter, &d))) {
            tgos_wide_to_utf8(d.Description, name, sizeof(name));
            tgos_add("adapter", "%s", name);
            tgos_add("vendor_device", "%04x:%04x", d.VendorId, d.DeviceId);
        }
    }

    PFN_D3DCOMPILE comp = tgos_d3dcompile();
    if (!comp) return tgos_finish("d3d10", 0, "load d3dcompiler_47", E_FAIL);
    ID3D10Blob *vsb = NULL, *psb = NULL;
    if (FAILED(hr = compile(comp, "vs_main", "vs_4_0", &vsb))) return tgos_finish("d3d10", 0, "compile vs", hr);
    if (FAILED(hr = compile(comp, "ps_main", "ps_4_0", &psb))) return tgos_finish("d3d10", 0, "compile ps", hr);
    ID3D10VertexShader *vs = NULL; ID3D10PixelShader *ps = NULL;
    if (FAILED(hr = ID3D10Device_CreateVertexShader(dev, ID3D10Blob_GetBufferPointer(vsb), ID3D10Blob_GetBufferSize(vsb), &vs)))
        return tgos_finish("d3d10", 0, "CreateVertexShader", hr);
    if (FAILED(hr = ID3D10Device_CreatePixelShader(dev, ID3D10Blob_GetBufferPointer(psb), ID3D10Blob_GetBufferSize(psb), &ps)))
        return tgos_finish("d3d10", 0, "CreatePixelShader", hr);

    D3D10_TEXTURE2D_DESC td;
    memset(&td, 0, sizeof(td));
    td.Width = td.Height = RT_SIZE; td.MipLevels = td.ArraySize = 1; td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    td.SampleDesc.Count = 1; td.Usage = D3D10_USAGE_DEFAULT; td.BindFlags = D3D10_BIND_RENDER_TARGET;
    ID3D10Texture2D *rt = NULL, *staging = NULL; ID3D10RenderTargetView *rtv = NULL;
    if (FAILED(hr = ID3D10Device_CreateTexture2D(dev, &td, NULL, &rt))) return tgos_finish("d3d10", 0, "CreateTexture2D rt", hr);
    td.Usage = D3D10_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D10_CPU_ACCESS_READ;
    if (FAILED(hr = ID3D10Device_CreateTexture2D(dev, &td, NULL, &staging))) return tgos_finish("d3d10", 0, "CreateTexture2D staging", hr);
    if (FAILED(hr = ID3D10Device_CreateRenderTargetView(dev, (ID3D10Resource *)rt, NULL, &rtv)))
        return tgos_finish("d3d10", 0, "CreateRenderTargetView", hr);

    const float blue[4] = {0.0f, 0.0f, 1.0f, 1.0f};
    D3D10_VIEWPORT vp = {0, 0, RT_SIZE, RT_SIZE, 0.0f, 1.0f};
    ID3D10Device_OMSetRenderTargets(dev, 1, &rtv, NULL);
    ID3D10Device_RSSetViewports(dev, 1, &vp);
    ID3D10Device_ClearRenderTargetView(dev, rtv, blue);
    ID3D10Device_IASetPrimitiveTopology(dev, D3D10_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D10Device_IASetInputLayout(dev, NULL);
    ID3D10Device_VSSetShader(dev, vs);
    ID3D10Device_PSSetShader(dev, ps);
    ID3D10Device_Draw(dev, 3, 0);
    ID3D10Device_CopyResource(dev, (ID3D10Resource *)staging, (ID3D10Resource *)rt);
    D3D10_MAPPED_TEXTURE2D m;
    if (FAILED(hr = ID3D10Texture2D_Map(staging, 0, D3D10_MAP_READ, 0, &m))) return tgos_finish("d3d10", 0, "Map", hr);
    const unsigned char *pin = (const unsigned char *)m.pData + IN_Y * m.RowPitch + IN_X * 4;
    const unsigned char *pout = (const unsigned char *)m.pData + OUT_Y * m.RowPitch + OUT_X * 4;
    int ok = tgos_px_eq(pin, 255, 0, 0) && tgos_px_eq(pout, 0, 0, 255);
    tgos_add("pixel_in", "%02x%02x%02x%02x", pin[0], pin[1], pin[2], pin[3]);
    tgos_add("pixel_out", "%02x%02x%02x%02x", pout[0], pout[1], pout[2], pout[3]);
    ID3D10Texture2D_Unmap(staging, 0);
    return tgos_finish("d3d10", ok, ok ? "done" : "pixel check", S_OK);
}
