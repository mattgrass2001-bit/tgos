/* TGOS bench - Direct3D 12 functional test: device, queue, root signature, PSO (DXBC SM5 shaders), draw into a
 * render target, barrier, CopyTextureRegion into a readback buffer, fence wait, pixel check.
 * Under Wine this runs on whichever d3d12.dll is installed: Wine's vkd3d (Fedora wine) or VKD3D-Proton (Proton,
 * or DLLs from an upstream release placed in the prefix). The test reports which one it saw via the adapter name.
 */
#define COBJMACROS
#define WIDL_C_INLINE_WRAPPERS
#include <initguid.h>
#include "common.h"
#include <d3d12.h>
#include <dxgi1_4.h>

static HRESULT compile(PFN_D3DCOMPILE c, const char *entry, const char *target, ID3DBlob **blob)
{
    ID3DBlob *err = NULL;
    HRESULT hr = c(TGOS_HLSL, sizeof(TGOS_HLSL) - 1, "tgos.hlsl", NULL, NULL, entry, target, 0, 0,
                   (void **)blob, (void **)&err);
    if (FAILED(hr) && err) tgos_add("compile_error", "%.300s", (char *)ID3D10Blob_GetBufferPointer(err));
    if (err) ID3D10Blob_Release(err);
    return hr;
}

int main(void)
{
    HRESULT hr;
    ID3D12Device *dev = NULL;
    if (FAILED(hr = D3D12CreateDevice(NULL, D3D_FEATURE_LEVEL_11_0, &IID_ID3D12Device, (void **)&dev)))
        return tgos_finish("d3d12", 0, "D3D12CreateDevice", hr);

    /* Adapter name via DXGI, matched by LUID (informational). */
    LUID luid = ID3D12Device_GetAdapterLuid(dev);
    IDXGIFactory4 *factory = NULL;
    if (SUCCEEDED(CreateDXGIFactory1(&IID_IDXGIFactory4, (void **)&factory))) {
        IDXGIAdapter *ad = NULL;
        if (SUCCEEDED(IDXGIFactory4_EnumAdapterByLuid(factory, luid, &IID_IDXGIAdapter, (void **)&ad))) {
            DXGI_ADAPTER_DESC d; char name[256];
            if (SUCCEEDED(IDXGIAdapter_GetDesc(ad, &d))) {
                tgos_wide_to_utf8(d.Description, name, sizeof(name));
                tgos_add("adapter", "%s", name);
                tgos_add("vendor_device", "%04x:%04x", d.VendorId, d.DeviceId);
            }
        }
    }

    D3D12_COMMAND_QUEUE_DESC qd = {D3D12_COMMAND_LIST_TYPE_DIRECT, 0, D3D12_COMMAND_QUEUE_FLAG_NONE, 0};
    ID3D12CommandQueue *queue = NULL; ID3D12CommandAllocator *alloc = NULL; ID3D12GraphicsCommandList *list = NULL;
    if (FAILED(hr = ID3D12Device_CreateCommandQueue(dev, &qd, &IID_ID3D12CommandQueue, (void **)&queue)))
        return tgos_finish("d3d12", 0, "CreateCommandQueue", hr);
    if (FAILED(hr = ID3D12Device_CreateCommandAllocator(dev, D3D12_COMMAND_LIST_TYPE_DIRECT, &IID_ID3D12CommandAllocator, (void **)&alloc)))
        return tgos_finish("d3d12", 0, "CreateCommandAllocator", hr);

    /* Root signature (no parameters) and pipeline state. */
    D3D12_ROOT_SIGNATURE_DESC rsd;
    memset(&rsd, 0, sizeof(rsd));
    ID3DBlob *rsblob = NULL, *rserr = NULL; ID3D12RootSignature *rs = NULL;
    if (FAILED(hr = D3D12SerializeRootSignature(&rsd, D3D_ROOT_SIGNATURE_VERSION_1, &rsblob, &rserr)))
        return tgos_finish("d3d12", 0, "D3D12SerializeRootSignature", hr);
    if (FAILED(hr = ID3D12Device_CreateRootSignature(dev, 0, ID3D10Blob_GetBufferPointer(rsblob), ID3D10Blob_GetBufferSize(rsblob),
                                                    &IID_ID3D12RootSignature, (void **)&rs)))
        return tgos_finish("d3d12", 0, "CreateRootSignature", hr);

    PFN_D3DCOMPILE comp = tgos_d3dcompile();
    if (!comp) return tgos_finish("d3d12", 0, "load d3dcompiler_47", E_FAIL);
    ID3DBlob *vsb = NULL, *psb = NULL;
    if (FAILED(hr = compile(comp, "vs_main", "vs_5_0", &vsb))) return tgos_finish("d3d12", 0, "compile vs", hr);
    if (FAILED(hr = compile(comp, "ps_main", "ps_5_0", &psb))) return tgos_finish("d3d12", 0, "compile ps", hr);

    D3D12_GRAPHICS_PIPELINE_STATE_DESC pd;
    memset(&pd, 0, sizeof(pd));
    pd.pRootSignature = rs;
    pd.VS.pShaderBytecode = ID3D10Blob_GetBufferPointer(vsb); pd.VS.BytecodeLength = ID3D10Blob_GetBufferSize(vsb);
    pd.PS.pShaderBytecode = ID3D10Blob_GetBufferPointer(psb); pd.PS.BytecodeLength = ID3D10Blob_GetBufferSize(psb);
    pd.BlendState.RenderTarget[0].RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
    pd.BlendState.RenderTarget[0].SrcBlend = D3D12_BLEND_ONE; pd.BlendState.RenderTarget[0].DestBlend = D3D12_BLEND_ZERO;
    pd.BlendState.RenderTarget[0].BlendOp = D3D12_BLEND_OP_ADD;
    pd.BlendState.RenderTarget[0].SrcBlendAlpha = D3D12_BLEND_ONE; pd.BlendState.RenderTarget[0].DestBlendAlpha = D3D12_BLEND_ZERO;
    pd.BlendState.RenderTarget[0].BlendOpAlpha = D3D12_BLEND_OP_ADD; pd.BlendState.RenderTarget[0].LogicOp = D3D12_LOGIC_OP_NOOP;
    pd.SampleMask = 0xffffffffu;
    pd.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID; pd.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
    pd.RasterizerState.DepthClipEnable = TRUE;
    pd.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    pd.NumRenderTargets = 1; pd.RTVFormats[0] = DXGI_FORMAT_R8G8B8A8_UNORM; pd.SampleDesc.Count = 1;
    ID3D12PipelineState *pso = NULL;
    if (FAILED(hr = ID3D12Device_CreateGraphicsPipelineState(dev, &pd, &IID_ID3D12PipelineState, (void **)&pso)))
        return tgos_finish("d3d12", 0, "CreateGraphicsPipelineState", hr);
    if (FAILED(hr = ID3D12Device_CreateCommandList(dev, 0, D3D12_COMMAND_LIST_TYPE_DIRECT, alloc, pso,
                                                  &IID_ID3D12GraphicsCommandList, (void **)&list)))
        return tgos_finish("d3d12", 0, "CreateCommandList", hr);

    /* Render target + RTV heap + readback buffer. */
    D3D12_HEAP_PROPERTIES hp_default = {D3D12_HEAP_TYPE_DEFAULT, D3D12_CPU_PAGE_PROPERTY_UNKNOWN, D3D12_MEMORY_POOL_UNKNOWN, 1, 1};
    D3D12_HEAP_PROPERTIES hp_readback = {D3D12_HEAP_TYPE_READBACK, D3D12_CPU_PAGE_PROPERTY_UNKNOWN, D3D12_MEMORY_POOL_UNKNOWN, 1, 1};
    D3D12_RESOURCE_DESC td;
    memset(&td, 0, sizeof(td));
    td.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D; td.Width = RT_SIZE; td.Height = RT_SIZE; td.DepthOrArraySize = 1;
    td.MipLevels = 1; td.Format = DXGI_FORMAT_R8G8B8A8_UNORM; td.SampleDesc.Count = 1;
    td.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    D3D12_CLEAR_VALUE cv; memset(&cv, 0, sizeof(cv));
    cv.Format = DXGI_FORMAT_R8G8B8A8_UNORM; cv.Color[2] = 1.0f; cv.Color[3] = 1.0f;
    ID3D12Resource *rt = NULL, *rb = NULL;
    if (FAILED(hr = ID3D12Device_CreateCommittedResource(dev, &hp_default, D3D12_HEAP_FLAG_NONE, &td,
                    D3D12_RESOURCE_STATE_RENDER_TARGET, &cv, &IID_ID3D12Resource, (void **)&rt)))
        return tgos_finish("d3d12", 0, "CreateCommittedResource rt", hr);
    const UINT row_pitch = 256; /* D3D12_TEXTURE_DATA_PITCH_ALIGNMENT */
    D3D12_RESOURCE_DESC bd;
    memset(&bd, 0, sizeof(bd));
    bd.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER; bd.Width = row_pitch * RT_SIZE; bd.Height = 1; bd.DepthOrArraySize = 1;
    bd.MipLevels = 1; bd.Format = DXGI_FORMAT_UNKNOWN; bd.SampleDesc.Count = 1; bd.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    if (FAILED(hr = ID3D12Device_CreateCommittedResource(dev, &hp_readback, D3D12_HEAP_FLAG_NONE, &bd,
                    D3D12_RESOURCE_STATE_COPY_DEST, NULL, &IID_ID3D12Resource, (void **)&rb)))
        return tgos_finish("d3d12", 0, "CreateCommittedResource readback", hr);
    D3D12_DESCRIPTOR_HEAP_DESC hd = {D3D12_DESCRIPTOR_HEAP_TYPE_RTV, 1, D3D12_DESCRIPTOR_HEAP_FLAG_NONE, 0};
    ID3D12DescriptorHeap *heap = NULL;
    if (FAILED(hr = ID3D12Device_CreateDescriptorHeap(dev, &hd, &IID_ID3D12DescriptorHeap, (void **)&heap)))
        return tgos_finish("d3d12", 0, "CreateDescriptorHeap", hr);
    D3D12_CPU_DESCRIPTOR_HANDLE rtv = ID3D12DescriptorHeap_GetCPUDescriptorHandleForHeapStart(heap);
    ID3D12Device_CreateRenderTargetView(dev, rt, NULL, rtv);

    /* Record: clear blue, draw red triangle, copy to readback. */
    const float blue[4] = {0.0f, 0.0f, 1.0f, 1.0f};
    D3D12_VIEWPORT vp = {0, 0, RT_SIZE, RT_SIZE, 0, 1};
    D3D12_RECT sc = {0, 0, RT_SIZE, RT_SIZE};
    ID3D12GraphicsCommandList_SetGraphicsRootSignature(list, rs);
    ID3D12GraphicsCommandList_RSSetViewports(list, 1, &vp);
    ID3D12GraphicsCommandList_RSSetScissorRects(list, 1, &sc);
    ID3D12GraphicsCommandList_OMSetRenderTargets(list, 1, &rtv, FALSE, NULL);
    ID3D12GraphicsCommandList_ClearRenderTargetView(list, rtv, blue, 0, NULL);
    ID3D12GraphicsCommandList_IASetPrimitiveTopology(list, D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D12GraphicsCommandList_DrawInstanced(list, 3, 1, 0, 0);
    D3D12_RESOURCE_BARRIER b;
    memset(&b, 0, sizeof(b));
    b.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION; b.Transition.pResource = rt;
    b.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    b.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET; b.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
    ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &b);
    D3D12_TEXTURE_COPY_LOCATION dst, src;
    memset(&dst, 0, sizeof(dst)); memset(&src, 0, sizeof(src));
    dst.pResource = rb; dst.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
    dst.PlacedFootprint.Footprint.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    dst.PlacedFootprint.Footprint.Width = RT_SIZE; dst.PlacedFootprint.Footprint.Height = RT_SIZE;
    dst.PlacedFootprint.Footprint.Depth = 1; dst.PlacedFootprint.Footprint.RowPitch = row_pitch;
    src.pResource = rt; src.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX; src.SubresourceIndex = 0;
    ID3D12GraphicsCommandList_CopyTextureRegion(list, &dst, 0, 0, 0, &src, NULL);
    if (FAILED(hr = ID3D12GraphicsCommandList_Close(list))) return tgos_finish("d3d12", 0, "Close", hr);

    ID3D12CommandList *lists[] = {(ID3D12CommandList *)list};
    ID3D12CommandQueue_ExecuteCommandLists(queue, 1, lists);
    ID3D12Fence *fence = NULL;
    if (FAILED(hr = ID3D12Device_CreateFence(dev, 0, D3D12_FENCE_FLAG_NONE, &IID_ID3D12Fence, (void **)&fence)))
        return tgos_finish("d3d12", 0, "CreateFence", hr);
    HANDLE ev = CreateEventA(NULL, FALSE, FALSE, NULL);
    ID3D12CommandQueue_Signal(queue, fence, 1);
    if (ID3D12Fence_GetCompletedValue(fence) < 1) {
        ID3D12Fence_SetEventOnCompletion(fence, 1, ev);
        if (WaitForSingleObject(ev, 20000) != WAIT_OBJECT_0) return tgos_finish("d3d12", 0, "fence timeout", E_FAIL);
    }

    void *data = NULL;
    D3D12_RANGE range = {0, row_pitch * RT_SIZE};
    if (FAILED(hr = ID3D12Resource_Map(rb, 0, &range, &data))) return tgos_finish("d3d12", 0, "Map", hr);
    const unsigned char *pin = (const unsigned char *)data + IN_Y * row_pitch + IN_X * 4;
    const unsigned char *pout = (const unsigned char *)data + OUT_Y * row_pitch + OUT_X * 4;
    int ok = tgos_px_eq(pin, 255, 0, 0) && tgos_px_eq(pout, 0, 0, 255);
    tgos_add("pixel_in", "%02x%02x%02x%02x", pin[0], pin[1], pin[2], pin[3]);
    tgos_add("pixel_out", "%02x%02x%02x%02x", pout[0], pout[1], pout[2], pout[3]);
    ID3D12Resource_Unmap(rb, 0, NULL);
    return tgos_finish("d3d12", ok, ok ? "done" : "pixel check", S_OK);
}
