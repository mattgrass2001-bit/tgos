#!/usr/bin/env python3
"""Is this Windows PC ready for TGOS? A read-only look at its firmware and TPM, before anything is installed.

    python tools\\check-windows-pc.py [--json FILE]

It needs Python 3.11 or newer and this repository, no administrator rights and no network. It changes nothing on the PC, uses no key, and prints nothing that
identifies the PC except the names of its graphics adapters, its board's maker and model, its BIOS's version and date, and, in a section of their own,
your games that TGOS's list knows. It reads, through Windows' own functions:

  * the TPM's PCR values (TPM2_PCR_Read) and the measurement log of this start (Tbsi_Get_TCG_Log_Ex). TGOS's own parser (src/tgos/eventlog) must arrive at the
    TPM's values: this is what check MB-1 does on Linux, with the same log of the same firmware;
  * from that log: Secure Boot, the keys in the firmware's database, and programs that the firmware starts before the boot manager;
  * from that log too: whether the firmware's KEK and db hold Microsoft's 2023 Secure Boot certificates and its dbx Microsoft's revocations
    (src/tgos/status/sbcerts.py), and from the registry, Windows' own update of the certificates (UEFICA2023Status);
  * whether the firmware has an IOMMU table (DMAR: Intel VT-d, IVRS: AMD-Vi), which it only offers while the IOMMU is switched on;
  * the TPM's maker and firmware version (TPM2_GetCapability), and whether AMD, Activision, ST or the Linux kernel name that firmware as faulty
    (src/tgos/status/tpminfo.py); on an AMD fTPM of a Zen 1 to Zen 3 processor, the faulTPM attack; on an Infineon TPM, whether the key in its
    endorsement certificate has the ROCA weakness (src/tgos/status/ekroca.py: the certificate is read, never printed or saved);
    and whether its firmware has the two flaws of the TPM reference code of August 2026 (src/tgos/status/tpmrefcode.py: on an AMD PC by the BIOS's
    date; Intel's version cannot be read here);
  * the board's maker and model, the BIOS's version and date, the chipset, and the firmware's Kernel DMA Protection flag, and whether the
    board's maker lists such boards as having the pre-boot DMA flaw (src/tgos/status/boardinfo.py).
    These, and the certificates, never change the exit status.

"No setting has to be changed" means that no line above it starts with [FIX ]. docs/install-and-recovery.md, section 1, names the boards and graphics cards to
avoid, and the first start of TGOS shows the rest.

It also reads which of your games are on TGOS's game list (the folder data, next to src and tools; needs PyYAML: python -m pip install pyyaml), from
the lists of Steam, the Epic Games Launcher and the Riot Client on this PC, and says which of them you would keep playing on Windows. Their names are
printed on the screen only, never written to the --json file, which gets the counts per status. --no-games leaves this out. The games never change the
exit status.
Exit status: 0 nothing found, 1 something to change, 2 the PC could not be read."""
from __future__ import annotations

import argparse
import json
import platform
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tgos import games  # noqa: E402  (standard library only; the game list needs PyYAML)
from tgos.eventlog import tcg  # noqa: E402  (standard library only)
from tgos.status import boardinfo, sbcerts, tpminfo  # noqa: E402  (standard library only)

FIRMWARE_PCRS = range(8)
THIRD_PARTY_CAS = (b"Microsoft Corporation UEFI CA 2011", b"Microsoft UEFI CA 2023")      # TGOS's shim is signed with both
OK, FIX, INFO, UNKNOWN = "OK", "FIX", "INFO", "??"
GUIDE = "docs/install-and-recovery.md, section 1"
SERVICING = r"SYSTEM\CurrentControlSet\Control\SecureBoot\Servicing"     # Windows' own update of the 2023 certificates (KB5068202)
MS_SERVICING = "https://support.microsoft.com/en-us/kb/5068202"


# --- judging (no Windows needed; tests/test_check_windows_pc.py) ----------------------------------------------------------------------------------------

def device_path_kinds(data: bytes) -> list[tuple[int, int]]:
    """(type, subtype) of each node in the device path of an EV_EFI_BOOT_SERVICES_APPLICATION event (UEFI_IMAGE_LOAD_EVENT)."""
    if len(data) < 32:
        return []
    path, out = data[32:32 + struct.unpack_from("<Q", data, 24)[0]], []
    while len(path) >= 4:
        kind, sub, size = struct.unpack_from("<BBH", path)
        if size < 4 or kind == 0x7F:
            break
        out.append((kind, sub))
        path = path[size:]
    return out


def secure_boot_variables(log) -> dict[str, bytes]:
    """{name: data} of the Secure Boot variables that the firmware wrote into PCR 7. The data of EV_EFI_VARIABLE_DRIVER_CONFIG is digest-bound:
    only entries that match count."""
    broken = {e.index for e in tcg.check_all(log)}
    var = {}
    for e in log.events:
        if e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.index not in broken and len(e.data) >= 32:
            chars, size = struct.unpack_from("<QQ", e.data, 16)
            name = e.data[32:32 + 2 * chars].decode("utf-16-le", "replace")
            var[name] = e.data[32 + 2 * chars:32 + 2 * chars + size]
    return var


def sb_certs(var: dict, machine) -> sbcerts.SecureBootCerts:
    """Microsoft's certificates in KEK and db, and Microsoft's revocations in dbx, as the firmware measured them at this start
    (tgos.status.sbcerts). A variable that is not in the log (or whose entry does not match its digest) is "not read", never "empty".
    `machine`: facts["machine"], the processor as Windows names it (dbx is compared on 64-bit x86 PCs only)."""
    state = {b"\x01": "on", b"\x00": "off"}.get(var.get("SecureBoot"), "")
    return sbcerts.describe({k: var[k] if k in var else "not in the measurement log of this start" for k in ("PK", "KEK", "db", "dbx")}, state,
                            machine=machine)


def assess(facts: dict) -> list[tuple[str, str, str]]:
    """[(OK | FIX | INFO | ??, what was looked at, what was found and what to do)]. `facts`: see collect(). Sets facts["sb_certs"] when it
    reports the Secure Boot certificates, for closing()."""
    out: list[tuple[str, str, str]] = []
    add = lambda kind, what, text: out.append((kind, what, text))  # noqa: E731
    if facts.get("machine") not in ("AMD64", "x86_64"):
        add(FIX, "Processor", f"{facts.get('machine')}: TGOS is built for x86-64 only.")
    if facts.get("firmware") == "uefi":
        add(OK, "Firmware mode", "UEFI")
    else:
        add(FIX, "Firmware mode", "This PC starts in legacy BIOS (CSM) mode. TGOS needs UEFI: switch CSM off in firmware setup. Windows may not start any more then, "
                                  "because it has to be converted first (mbr2gpt).")
    out.extend(assess_board(facts.get("board_info")))
    if facts.get("tpm_version") != 2:
        add(FIX, "TPM 2.0", "No TPM 2.0. Enable it in firmware setup: Intel PTT, AMD fTPM or Security Device.")
        return out
    pcrs, raw = facts.get("pcrs") or {}, facts.get("log") or b""
    if not pcrs:
        add(FIX, "TPM 2.0", "There is a TPM 2.0, but its SHA-256 registers are not in use. Enable the SHA-256 PCR bank in firmware setup.")
        out.extend(assess_tpm(facts.get("tpm_info")))
        return out
    add(OK, "TPM 2.0", "present, SHA-256 registers in use")
    out.extend(assess_tpm(facts.get("tpm_info")))
    if not raw:
        add(FIX, "Measurement log", "The firmware hands over no measurement log: update the firmware.")
        return out
    try:
        log = tcg.parse(raw)
        replay = log.replay("sha256")
    except (tcg.EventLogError, ValueError) as exc:
        add(FIX, "Measurement log", f"TGOS cannot use the firmware's measurement log ({exc}). Enable the SHA-256 PCR bank in firmware setup or update the firmware.")
        return out
    differs = [p for p in FIRMWARE_PCRS if replay.get(p) != pcrs.get(p)]
    if differs:
        add(FIX, "Measurement log", f"The firmware's log does not lead to the TPM's values in PCR {', '.join(map(str, differs))}. Restart Windows once (Restart, not Shut down) and "
                                    "run this again. If it stays, the firmware writes an incomplete log, and TGOS would say NOT MET (MB-1): update the firmware, and on an "
                                    "AMD PC that offers both choose the AMD fTPM instead of Pluton.")
    else:
        add(OK, "Measurement log", f"{len(log.events)} entries; TGOS's parser arrives at exactly the TPM's values in PCR 0 to 7")
    if bad := tcg.check_all(log):
        add(INFO, "Measurement log", f"{len(bad)} entries whose text does not match their digest (TGOS ignores their text).")

    var = secure_boot_variables(log)
    if var.get("SecureBoot") == b"\x01":
        add(OK, "Secure Boot", "on")
    else:
        add(FIX, "Secure Boot", "off. Enable it in firmware setup with the factory (Microsoft) keys.")
    if any(not var.get(k) for k in ("PK", "KEK", "db")):
        add(FIX, "Secure Boot keys", "PK, KEK or db is empty: restore the factory keys in firmware setup.")
    elif not any(ca in var["db"] for ca in THIRD_PARTY_CAS):
        add(FIX, "Secure Boot keys", "The firmware does not accept programs signed with Microsoft's key for other systems. Look for 'Allow Microsoft 3rd Party UEFI CA' (or similar) in "
                                     "firmware setup; without it no Linux starts with Secure Boot on.")
    else:
        add(OK, "Secure Boot keys", "the firmware accepts Microsoft's key for other systems, which signed TGOS's first boot program")
    certs = sb_certs(var, facts.get("machine"))
    facts["sb_certs"] = certs.to_dict()          # for closing(): only when these lines are printed
    out.extend(assess_sb_certs(certs, facts.get("sb_update")))

    # Programs that ran before the first one from a disk: TGOS does not accept a start with unknown programs before shim (MB-2, K-1).
    before, found = 0, False
    for e in log.events:
        if e.pcr == 4 and e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION:
            kinds = device_path_kinds(e.data)
            if (4, 4) in kinds:                     # media device path, file path: a file on a disk
                found = True
                break
            before += 1
    if before:
        add(FIX, "Programs before the boot manager", f"The firmware starts {before} program(s) of its own before the boot manager. If you came here through the firmware's setup or boot menu, "
                                                      "restart normally and run this again. If it stays, it may be an agent such as Absolute/Computrace: disable it in firmware setup under "
                                                      "Security. Otherwise TGOS would say NOT MET (MB-2).")
    elif found:
        add(OK, "Programs before the boot manager", "none")
    else:
        add(UNKNOWN, "Programs before the boot manager", "the log names no boot program from a disk")

    tables = facts.get("tables") or {}
    if tables.get("DMAR") or tables.get("IVRS"):
        add(OK, "IOMMU", "switched on (" + ("Intel VT-d" if tables.get("DMAR") else "AMD-Vi") + ")")
    else:
        add(FIX, "IOMMU", "The firmware offers no IOMMU. Enable VT-d (Intel) or IOMMU / AMD-Vi (AMD) in firmware setup.")
    gpus = facts.get("gpus") or []
    if any("nvidia" in g.lower() for g in gpus):
        add(INFO, "Graphics", "; ".join(gpus) + ". NVIDIA needs the NVIDIA image of TGOS (GTX 16 / RTX 20 or newer), which no real graphics card has run yet.")
    elif gpus:
        add(INFO, "Graphics", "; ".join(gpus) + ". TGOS has the drivers for AMD and Intel graphics. On a real PC, a Radeon RX 9070 XT has drawn its desktop.")      # evidence/physical/first-start-2026-12-10.md
    return out


FIRMWARE_NOTES = ("AMD-FTPM-ATTEST", "AMD-FTPM-STUTTER", "INTC-302-303", "ST-TPM-FAIL")


def assess_tpm(info: dict | None) -> list[tuple[str, str, str]]:
    """INFO lines for the TPM's type and the notes about its firmware (tgos.status.tpminfo). INFO only: they never change the exit status."""
    if not isinstance(info, dict):
        return []
    if not info.get("read"):
        return [(INFO, "TPM type", f"not read: {info.get('error') or 'no answer'}")]
    fw = f", firmware {info['firmware']}" if info.get("firmware") else ""
    out = [(INFO, "TPM type", f"{info.get('text')}{fw}")]
    for n in info.get("notes") or []:
        src = f" ({', '.join(n.get('sources') or [])})" if n.get("sources") else ""
        what = "TPM firmware" if n.get("id") in FIRMWARE_NOTES or str(n.get("id")).startswith("TPM-REF-CODE") else "TPM key" if n.get("id") == "ROCA" else "TPM type"
        out.append((INFO, what, f"{n.get('text')}{src}"))
    return out


def assess_board(info: dict | None) -> list[tuple[str, str, str]]:
    """INFO lines for the board, its Kernel DMA Protection flag and the pre-boot DMA flaw (tgos.status.boardinfo). INFO only: they never change the
    exit status."""
    if not isinstance(info, dict):
        return []
    if not info.get("read"):
        return [(INFO, "Board", f"not read: {info.get('error') or 'no answer'}")]
    out = [(INFO, "Board", str(info.get("text") or "a board"))]
    if info.get("dma_protection_text"):
        out.append((INFO, "Kernel DMA Protection", str(info["dma_protection_text"])))
    for n in info.get("notes") or []:
        src = f" ({', '.join(n.get('sources') or [])})" if n.get("sources") else ""
        out.append((INFO, "Board firmware" if n.get("id") == "PREBOOT-DMA" else "Kernel DMA Protection", f"{n.get('text')}{src}"))
    return out


def assess_sb_certs(info: sbcerts.SecureBootCerts, update) -> list[tuple[str, str, str]]:
    """INFO lines for Microsoft's 2023 Secure Boot certificates (tgos.status.sbcerts) and Windows' own update of them. INFO only: they never
    change the exit status."""
    what = "Secure Boot certificates"
    lines = sbcerts.text_lines(info)
    out = [(INFO, what, lines[0].split(": ", 1)[1] + " (at this start of the PC)")] + [(INFO, what, line) for line in sbcerts.store_lines(info)]
    for n in info.notes:
        src = f" ({', '.join(n.sources)})" if n.sources else ""
        out.append((INFO, what, f"{n.text}{src}"))
    status = windows_update_status(update)
    if status:
        err = update.get("error")
        tail = f" (error {err:#x})" if type(err) is int and err else ""
        text = {"Updated": "Windows reports that it has written the 2023 certificates and its new boot manager",
                "InProgress": "Windows is writing the 2023 certificates into the firmware; they count from a later start on",
                "NotStarted": "Windows has not started its update of the 2023 certificates"}.get(status, "Windows' update of the 2023 certificates")
        stale = " The lines above are from this start and lack some of them: restart (Restart, not Shut down) and run this again." \
            if status == "Updated" and info.missing else ""
        out.append((INFO, what, f"{text} (UEFICA2023Status: {status}){tail}.{stale} ({MS_SERVICING})"))
    return out


def windows_update_status(update) -> str:
    """UEFICA2023Status as Windows wrote it, cut to 40 printable characters, or "" when there is none."""
    if not isinstance(update, dict) or not isinstance(update.get("status"), str):
        return ""
    return "".join(ch for ch in update["status"] if ch.isprintable())[:40]


def closing(facts: dict) -> list[str]:
    """Sentences after the summary when a TPM, board or Secure Boot certificate note asks for an update (call it after assess()). Never changes the
    exit status."""
    def notes(key: str) -> list[dict]:
        block = facts.get(key)
        return [n for n in (block.get("notes") or [] if isinstance(block, dict) else []) if isinstance(n, dict)]
    out = []
    tpm = notes("tpm_info")
    if any(n.get("id") in FIRMWARE_NOTES or (str(n.get("id")).startswith(("ROCA", "TPM-REF-CODE")) and n.get("level") == "warn") for n in tpm):
        out.append("The TPM's firmware or key is on a list of faulty ones (the INFO lines above). That does not stop TGOS, but a firmware update from the maker "
                   "of the board or PC is worth looking for, for Windows too.")
    if any(n.get("id") in ("UEFI-CA-2023", "KEK-2023") and n.get("level") == "warn" for n in notes("sb_certs")):
        if windows_update_status(facts.get("sb_update")) == "Updated":
            out.append("Windows reports that it has written Microsoft's 2023 Secure Boot certificates, but this start's log lacks some of them (the INFO "
                       "lines above): restart Windows once (Restart, not Shut down) and run this again.")
        else:
            out.append("The firmware lacks some of Microsoft's 2023 Secure Boot certificates (the INFO lines above). That does not stop TGOS today, but "
                       "Windows Update adds them on most PCs, in stages: keep Windows up to date, and look for a BIOS update from the maker.")
    if any(n.get("id") == "DBX-UEFI-CA" for n in notes("sb_certs")):
        out.append("The firmware's list of revoked boot programs (dbx) revokes a certificate of Microsoft's that TGOS's boot loader is signed under (the "
                   "INFO lines above), so this firmware likely refuses TGOS while Secure Boot is on. Before you change the firmware's keys, read those "
                   "lines: restoring the factory keys also removes what Windows Update has written since.")
    elif any(n.get("id") == "DBX-OLD" for n in notes("sb_certs")):
        out.append("The firmware's list of revoked boot programs (dbx) lacks some of Microsoft's revocations (the INFO lines above). That does not stop "
                   "TGOS, but keep Windows up to date: Windows Update installs Microsoft's updates of dbx, some of them in stages. A BIOS update from the "
                   "maker may bring a newer dbx too.")
    if any(n.get("id") == "PREBOOT-DMA" and n.get("level") == "warn" for n in notes("board_info")):
        out.append("This board's BIOS is older than the fix for the pre-boot DMA flaw (the INFO lines above). That does not stop TGOS, but the newest BIOS "
                   "from the board's maker is worth installing first, for Windows too.")
    return out


# --- your games (no Windows needed for the judging; tests/test_games_library.py) ---------------------------------------------------------------------------

GAME_KINDS = ("verified", "open", "pending", "windows", "unknown")   # tgos.games.KIND_BY_STATUS: the --json file counts each
GAME_LIST = "https://github.com/mattgrass2001-bit/tgos/blob/main/docs/game-compatibility-matrix.md"
GAME_SECONDS = 20.0          # what a drive with Steam's games may take to answer
READS = "Steam, the Epic Games Launcher and the Riot Client"
READS_NOT = ("This check doesn't read the lists of the EA app, Ubisoft Connect, Battle.net, GOG Galaxy and the Xbox app. If you play a game from there, look it up: "
             f"{GAME_LIST}")
GAME_GROUPS = (   # (tgos.games.GROUPS, heading): the games one keeps on Windows first
    (("windows",), "Keep Windows for these: their anti-cheat runs only on Windows"),
    (("pending",), "Keep Windows for these too: their anti-cheat could run on Linux, but the publisher has not turned it on, or only for Valve's SteamOS"),
    (("offline",), "Keep Windows to play these online: the rest of the game runs without the anti-cheat"),
    (("verified", "open"), "These have a Linux path that TGOS meets"),
    (("unknown",), "Unknown: TGOS's sources about these are missing or disagree"),
)


def read_games(places: dict, home: Path) -> games.Library:
    """`places`: {"steam": Steam's folder or None, "epic": the Epic Games Launcher's Manifests folder or None, "epic_log": the folder where a newer
    version of it keeps installations.jsonl or None, "riot": the Riot Client's Metadata
    folder or None}. Nothing else is read: no Heroic and no legendary on Windows. A Steam folder without steamapps is named: Steam was removed and
    the registry still has it, or it is on a drive that is not there. A drive that does not answer is named after GAME_SECONDS."""
    steam, problems = Path(places["steam"]) if places.get("steam") else None, []
    there = games.side_by_side([lambda: games.steamapps_dir(steam) is not None], GAME_SECONDS)[0] if steam is not None else False
    lib = games.read_library(home, roots=[steam] if there is True else [], other_launchers=False, folder_seconds=GAME_SECONDS)
    if steam is not None and there is None:
        problems.append(f"{steam}: its drive didn't answer within {GAME_SECONDS:g} s")
    elif steam is not None and there is not True:
        problems.append(games.why_not_there(steam) or f"{steam}: Windows names this as Steam's folder, but no games are there (Steam was removed, or its drive isn't there)")
    if places.get("epic"):
        games.read_epic_manifests(Path(places["epic"]), lib, problems)
    if places.get("epic_log"):
        games.read_epic_log(Path(places["epic_log"]), lib, problems, local=Path)
    if places.get("riot"):
        games.read_riot_metadata(Path(places["riot"]), lib, problems)
    lib.problems += [games.shown_path(p, home) for p in problems]
    return lib


def assess_games(rep: games.Report) -> tuple[list[str], dict]:
    """(lines to print, counts for the --json file). Names go to the screen only."""
    unread = [f"Could not read: {p}" for p in rep.problems[:rep.unread]]
    if not rep.found:
        return [f"No list of installed games was found from {READS}.", *unread, READS_NOT], {"read": False}
    lines = []
    counts = {"read": True, **{k: sum(m.advice.kind == k for m in rep.listed) for k in GAME_KINDS}, "not_listed": len(rep.not_listed)}
    for kinds, heading in GAME_GROUPS:
        group = [m for m in rep.listed if games.group_of(m.advice.kind, m.advice.headline) in kinds]
        if group:
            lines.append(f"{heading}:")
            for m in group:
                ac = ", ".join(games.ANTI_CHEAT_NAMES.get(a.lower(), a) for a in m.anti_cheat) or "not named"
                via = f", played through {games.in_quotes([m.steam_name])}" if m.via else ", recognised by its name" if m.by_name else ""
                lines.append(f"    {m.title} (anti-cheat: {ac}{via})")
    if not rep.listed and not rep.unsure:
        lines.append(f"None of the games from {READS} {'that could be read ' if unread else ''}is on TGOS's list of games with an anti-cheat.")
        lines += unread
        unread = []
    if rep.unsure:
        lines.append(f"{games.UNSURE}: {games.in_quotes(rep.unsure)}.")
    if rep.not_listed:
        lines.append(f"{len(rep.not_listed)} other installed game(s) are not on TGOS's list of games with an anti-cheat.")
    lines.append(READS_NOT)
    if any(m.advice.kind in ("windows", "pending") for m in rep.listed):
        lines.append("TGOS installs next to Windows, so these stay playable there: start Windows from the PC's own boot menu (docs/install-and-recovery.md, section 1).")
    lines += unread + [f"Could not read: {p}" for p in rep.problems[rep.unread:]]
    lines.append(rep.note)
    return lines, counts


def collect_games() -> dict:
    """Where Steam, the Epic Games Launcher and the Riot Client keep their lists, from the registry (as the crate game-scanner 1.1.1 finds them)."""
    import os
    import winreg

    def value(root, key: str, name: str) -> str | None:
        for flags in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY, winreg.KEY_READ | winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(root, key, 0, flags) as k:
                    v = winreg.QueryValueEx(k, name)[0]
                    if isinstance(v, str) and v:
                        return v
            except OSError:
                continue
        return None
    data = os.environ.get("ProgramData") or r"C:\ProgramData"
    epic = value(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Epic Games\EpicGamesLauncher", "AppDataPath") or str(Path(data, "Epic", "EpicGamesLauncher", "Data"))
    return {"steam": value(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"), "epic": str(Path(epic, "Manifests")),
            "epic_log": str(Path(os.environ["LOCALAPPDATA"], "com.epicgames.eglv2")) if os.environ.get("LOCALAPPDATA") else None,     # NonSteamLaunchers' place for it
            "riot": str(Path(data, "Riot Games", "Metadata"))}


# --- reading the PC (Windows) ------------------------------------------------------------------------------------------------------------------------------

def collect() -> dict:
    import ctypes
    from ctypes import wintypes

    facts: dict = {"machine": platform.machine(), "tpm_version": None, "pcrs": {}, "log": b"", "tables": {}, "gpus": []}
    k32 = ctypes.WinDLL("kernel32")
    kind = ctypes.c_uint32()
    facts["firmware"] = "uefi" if k32.GetFirmwareType(ctypes.byref(kind)) and kind.value == 2 else "legacy"
    acpi = struct.unpack(">I", b"ACPI")[0]
    k32.GetSystemFirmwareTable.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    tables = {}
    for t in ("DMAR", "IVRS"):                              # whether they exist, and their first 64 bytes (the Kernel DMA Protection flag)
        tid = struct.unpack("<I", t.encode())[0]
        size = k32.GetSystemFirmwareTable(acpi, tid, None, 0)
        buf = ctypes.create_string_buffer(size or 1)
        got = k32.GetSystemFirmwareTable(acpi, tid, buf, size) if size else 0
        tables[t] = buf.raw[:min(got, 64)] if got and got <= size else None
        facts["tables"][t] = bool(size)
    reg = registry()
    facts["sb_update"] = {"status": reg(SERVICING, "UEFICA2023Status"), "error": registry(int)(SERVICING, "UEFICA2023Error")}
    cpu = cpu_id(reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "VendorIdentifier"),
                 reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "Identifier"))
    bios = r"HARDWARE\DESCRIPTION\System\BIOS"
    dmi = {"board_vendor": reg(bios, "BaseBoardManufacturer"), "board_name": reg(bios, "BaseBoardProduct"), "bios_version": reg(bios, "BIOSVersion"),
           "bios_date": reg(bios, "BIOSReleaseDate")}
    try:
        intel = pci_ids() if cpu and cpu[0] == "GenuineIntel" else []          # Windows remembers the devices of a former board too
        facts["board_info"] = boardinfo.describe({k: v if isinstance(v, str) else "" for k, v in dmi.items()}, intel, tables,
                                                 pci_current=False).to_dict()
    except Exception as exc:  # noqa: BLE001 - shown only
        facts["board_info"] = boardinfo.BoardInfo(error=f"{exc.__class__.__name__}: {exc}").to_dict()

    class DisplayDevice(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32), ("DeviceString", wintypes.WCHAR * 128), ("StateFlags", wintypes.DWORD),
                    ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]
    i, dev = 0, DisplayDevice()
    dev.cb = ctypes.sizeof(dev)
    while ctypes.WinDLL("user32").EnumDisplayDevicesW(None, i, ctypes.byref(dev), 0):
        if dev.DeviceString and dev.DeviceString not in facts["gpus"]:
            facts["gpus"].append(dev.DeviceString)
        i += 1

    tbs = ctypes.WinDLL("tbs")

    class DeviceInfo(ctypes.Structure):
        _fields_ = [("structVersion", wintypes.UINT), ("tpmVersion", wintypes.UINT), ("tpmInterfaceType", wintypes.UINT), ("tpmImpRevision", wintypes.UINT)]
    info = DeviceInfo()
    if tbs.Tbsi_GetDeviceInfo(ctypes.sizeof(info), ctypes.byref(info)):
        return facts                                        # no TPM that Windows can use
    facts["tpm_version"] = info.tpmVersion
    if info.tpmVersion != 2:
        return facts

    class Params(ctypes.Structure):
        _fields_ = [("version", wintypes.UINT), ("flags", wintypes.UINT)]
    ctx = ctypes.c_void_p()
    if tbs.Tbsi_Context_Create(ctypes.byref(Params(2, 0b100)), ctypes.byref(ctx)):           # TBS_CONTEXT_VERSION_TWO, includeTpm20
        raise OSError("Windows' TPM service does not answer")
    try:
        facts["pcrs"] = read_pcrs(lambda cmd: submit(tbs, ctx, cmd))
        try:
            send = lambda cmd: submit(tbs, ctx, cmd)  # noqa: E731
            tpm = tpminfo.with_roca(tpminfo.describe(tpminfo.read_properties(send), cpu=cpu), send)
            facts["tpm_info"] = tpminfo.with_reference_code(tpm, facts["board_info"].get("bios_date") or "", cpu=cpu).to_dict()
        except (OSError, tpminfo.TpmInfoError, struct.error) as exc:
            facts["tpm_info"] = tpminfo.TpmInfo(error=str(exc) or exc.__class__.__name__).to_dict()
        size = wintypes.UINT(0)
        tbs.Tbsi_Get_TCG_Log_Ex(0, None, ctypes.byref(size))                                    # TBS_TCGLOG_SRTM_CURRENT
        if size.value:
            buf = (ctypes.c_ubyte * size.value)()
            if not tbs.Tbsi_Get_TCG_Log_Ex(0, buf, ctypes.byref(size)):
                facts["log"] = bytes(buf[:size.value])
    finally:
        tbs.Tbsip_Context_Close(ctx)
    return facts


def registry(kind: type = str):
    """reg(key, name) -> the value under HKEY_LOCAL_MACHINE if it is of `kind` (str, or int for a REG_DWORD), else None."""
    import winreg

    def reg(key: str, name: str):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ) as k:
                v = winreg.QueryValueEx(k, name)[0]
        except OSError:
            return None
        return v if type(v) is kind else None
    return reg


def cpu_id(vendor: str | None, identifier: str | None) -> tuple[str, int, int] | None:
    """(vendor id, family, model) from Windows' processor strings, such as "AuthenticAMD" and "AMD64 Family 25 Model 33 Stepping 2"."""
    import re
    m = re.search(r"Family (\d+) Model (\d+)", identifier or "")
    return (vendor.strip(), int(m[1]), int(m[2])) if vendor and m else None


def pci_ids() -> list[tuple[int, int]]:
    """(vendor, device) of the PCI devices that Windows has seen (the subkeys of Enum\\PCI, such as VEN_8086&DEV_7A04&...)."""
    import re
    import winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\PCI", 0, winreg.KEY_READ) as k:
            for i in range(4096):
                try:
                    m = re.match(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", winreg.EnumKey(k, i), re.I)
                except OSError:
                    break
                if m:
                    out.append((int(m[1], 16), int(m[2], 16)))
    except OSError:
        pass
    return out


def submit(tbs, ctx, cmd: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    res, size = (ctypes.c_ubyte * 4096)(), wintypes.UINT(4096)
    rc = tbs.Tbsip_Submit_Command(ctx, 0, 200, (ctypes.c_ubyte * len(cmd)).from_buffer_copy(cmd), len(cmd), res, ctypes.byref(size))
    if rc:
        raise OSError(f"the TPM could not be read (0x{rc & 0xFFFFFFFF:08x})")
    return bytes(res[:size.value])


def read_pcrs(send) -> dict[int, bytes]:
    """PCR 0 to 7 of the SHA-256 bank; {} if the bank is not in use. `send`: command bytes -> response bytes."""
    got: dict[int, bytes] = {}
    for _ in FIRMWARE_PCRS:                                 # the TPM answers with as many as fit, at most 8 per command
        want = sum(1 << p for p in FIRMWARE_PCRS if p not in got)
        if not want:
            break
        r = send(struct.pack(">HIIIHBBBB", 0x8001, 20, 0x17E, 1, 0x000B, 3, want, 0, 0))            # TPM2_PCR_Read, one selection: SHA-256
        rc = struct.unpack_from(">I", r, 6)[0]
        if rc & 0x80:                                       # the TPM rejects the hash algorithm or the selection: the bank is not there
            return {}
        if rc:                                              # failure mode, busy, testing: nothing is known about the bank
            raise OSError(f"the TPM answered with error 0x{rc:x}; restart Windows and try again")
        pos, order = 14, []
        banks = struct.unpack_from(">I", r, pos)[0]
        pos += 4
        for _ in range(banks):
            _, size = struct.unpack_from(">HB", r, pos)
            bits = int.from_bytes(r[pos + 3:pos + 3 + size], "little")
            order += [p for p in range(8 * size) if bits >> p & 1]
            pos += 3 + size
        count = struct.unpack_from(">I", r, pos)[0]
        pos += 4
        if not count:
            break
        for p in order[:count]:
            n = struct.unpack_from(">H", r, pos)[0]
            got[p] = r[pos + 2:pos + 2 + n]
            pos += 2 + n
    return got if len(got) == len(FIRMWARE_PCRS) else {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", metavar="FILE", help="also write the result to this file")
    ap.add_argument("--no-games", action="store_true", help="do not look at the installed games")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):   # a game's name may not fit the console's code page (cp1252 when the output is redirected)
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if sys.platform != "win32":
        print("This check runs on Windows. On an installed TGOS use: sudo tgos status", file=sys.stderr)
        return 2
    try:
        facts = collect()
        result = assess(facts)
    except OSError as exc:
        print(f"This PC could not be read: {exc}", file=sys.stderr)
        return 2
    print("Is this PC ready for TGOS? (read-only check of the firmware and the TPM)\n")
    for kind, what, text in result:
        print(f"[{kind:^4}] {what}: {text}")
    todo = [r for r in result if r[0] == FIX]
    print()
    if todo:
        print(f"{len(todo)} point(s) to change first; see {GUIDE}.")
        print('Before you change anything in firmware setup: if BitLocker or "Device encryption" is on in Windows, have its recovery key ready '
              "(https://aka.ms/myrecoverykey). Windows may ask for it at the next start.")
    elif any("likely refuses TGOS" in sentence for sentence in closing(facts)):
        print("One thing to settle before you install TGOS: the firmware's list of revoked boot programs, see below.")
    else:
        print("No setting has to be changed for TGOS. docs/install-and-recovery.md, section 1, names the boards and graphics cards to avoid; the first start of TGOS shows the rest.")
    for sentence in closing(facts):
        print(sentence)
    counts = None if a.no_games else print_games()
    if a.json:
        out = [{"result": k, "item": w, "text": t} for k, w, t in result]
        if counts is not None:
            out.append({"result": INFO, "item": "Games", "counts": counts})
        Path(a.json).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return 1 if todo else 0


def print_games() -> dict | None:
    """Print which installed games TGOS's list knows; the counts for --json. The games never change the exit status."""
    data, _, err = games.load_game_list()
    print(f"\nYour games (from the lists of {READS} on this PC; nothing was sent anywhere):")
    if data is None:
        if "PyYAML" in err:
            print("    Not checked: PyYAML is not installed. To check them: python -m pip install pyyaml")
        elif games.find_game_list() is None:   # the message would name the folders it looked in, with the user's name: it is not printed
            print("    Not checked: TGOS's game list was not found. Copy the folder data of this project next to src and tools.")
        else:
            print(f"    Not checked: {games.clean(games._tilde(err, Path.home()))}")
        return None
    try:
        entries, _ = games.list_entries(data)
        rep = games.match(read_games(collect_games(), Path.home()), entries, None)
    except Exception as exc:                  # noqa: BLE001 - the games are an extra: they never stop the check of the firmware
        print(f"    Not checked: {exc.__class__.__name__}: {games.clean(str(exc))}")
        return None
    lines, counts = assess_games(rep)
    for line in lines:
        print(line if line.startswith("    ") else f"  {line}")
    return counts


if __name__ == "__main__":
    sys.exit(main())
