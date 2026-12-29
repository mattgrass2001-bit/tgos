"""Text mode: a user without a password has to get one before the installation starts.

The graphical page "User Creation" follows the rule in /etc/anaconda/conf.d/90-tgos.conf. Anaconda's text page (45.30) does not: its line "Use password" can be switched off, and then
the installation makes an administrator without a password. Nobody has to ask for text mode to get there: Anaconda changes to it when its graphical display does not start."""
from simpleline.render.prompt import Prompt
from simpleline.render.screen import InputState
from simpleline.render.widgets import TextWidget

from pyanaconda.core.constants import PASSWORD_POLICY_USER
from pyanaconda.flags import flags
from pyanaconda.modules.common.constants.services import USERS
from pyanaconda.ui.lib.users import get_user_list, set_user_list
from pyanaconda.ui.tui.hubs.summary import SummaryHub
from pyanaconda.ui.tui.spokes import StandaloneTUISpoke
from pyanaconda.ui.tui.tuiobject import PasswordDialog

__all__ = ["UserPasswordSpoke"]


class UserPasswordSpoke(StandaloneTUISpoke):
    postForHub = SummaryHub
    priority = -2                               # before the page about the kernel key (-1) and Anaconda's page that installs (0)

    @staticmethod
    def get_screen_id():
        return "tgos-user-password"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.title = "A password is missing"
        self._users = []

    @property
    def completed(self):
        """No page (Anaconda asks this before it makes its list): an automatic installation has nobody who could answer. A flag that a later
        Anaconda renamed must not stop it (it catches only ImportError here, KI-52), and must not let an administrator without a password
        through either: then the page is in the list. It leaves by itself unseen when every user has a password (D-087)."""
        return getattr(flags, "automatedInstall", False) or not getattr(flags, "ksprompt", True)

    def _without_password(self):
        return [user for user in self._users if user.name and not user.password]

    def refresh(self, args=None):
        super().refresh(args)
        self._users = get_user_list(USERS.get_proxy())
        names = ", ".join(user.name for user in self._without_password())
        self.input_required = bool(names)
        self.no_separator = not names
        if not names:
            self.close()                        # nothing to ask, so the page leaves unseen
            return
        self.window.add(TextWidget(f"This user has no password: {names}\n\nEverybody at this PC could log in and, as an administrator, change everything. Every user needs a password before TGOS is installed."))

    def show_all(self):
        if self.input_required:
            super().show_all()

    def prompt(self, args=None):
        return Prompt(f"Press {Prompt.ENTER} to choose a password, or '{Prompt.QUIT}' to quit")

    def input(self, args, key):
        if key:
            return key if key == Prompt.QUIT else InputState.DISCARDED
        for user in self._without_password():
            dialog = PasswordDialog(f"Password for {user.name}", PASSWORD_POLICY_USER)
            dialog.username = user.name
            user.password = dialog.run() or ""  # nothing typed, two different words or a bad password: this page comes again
            user.is_crypted = bool(user.password)
        set_user_list(USERS.get_proxy(), self._users)
        return InputState.PROCESSED_AND_REDRAW

    def apply(self):
        """Nothing more to save."""
