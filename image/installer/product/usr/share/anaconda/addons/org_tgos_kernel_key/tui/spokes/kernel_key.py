"""Text mode: the question of the blue screen and the answers (see org_tgos_kernel_key/kernel_key.py), BEFORE the installation starts. After it nothing can follow: Enter on Anaconda's
last page ends the program. Whether the key will be queued is not known yet here, only that Secure Boot is on. When it is off, the page says how to turn it on
without locking TGOS out (E-137)."""
from simpleline.render.prompt import Prompt
from simpleline.render.screen import InputState
from simpleline.render.widgets import TextWidget

from org_tgos_kernel_key import kernel_key as facts
from pyanaconda.flags import flags
from pyanaconda.ui.tui.hubs.summary import SummaryHub
from pyanaconda.ui.tui.spokes import StandaloneTUISpoke

__all__ = ["KernelKeySpoke"]


class KernelKeySpoke(StandaloneTUISpoke):
    postForHub = SummaryHub
    priority = -1                               # before Anaconda's page that installs (0)

    @staticmethod
    def get_screen_id():
        return "tgos-kernel-key"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.off = not facts.secure_boot() and facts.secure_boot_off()
        self.title = facts.OFF_TITLE.capitalize() if self.off else "One question after the restart"

    @property
    def completed(self):
        """No page (Anaconda asks this before it makes its list): an automatic installation has nobody who reads, and a PC that says nothing about
        Secure Boot (no UEFI) has neither the question nor a Secure Boot to turn on. A flag that a later Anaconda renamed counts as "nobody
        there": the page is lost, not the installer (Anaconda catches only ImportError here, KI-52)."""
        return (getattr(flags, "automatedInstall", True) or not getattr(flags, "ksprompt", False)
                or not (facts.secure_boot() or facts.secure_boot_off()))

    def refresh(self, args=None):
        super().refresh(args)
        rows = [f"  {n}. {says:<26}{answer}" for n, (says, answer) in enumerate(facts.STEPS, 1)]
        if self.off:
            self.window.add(TextWidget("\n".join([
                facts.OFF_INTRO, "", *(f"{n}. {step}" for n, step in enumerate(facts.OFF_STEPS, 1)), "",
                "     The blue screen says      Your answer", *rows, "", facts.HOW, "", facts.OFF_BITLOCKER, "", "Write this down now, or take a photo."])))
            return
        self.window.add(TextWidget("\n".join([
            "When the installation is finished and the PC restarts, a blue screen asks whether it may trust the key that signs the TGOS kernel. "
            "TGOS starts only after these answers. (If this PC trusts the key already, the blue screen does not come.)", "",
            "     The blue screen says      Your answer", *rows, "", facts.HOW, "", "Write this down now, or take a photo."])))

    def prompt(self, args=None):
        return Prompt(f"Press {Prompt.ENTER} to start the installation, or '{Prompt.QUIT}' to quit")

    def input(self, args, key):
        if key:
            return key if key == Prompt.QUIT else InputState.DISCARDED
        return InputState.PROCESSED_AND_CLOSE

    def apply(self):
        """Nothing to save."""
