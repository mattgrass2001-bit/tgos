import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from clock_attacks import case, World
CHI = World.zone_offset("America/Chicago")
case("P-no-windows-chip-was-local-network", mode="UTC", skew=0, expect=0)
case("P2-no-windows-chip-was-local-no-network", mode="UTC", network=False, expect=CHI)
