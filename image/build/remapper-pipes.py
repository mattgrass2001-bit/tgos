#!/usr/bin/python3
"""input-remapper's helper of root opens only pipes that belong to the person, and writes no file (KI-110, D-277).

usage: remapper-pipes.py [ROOT]

input-remapper's window has a helper of root read the keyboards and mice. The two talk through pipes in a folder under /tmp, which belongs to the person, or to whoever makes it first,
and the helper opened whatever lay there. Once it had a mouse to read, it also saved the names of the keys in the person's settings folder, as root and following links; so does the service with its
settings, when the window had to start it. This changes four of input-remapper's files: the folder is in the person's own part of /run, where no other account can write; the helper makes nothing itself and opens nothing but a pipe that belongs to that
person; and what runs as root for the person saves nothing there. Which commands the person's programs can have root run at all is in 49-tgos-ask-first.rules.
The build stops when one of the files is no longer the one that was read (AS_READ). Whoever stops here reads the new files, looks whether the change still fits or is no longer needed,
and writes their new SHA-256 into AS_READ.
"""
import hashlib
import sys
from pathlib import Path

PIPE, READER, UTILS, CONFIG = "ipc/pipe.py", "gui/reader_service.py", "utils.py", "configs/global_config.py"
AS_READ = {                                                                     # input-remapper 2.2.1, Bazzite 45.20261221
    PIPE: "3a172efe42463075ed7bfa0c6909bafdc5bfdab92f454cf03373dba9d74865de",
    READER: "6f7e6d2f78e5b5a2cb0c772b13da56bbf1e66484798e9674463ec29764e2cb7f",
    UTILS: "f54dde38abb4435abee8a84ebfb7d198d74e7ccc8d89d089034e7326248df9b7",
    CONFIG: "0e6b82ba136bbca120c18a214c510877bafd490eafc7a9ee2d4f1739e4533ffe",
}
CHANGES = {
    PIPE: [
        ("import os\nimport time\n", "import os\nimport pwd\nimport stat\nimport time\n"),
        ("from inputremapper.logging.logger import logger\n", "from inputremapper.logging.logger import logger\nfrom inputremapper.user import UserUtils\n"),
        ("    def __init__(self, path):\n        \"\"\"Create a pipe, or open it if it already exists.\"\"\"\n",
         "    def __init__(self, path, made_by_gui=False):\n        \"\"\"Create a pipe, or open it if it already exists.\n\n"
         "        With made_by_gui, which the reader-service of root uses, nothing is created and\n        only a pipe of the user is opened.\n        \"\"\"\n"),
        ("        PathUtils.mkdir(os.path.dirname(path))\n\n        if not os.path.exists(paths[0]):\n",
         "        if not made_by_gui:\n            PathUtils.mkdir(os.path.dirname(path))\n\n        if not made_by_gui and not os.path.exists(paths[0]):\n"),
        ("            os.open(paths[0], os.O_RDONLY | os.O_NONBLOCK),\n            os.open(paths[1], os.O_WRONLY | os.O_NONBLOCK),\n",
         "            opener(paths[0], os.O_RDONLY | os.O_NONBLOCK),\n            opener(paths[1], os.O_WRONLY | os.O_NONBLOCK),\n"),
        ("        # thanks to os.O_NONBLOCK, readline will return b'' when there\n",
         "        opener = self._open_pipe_of_user if made_by_gui else os.open\n\n        # thanks to os.O_NONBLOCK, readline will return b'' when there\n"),
        ("    def __del__(self):\n",
         "    @staticmethod\n    def _open_pipe_of_user(path, flags):\n        \"\"\"Open a pipe that belongs to the user, and nothing else.\n\n"
         "        The folder belongs to the user, so any file can be behind the path. O_PATH\n        finds out what it is without opening it, and holds on to it.\n        \"\"\"\n"
         "        found = os.open(path, os.O_PATH)\n        try:\n            status = os.fstat(found)\n            user_id = pwd.getpwnam(UserUtils.user).pw_uid\n"
         "            if not stat.S_ISFIFO(status.st_mode) or status.st_uid != user_id:\n                raise PermissionError(f'\"{path}\" is not a pipe of {UserUtils.user}')\n"
         "            return os.open(f\"/proc/self/fd/{found}\", flags)\n        finally:\n            os.close(found)\n\n    def __del__(self):\n"),
        ("        for file in self._handles:\n            file.close()\n", "        for file in getattr(self, \"_handles\", ()):\n            file.close()\n"),
    ],
    READER: [
        ("import os\nimport subprocess\n", "import os\nimport pwd\nimport subprocess\n"),
        ("Pipe(self.get_pipe_paths()[0])", "Pipe(self.get_pipe_paths()[0], made_by_gui=True)"),
        ("Pipe(self.get_pipe_paths()[1])", "Pipe(self.get_pipe_paths()[1], made_by_gui=True)"),
        ("        return (\n            f\"/tmp/input-remapper-{UserUtils.home}/reader-results\",\n            f\"/tmp/input-remapper-{UserUtils.home}/reader-commands\",\n",
         "        # a folder that only the user and root can write to\n        user_id = pwd.getpwnam(UserUtils.user).pw_uid\n        return (\n"
         "            f\"/run/user/{user_id}/input-remapper/reader-results\",\n            f\"/run/user/{user_id}/input-remapper/reader-commands\",\n"),
    ],
    UTILS: [
        ("import sys\nfrom hashlib import md5\n", "import os\nimport sys\nfrom hashlib import md5\n"),
        ("    return sys.argv[0].endswith(\"input-remapper-service\")\n",
         "    # what runs as root for a user counts, too: the callers then write no file\n    return \"PKEXEC_UID\" in os.environ or sys.argv[0].endswith(\n"
         "        (\"input-remapper-service\", \"input-remapper-reader-service\")\n    )\n"),
    ],
    CONFIG: [
        ("from inputremapper.user import UserUtils\n", "from inputremapper.user import UserUtils\nfrom inputremapper.utils import is_service\n"),
        ("        if UserUtils.user == \"root\":\n", "        if UserUtils.user == \"root\" or is_service():\n"),
    ],
}


def main(root: Path, as_read: dict = AS_READ) -> str | None:
    """None, or why the build has to stop."""
    folders = sorted(root.glob("usr/lib/python3*/site-packages/inputremapper"))
    if len(folders) != 1:
        return f"input-remapper is there {len(folders)} times: read how its window and its helper talk now (KI-110)"
    new = {}
    for name, changes in CHANGES.items():
        file = folders[0] / name
        if not file.is_file():
            return f"input-remapper's {name} is not there: read how its window and its helper talk now (KI-110)"
        text = file.read_bytes()
        if hashlib.sha256(text).hexdigest() != as_read[name]:
            return f"input-remapper's {name} has changed: read it again, and what its helper of root opens and writes (KI-110)"
        text = text.decode()
        for old, instead in changes:
            if text.count(old) != 1:
                return f"input-remapper's {name} has no single place for a change: {old.strip().splitlines()[0]}"
            text = text.replace(old, instead)
        compile(text, name, "exec")
        new[file] = text
    for file, text in new.items():
        file.write_text(text)
        for old in (file.parent / "__pycache__").glob(f"{file.stem}.*.pyc"):    # made from the old text
            old.unlink()
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("input-remapper's helper of root opens only pipes that belong to the person, and writes no file")
