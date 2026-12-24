/* Stand-in for EFI/Microsoft/Boot/bootmgfw.efi. NOT Windows.
 * Prints a marker line, then PCR 4 and PCR 7 (SHA-256) and the PCR 7 "authority" events of this boot,
 * so that a start straight from the firmware can be compared with a start after GRUB's `exit`. */
#include <efi.h>
#include <efilib.h>

typedef struct { UINT8 b[32]; } TCG2CAP;
typedef struct _TCG2 {
    EFI_STATUS (EFIAPI *GetCapability)(struct _TCG2 *, VOID *);
    EFI_STATUS (EFIAPI *GetEventLog)(struct _TCG2 *, UINT32, EFI_PHYSICAL_ADDRESS *, EFI_PHYSICAL_ADDRESS *, BOOLEAN *);
    EFI_STATUS (EFIAPI *HashLogExtendEvent)(VOID);
    EFI_STATUS (EFIAPI *SubmitCommand)(struct _TCG2 *, UINT32, UINT8 *, UINT32, UINT8 *);
} TCG2;
static EFI_GUID gTcg2 = {0x607f766c, 0x7455, 0x42be, {0x93, 0x0b, 0xe4, 0xd7, 0x6d, 0xb2, 0x72, 0x0f}};

static void pcr_read(TCG2 *t, int pcr)
{
    /* TPM2_PCR_Read of one SHA-256 PCR */
    UINT8 cmd[20] = {0x80,0x01, 0,0,0,20, 0,0,0x01,0x7e, 0,0,0,1, 0x00,0x0b, 3, 0,0,0};
    UINT8 rsp[128];
    int i;
    cmd[17 + pcr / 8] = 1 << (pcr % 8);
    ZeroMem(rsp, sizeof(rsp));
    if (EFI_ERROR(uefi_call_wrapper(t->SubmitCommand, 5, t, sizeof(cmd), cmd, sizeof(rsp), rsp))) {
        Print(L"PCR %d: read failed\n", pcr);
        return;
    }
    /* header 10, updateCounter 4, selection 10, digest count 4, size 2 -> digest at 30 */
    Print(L"PCR%d sha256 ", pcr);
    for (i = 0; i < 32; i++)
        Print(L"%02x", rsp[30 + i]);
    Print(L"\n");
}

static void events(TCG2 *t)
{
    EFI_PHYSICAL_ADDRESS first = 0, last = 0;
    BOOLEAN trunc = 0;
    UINT8 *p;
    int n = 0;
    if (EFI_ERROR(uefi_call_wrapper(t->GetEventLog, 5, t, 2 /* crypto agile */, &first, &last, &trunc)) || !first)
        return;
    p = (UINT8 *)(UINTN)first;
    /* first record is the old-format header: pcr, type, sha1[20], size, data */
    p += 32 + *(UINT32 *)(p + 28);
    while ((EFI_PHYSICAL_ADDRESS)(UINTN)p <= last) {
        UINT32 pcr = *(UINT32 *)p, type = *(UINT32 *)(p + 4), cnt = *(UINT32 *)(p + 8), i, size;
        UINT8 *q = p + 12;
        for (i = 0; i < cnt; i++) {
            UINT16 alg = *(UINT16 *)q;
            q += 2 + (alg == 4 ? 20 : alg == 0xb ? 32 : alg == 0xc ? 48 : 64);
        }
        size = *(UINT32 *)q;
        q += 4;
        if (pcr == 7 && type == 0x800000e0) {       /* EV_EFI_VARIABLE_AUTHORITY */
            UINT64 namelen = *(UINT64 *)(q + 16), datalen = *(UINT64 *)(q + 24), k;
            CHAR16 name[40];
            UINT8 *data = q + 32 + namelen * 2;
            for (k = 0; k < namelen && k < 39; k++)
                name[k] = *(CHAR16 *)(q + 32 + k * 2);
            name[k] = 0;
            Print(L"PCR7 authority event %d: variable %s, %ld bytes, ", ++n, name, datalen);
            /* print a readable part of the certificate: its printable runs that name a CA or signer */
            for (k = 0; k + 2 < datalen; k++) {
                if (data[k] == 0x55 && data[k + 1] == 0x04 && data[k + 2] == 0x03) {   /* OID commonName */
                    UINT8 len = data[k + 4], j;
                    Print(L"CN='");
                    for (j = 0; j < len && k + 5 + j < datalen; j++)
                        Print(L"%c", (CHAR16)data[k + 5 + j]);
                    Print(L"' ");
                }
            }
            Print(L"\n");
        }
        p = q + size;
    }
    Print(L"PCR7 authority events in this boot: %d\n", n);
}

EFI_STATUS efi_main(EFI_HANDLE image, EFI_SYSTEM_TABLE *st)
{
    TCG2 *t = NULL;
    InitializeLib(image, st);
    uefi_call_wrapper(BS->SetWatchdogTimer, 4, 0, 0, 0, NULL);
    Print(L"\n*** STAND-IN-FOR-WINDOWS-STARTED (test program in EFI/Microsoft/Boot/bootmgfw.efi, not Windows) ***\n");
    if (EFI_ERROR(uefi_call_wrapper(BS->LocateProtocol, 3, &gTcg2, NULL, (VOID **)&t)) || !t) {
        Print(L"no TPM in this VM\n");
    } else {
        pcr_read(t, 4);
        pcr_read(t, 7);
        events(t);
    }
    Print(L"STAND-IN-END\n");
    for (;;)
        uefi_call_wrapper(BS->Stall, 1, 1000000);
    return EFI_SUCCESS;
}
