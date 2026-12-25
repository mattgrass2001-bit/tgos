# kscreenlocker: its built-in lock page can't be opened (KI-630)

**Status: a finding and a proposed change of one line's place. Nothing has been filed.** KWin's rules for AI tools forbid an AI to submit
anything or to write texts for KDE ([the rules](README.md#what-each-project-says-about-ai)); no such file was found in kscreenlocker's own
repository. This page is a record for TGOS, **not text for KDE**.

## The fault, in short

When the desktop's lock page can't be loaded, `kscreenlocker_greet` shows a small page that is built into it (`greeter/fallbacktheme`), "to
not lock the user out of the system". That page never opens the PC. The right password is typed, Return is pressed, and nothing follows.

`PamAuthenticator::promptInternal()` (`greeter/pamauthenticator.cpp`) emits `promptForSecret` first and keeps the question that the answer
belongs to afterwards:

```cpp
        Q_EMIT promptForSecret(msg);
    ...
    setDelayedReply(true);
    m_pendingPrompt = message();
```

The built-in page answers inside that signal (`Greeter.qml`, `onPromptForSecretChanged: authenticator.respond(password.text)`). There is no
question to answer yet, so `respond()` writes "Received prompt response, but no pending prompt was found!" and drops the password. The
worker then waits for an answer without a limit, and `tryUnlock()` starts no second check while the first one runs. Escape does not help.

KDE's ordinary page answers later, at Return, when the question is there. An answer that is given before that (Return pressed in the first
moment) is lost there, too, but the page stays usable: the field keeps what was typed, and the next try goes through.

## How it was seen (UNIT, 2026-12-24, E-1020)

kscreenlocker 6.8.4 of the pinned base, the real program with `--testing` and real PAM, in a KWin without a monitor. Each run typed a wrong
password, then the right one up to three times, the last time after Escape.

| Page | Runs | Result |
|---|---|---|
| the built-in one (`LockScreen.qml` broken with an unclosed bracket) | 3 | never opened; each log has the line above |
| KDE's ordinary one, unchanged | 3 | opened each time: twice at the first right password; once at the second, because the first Return had come before the question |

`master` at `5d4c9db` (2026-12-24) has the same order in `promptInternal()`, read and not run.

To see it on any PC with Plasma 6.8: copy `/usr/share/plasma/shells/org.kde.plasma.desktop` to `~/.local/share/plasma/shells/`, break the copy's
`contents/lockscreen/LockScreen.qml`, and run `/usr/libexec/kscreenlocker_greet --testing` (tried here only with the system's own file).

## A change that would do

Keep the question before anybody is told of it: move `setDelayedReply(true); m_pendingPrompt = message();` to the top of `promptInternal()`.
Not built and not tried. TGOS does not carry a patch: its own lock page answers after the signal, and gives way to KDE's ordinary page when it is
broken ([D-510](../decisions.md#d-510)).
