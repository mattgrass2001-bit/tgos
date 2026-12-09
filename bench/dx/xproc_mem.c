/* TGOS bench - cross-process memory access under Wine (compatibility probe, not a DirectX test).
 * The parent starts a child copy of itself, then uses VirtualAllocEx / WriteProcessMemory / ReadProcessMemory on
 * it, the way launchers, overlays and anti-cheat bootstrappers commonly do on Windows. Under Wine these calls are
 * served by wineserver, which reaches into the child with process_vm_readv/writev, /proc/<pid>/mem or ptrace -
 * so the result depends on the kernel's ptrace policy (Yama ptrace_scope) of the boot mode being tested.
 */
#include "common.h"

int main(int argc, char **argv)
{
    if (argc > 1 && !strcmp(argv[1], "child")) { Sleep(60000); return 0; }

    char cmd[MAX_PATH + 16];
    GetModuleFileNameA(NULL, cmd, MAX_PATH);
    strcat(cmd, " child");
    STARTUPINFOA si; PROCESS_INFORMATION pi;
    memset(&si, 0, sizeof(si)); si.cb = sizeof(si);
    if (!CreateProcessA(NULL, cmd, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi))
        return tgos_finish("xproc", 0, "CreateProcess", HRESULT_FROM_WIN32(GetLastError()));
    Sleep(500);

    int ok = 0; const char *stage = "done"; DWORD err = 0;
    static const char msg[] = "tgos-xproc-probe";
    char buf[sizeof(msg)];
    SIZE_T n = 0;
    void *remote = VirtualAllocEx(pi.hProcess, NULL, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote) { stage = "VirtualAllocEx"; err = GetLastError(); }
    else if (!WriteProcessMemory(pi.hProcess, remote, msg, sizeof(msg), &n) || n != sizeof(msg)) {
        stage = "WriteProcessMemory"; err = GetLastError();
    } else {
        memset(buf, 0, sizeof(buf));
        if (!ReadProcessMemory(pi.hProcess, remote, buf, sizeof(buf), &n) || n != sizeof(buf)) {
            stage = "ReadProcessMemory"; err = GetLastError();
        } else if (memcmp(buf, msg, sizeof(msg)) != 0) {
            stage = "compare";
        } else ok = 1;
    }
    tgos_add("win32_error", "%lu", (unsigned long)err);
    TerminateProcess(pi.hProcess, 0);
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread);
    return tgos_finish("xproc", ok, stage, err ? HRESULT_FROM_WIN32(err) : S_OK);
}
