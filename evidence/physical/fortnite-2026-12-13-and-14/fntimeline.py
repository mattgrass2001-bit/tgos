"""Keep the few events of a Fortnite log (FortniteGame*.log) that a record needs, and nothing that names a player, an account or an address.

Usage: python3 -I fntimeline.py FortniteGame.log [...]   Times are the game's own, in UTC.
"""
import re
import sys

EV = [
    ("start, in the lobby", re.compile(r"LogNet: Browse: /Game/Maps/Frontend\?Name=")),
    ("travel to a match server", re.compile(r"LogNet: Browse: \S+/Game/Maps/Frontend\?EncryptionToken")),
    ("back to the lobby", re.compile(r"LogNet: Browse: /Game/Maps/Frontend\?closed")),
    ("joined a match server, mode", re.compile(r"Welcomed by server \(Level: [^,)\s?]+\?VerseURI=/Fortnite\.com/GameFeatures/(\w+)")),
    ("EAC session begins, mode", re.compile(r"LogEOSAntiCheat: \[AntiCheatClient\] \[BeginSession-\d+\] Mode: (\d+)")),
    ("EAC session ends, mode", re.compile(r"LogEOSAntiCheat: \[AntiCheatClient\] \[EndSession-\d+\] Mode: (\d+)")),
    ("match state", re.compile(r"MatchState changed previous=(\w+ current=\w+)")),
    ("game phase", re.compile(r"EAthenaGamePhase::(\w+)")),
    ("the local player got a placement", re.compile(r"(LocalPlacementChanged) We now have placement for the local player")),
    ("elimination screen", re.compile(r"(FortEliminationScreen)")),
    ("winning placement", re.compile(r"GetLocalPlayerHasWinningPlacement (1)")),
    ("victory animation", re.compile(r"(Anim_VictoryRoyale)")),
    ("system config", re.compile(r"LogFortSystemConfigRequirements: Display: (Sanction state updated: [^\r\n]+)")),
    ("secure boot", re.compile(r"(Failed to retrieve secure boot information)")),
    ("log closed", re.compile(r"(Log file closed)")),
]

for path in sys.argv[1:]:
    print("#", path.rsplit("/", 1)[-1])
    last = None
    for line in open(path, encoding="utf-8", errors="replace"):
        ts = line[1:24] if line.startswith("[") else ""
        for name, p in EV:
            m = p.search(line)
            if not m:
                continue
            arg = m.group(1) if p.groups else ""
            s = f"{name}{': ' + arg if arg else ''}"
            if s != last or name.startswith("EAC"):
                print(f"{ts} UTC  {s}")
            last = s
            break
