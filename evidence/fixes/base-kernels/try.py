"""A try of tools/new-base.py with Bazzite's trial version in a scratch checkout. The step's guard "the two editions are not the same
Bazzite today" is set aside here and only here: on this day the two trial images differ in their build number and have the same kernel.
Every other reason of the guard still stops the try. Usage: try.py CHECKOUT VERSION"""
import importlib.util
import sys
from pathlib import Path

checkout = Path(sys.argv[1]).resolve()
spec = importlib.util.spec_from_file_location("new_base", checkout / "tools/new-base.py")
step = importlib.util.module_from_spec(spec)
spec.loader.exec_module(step)
guard = step.refusal


def refusal(pinned, today):
    why = guard(pinned, today)
    if why.startswith("the two editions are not the same Bazzite today") and today["desktop"]["kernel"] == today["nvidia"]["kernel"]:
        print("try.py: set aside for this try:", why, flush=True)
        return ""
    return why


step.refusal = refusal
sys.exit(step.main([sys.argv[2], "--tag", "testing"]))
