# input-remapper: the reader-service of root opens whatever lies in a folder in `/tmp`

**Status: a report with a patch, not sent.** The project's issues were not searched by hand: look there first.

**How to send it.** It is about security, so a private way is the polite one: on GitHub the tab "Security", then "Report a vulnerability", if the project has switched it on. The project's [rules](https://github.com/sezanzeb/input-remapper/blob/main/readme/development.md) refuse code by an AI that the sender does not understand, and patches by people who do not
use input-remapper. So whoever sends it should use the program, read the forty lines, run the project's tests, and say that an AI helped. TGOS's list of [known issues](../known-issues.md) (KI-110) has told of it in words since 2026-12-15; the report should say so. It belongs together with the older draft about the
[D-Bus policy](../../evidence/input-devices-2026-12-15/upstream-drafts/input-remapper-dbus.md), which names it in a sentence.

## The fault, in short

The window starts the reader-service with `pkexec`. Before that it makes its pipes in `/tmp/input-remapper-<user>/`. The service, as root, then opens `reader-resultsr`, `reader-resultsw` and so on, wherever they lead (`Pipe.__init__` in `inputremapper/ipc/pipe.py`).

- The folder belongs to the user, so any program of the user can put something else there while the password is typed. The service then writes its lines over the start of a file that only root may change.
- The name of the folder is known, and `/tmp` is open to all. Another account that makes the folder first gets what the service sends, and can tell it which keyboard to read.
- When nothing is there, the service makes the folder as root and gives each new part of the path to the user with `chown`. That is not safe in a folder that the user controls.

`Pipe` says so itself: "This is not for secure communication", and "Only use this for stuff that non-privileged users would be allowed to read".

## The patch

[The patch](patches/input-remapper-2026-12-23/reader-service-opens-only-pipes-of-the-user.patch) is made on commit `19525f917dfc` (the `main` branch on 2026-12-23). The reader-service passes `made_by_gui=True` to `Pipe`. Then nothing is created, and each path is looked at with `O_PATH`, which opens nothing. Only a pipe that belongs to the user is
opened, through the descriptor that was looked at, so a link that is changed in between makes no difference. For the window nothing changes.

What it leaves: other programs of the same user can still use the window's own pipes while the service runs. And another account that makes the folder first can still keep the window from working; a folder in `XDG_RUNTIME_DIR` would end that. TGOS uses one, but the project's tests expect the name in `/tmp`, so the patch leaves it.

## What was seen (E-557, in a cloud container)

| What | Before | With the change |
|---|---|---|
| The service of 2.2.1 with a file of root behind the link ([record](../../evidence/fixes/remapper-pipes/README.md)) | the file is overwritten | refused, the file is as it was |
| The same with another account's pipe | it gets the list of devices | refused, it gets nothing |
| The window's own pipes | work | work |
| The project's tests `test_ipc` and `test_reader`, on `main` | 32 of 32 | 34 of 34, with two new ones |

The first three rows are from TGOS's version of the change for 2.2.1. The project's other tests, `pylint`, `black` and `ruff` were not run.
