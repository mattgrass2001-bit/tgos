/* TGOS bench - shared helpers for the tiny Direct3D functional tests (built with mingw-w64, run under Wine).
 *
 * Every test renders the same scene into a 64x64 target: clear to blue, then a red triangle covering the
 * lower-left half (vertices (-1,-1), (-1,1), (1,-1) in NDC). It reads the pixels back and checks one pixel inside
 * the triangle (8,56 -> red) and one outside (56,8 -> blue). A test passes only if the GPU path really executed
 * the draw: device creation alone, or an executable that merely starts, is not a pass.
 *
 * Output: one machine-readable line on stdout:  TGOS-DX {"api":"d3d11","result":"pass",...}
 */
#ifndef TGOS_DX_COMMON_H
#define TGOS_DX_COMMON_H

#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

#define RT_SIZE 64
#define IN_X 8
#define IN_Y 56
#define OUT_X 56
#define OUT_Y 8

static const char TGOS_HLSL[] =
    "struct VSOut { float4 pos : SV_Position; float4 col : COLOR0; };\n"
    "VSOut vs_main(uint id : SV_VertexID) {\n"
    "    VSOut o;\n"
    "    float x = (id == 2) ? 1.0 : -1.0;\n"
    "    float y = (id == 1) ? 1.0 : -1.0;\n"
    "    o.pos = float4(x, y, 0.0, 1.0);\n"
    "    o.col = float4(1.0, 0.0, 0.0, 1.0);\n"
    "    return o;\n"
    "}\n"
    "float4 ps_main(VSOut i) : SV_Target { return i.col; }\n";

/* Collected result fields, printed as one JSON object. */
static char tgos_extra[2048];

static void tgos_add(const char *key, const char *fmt, ...)
{
    char val[512], esc[1024];
    size_t j = 0;
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(val, sizeof(val), fmt, ap);
    va_end(ap);
    for (size_t i = 0; val[i] && j + 2 < sizeof(esc); i++) {
        unsigned char c = (unsigned char)val[i];
        if (c == '"' || c == '\\') { esc[j++] = '\\'; esc[j++] = (char)c; }
        else if (c < 0x20) esc[j++] = ' ';
        else esc[j++] = (char)c;
    }
    esc[j] = 0;
    size_t len = strlen(tgos_extra);
    snprintf(tgos_extra + len, sizeof(tgos_extra) - len, ",\"%s\":\"%s\"", key, esc);
}

static int tgos_finish(const char *api, int pass, const char *stage, HRESULT hr)
{
    /* stdout, and the file named by TGOS_DX_OUT: Proton does not pass a program's stdout on (bench/guest/proton_dx.py). */
    const char *path = getenv("TGOS_DX_OUT");
    FILE *f[2] = { stdout, path && *path ? fopen(path, "a") : NULL };
    for (int i = 0; i < 2; i++) {
        if (!f[i]) continue;
        fprintf(f[i], "TGOS-DX {\"api\":\"%s\",\"result\":\"%s\",\"stage\":\"%s\",\"hr\":\"0x%08lx\"%s}\n",
                api, pass ? "pass" : "fail", stage, (unsigned long)hr, tgos_extra);
        fflush(f[i]);
    }
    return pass ? 0 : 1;
}

static void tgos_wide_to_utf8(const WCHAR *w, char *out, int outlen)
{
    if (!WideCharToMultiByte(CP_UTF8, 0, w, -1, out, outlen, NULL, NULL)) out[0] = 0;
}

/* Compare an RGBA8 pixel with a tolerance. */
static int tgos_px_eq(const unsigned char *p, int r, int g, int b)
{
    return abs(p[0] - r) <= 2 && abs(p[1] - g) <= 2 && abs(p[2] - b) <= 2;
}

/* D3DCompile from the platform's d3dcompiler_47.dll (Wine builtin -> vkd3d-shader HLSL compiler). */
typedef HRESULT (WINAPI *PFN_D3DCOMPILE)(const void *, SIZE_T, const char *, const void *, void *,
                                         const char *, const char *, UINT, UINT, void **, void **);

static PFN_D3DCOMPILE tgos_d3dcompile(void)
{
    HMODULE m = LoadLibraryA("d3dcompiler_47.dll");
    if (!m) return NULL;
    return (PFN_D3DCOMPILE)(void *)GetProcAddress(m, "D3DCompile");
}

static HWND tgos_window(int w, int h, int show)
{
    WNDCLASSA wc;
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc = DefWindowProcA;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "tgos_dx_test";
    RegisterClassA(&wc);
    RECT r = {0, 0, w, h};
    AdjustWindowRect(&r, WS_OVERLAPPEDWINDOW, FALSE);
    HWND hwnd = CreateWindowA("tgos_dx_test", "tgos dx test", WS_OVERLAPPEDWINDOW, 0, 0,
                              r.right - r.left, r.bottom - r.top, NULL, NULL, wc.hInstance, NULL);
    if (hwnd && show) ShowWindow(hwnd, SW_SHOW);
    return hwnd;
}

static void tgos_pump(void)
{
    MSG msg;
    while (PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&msg); DispatchMessageA(&msg); }
}

#endif
