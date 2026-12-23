# Draft, not filed: input-remapper's root service can be called and its bus name owned by any local user

**For:** input-remapper, a private security report if the project offers one (GitHub's "Report a vulnerability" on
<https://github.com/sezanzeb/input-remapper/security>), otherwise an issue. Whether a report exists already was not checked (GitHub's
API was not reachable from where this was written). **TGOS record:** KI-84, KI-110, E-154, D-076, [record](../README.md). Still to be decided: whether
and from which account to file it.

---

**Title:** D-Bus policy lets any local user call `inputremapper.Control` (running as root) and own its name

**Version:** 2.2.1 (`data/inputremapper.Control.conf`, `inputremapper/daemon.py`), as packaged by Fedora and enabled by Bazzite.

**What happens.** `data/inputremapper.Control.conf` contains

```xml
<policy context="default">
  <allow own="inputremapper.Control"/>
  <allow send_destination="inputremapper.Control"/>
</policy>
```

so every user may own the name and call every method. `input-remapper.service` runs the service as root, and its methods do not check
the caller. Checked with dbus-daemon 1.14.10 and dbus-broker 37 (a test bus with the distribution's `system.conf` and this file):
users that are not root, not in `wheel` and not at the console could own the name and call `hello`.

**Impact**, from reading `daemon.py` (not run against the service):

- `set_config_dir(path)` makes root load `config.json` from any existing folder, and `start_injecting(group_key, preset)` then loads
  `<path>/presets/<group>/<preset>.json`; `preset` is not sanitized, so `../` reaches other `.json` files. A user can thus make the
  service grab any input device and map its keys to macros, so that the active session's next key press types text chosen by that
  user into the focused window. Any local account, including service accounts, can do it to the person at the screen.
- `stop_all`, `quit` and a grab of every device deny input to the session; after `quit`, any user can own the name and answer the GUI
  in the service's place.

**Suggested fix.**

1. Policy: `own` only for root; `send_destination` for root and for an administrative group (or for everybody, combined with 2).
2. In the service: check the caller (`GetConnectionUnixUser`) and, for anyone but root, ask polkit (for example with
   `allow_active=yes` for the person at the screen), so that only the active session's user can change that session's input.
3. `set_config_dir`: accept only the caller's own configuration folder (resolved, owned by the caller), and stop injections of other
   users when it changes.
4. `start_injecting`: refuse preset names with `/` or `..`, and resolve the path under the presets folder.

**A second issue: the reader-service's pipes.** Read in 2.2.1 (`inputremapper/gui/reader_service.py`, `gui/reader_client.py`, `ipc/pipe.py`,
`configs/paths.py`, `user.py`), not run. The GUI starts the reader-service as root (`pkexec input-remapper-control --command
start-reader-service`, `auth_admin_keep`) and talks to it through `/tmp/input-remapper-<home folder>/reader-results` and
`reader-commands`. `PathUtils.mkdir` returns when the folder exists, whoever owns it, and `Pipe` opens the paths it finds there (both
ends, following links), as its own comment warns. Any device name that arrives on the commands pipe makes the service read that
device and send its events, for up to 15 minutes (`_maximum_lifetime`). So every program of the user's account can read every keyboard
while the service runs (the GUI's pipes are links to its own `/proc/<pid>/fd/`), and another local account that makes
`/tmp/input-remapper-` first can do the same and make root open an existing file of its choice for writing (no `O_CREAT`, no truncation)
and write the service's messages over its start. The reader-service's docstring says it exists so that key loggers cannot "just ask
input-remapper for all user-input". Suggested: a folder that root makes and checks, for example under `/run/input-remapper/<uid>`, or
pipes passed from the process that started the reader-service; refuse existing paths that the caller does not own; read only the
devices the GUI shows and stop reading when the GUI's window loses focus.

**Meanwhile**, a distribution can ship a policy file that allows `own` for root only and `send_destination` for root and its
administrative group (TGOS does so for the group `wheel`). The user at the screen is usually in that group, so this does not protect
the session from its own programs.
