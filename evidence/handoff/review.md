# Independent review of the hand-off setup (2026-12-10, E-061)

Before the stick was written, four reviewers read the setup script, the stick's START-HERE.md, the hardware check and the records, each
with one lens, read-only; then a skeptic per lens tried to refute each finding (workflow `handoff-setup-review`).
Below: each finding as the reviewer wrote it, the skeptic's verdict, and what was done. Severity as the reviewer rated it (the skeptic
sometimes rated lower; see the verdict). Paths name the old PC's user as `user`.

**First round: 30 findings, 27 confirmed, 3 refuted; every confirmed one was dealt with before the stick was written.**

## First round

### the real PC

#### RP-1 (critical): confirmed

**Finding** (tools/set-up-this-pc.sh (identical copy on the stick); stick START-HERE.md; set-up-this-pc.sh lines 18, 136-137 (gh auth login --web), 154 (wrapper text), 197-204; START-HERE.md steps 5-6 (lines 50-61)): A fresh TGOS installed from TGOS's own ISO very likely has no web browser at all. Both sign-ins depend on one: the Claude login, and gh's --web login. The script, the launcher and START-HERE all promise "the browser that opens". Nothing checks for a browser, installs one or explains what to do without one. In practice the maintainer cannot finish the Claude sign-in on this PC, so the request "Claude ready to be signed in" is not met.

**Evidence given:** (1) The 0.1.7 base, bazzite@sha256:b0c3d99... (image/Containerfile:17 = <old-desktop> in evidence/M4/0.1.8/base/logs/compare/bazzite.txt:2), has no browser RPM: rpm-old-desktop.txt lists xdg-utils (2586) and kde-cli-tools (782) but no firefox, chromium, konqueror or falkon. image/build/build.sh adds none either.
(2) TGOS's ISO is bootc-image-builder's anaconda-iso built only from TGOS's kickstarts (lab/image-iso.sh:92-95). image/installer/*.ks contain no flatpak command.
(3) Stock Bazzite gets Firefox from its own ISO's embedded Flatpak list: ublue-os/bazzite installer/kde_flatpaks/flatpaks, first entry app/org.mozilla.firefox/x86_64/stable. TGOS does not use that list. bazzite-flatpak-manager (main branch) installs no apps; it only sets up remotes and overrides.
(4) The ISO-installed TGOS 0.1.6 desktop (evidence/M5/0.1.6/by-hand/13-desktop-and-its-messages.png) shows Steam, Lutris, Konsole, Bazaar, Portal and Dolphin in the task bar, but no browser.
(5) Claude Code's fallback still needs a browser: authentication.md says copy the URL, then "paste it into your browser".
(6) The lab ran with --yes and never checked for a browser (lab/handoff-setup-test.sh). E-061 calls only the sign-in itself untestable, yet whether a browser exists can be tested.
Failure on the real PC: the maintainer answers Yes to the GitHub sign-in. gh shows the code, the maintainer presses Enter, and xdg-open/kde-open finds no https handler (an error or KDE's "Open with" dialog). gh then polls for up to 15 minutes. If the maintainer presses Ctrl+C during that wait, the whole script stops before step 7: no launcher, no desktop icon, no Claude start. In the Claude window, after the theme screen, the login cannot open a browser, and the URL that "c" copies has nowhere to go.

**Skeptic:** Severity: critical, as the reviewer said. A fresh TGOS installed from TGOS's own ISO has no web browser, and the documented Claude sign-in needs one. Each link in the chain was checked:

- **No browser package in the base.** The base is digest b0c3d99... (image/Containerfile:17, the same as <old-desktop> in evidence/M4/0.1.8/base/logs/compare/bazzite.txt:2). Its package list (rpm-old-desktop.txt) has no Firefox, Chromium, Konqueror or Falkon. It only has xdg-utils (2586), kde-cli-tools (782), plasma-browser-integration (2001) and fedora-chromium-config (383, settings only). image/build/build.sh:25-28 adds only runtime dependencies.
- **No Flatpak on the ISO.** The 0.1.7 ISO's manifest summary (evidence/M4/0.1.7/iso/bib-manifest-summary-iso-interactive.txt) has exactly three sources: the TGOS container, one inline kickstart and 967 installer RPMs. image/installer/*.ks contain no flatpak command.
- **Nothing installs one after the install.** Bazzite's own ISO installs Firefox from installer/kde_flatpaks/flatpaks (first line app/org.mozilla.firefox) through its own install-flatpaks.ks, which TGOS does not use. bazzite-flatpak-manager on GitHub main contains no `flatpak install`; it only sets up remotes, overrides and cleanup. Bazzite's full repository tree (truncated:false) has no preinstall.d file.
- **The lab desktop agrees.** The 0.1.7 serial log shows the manager finishing inside the normal boot. In the ISO-installed 0.1.6 desktop (13-desktop-and-its-messages.png) every taskbar icon is an RPM app (bazaar:109, lutris:1513, steam:2363, konsole:935, dolphin:335, waydroid:2540), and there is no browser.
- **No document mentions a browser.** START-HERE, the install guide and the script never say to install one. The lab test never checks for one, although that can be tested.
- **The fallback also needs a browser.** authentication.md: "press c to copy the login URL... then paste it into your browser." Using another device would mean typing a long URL and a long code by hand, which is not realistic for a layman.

So START-HERE step 6, wrapper line 154 and script lines 18 and 203 all lead to a dead end. The maintainer could recover by installing Firefox from Bazaar (it is in the taskbar), but nothing tells them to.

GitHub is less affected: its device code can be entered on a phone at github.com/login/device. The claim that Ctrl+C during gh's wait stops the whole script is plausible but unverified (it depends on how gh handles SIGINT). The main finding does not depend on it.

**Done:** Fixed. Step 6 of the setup installs Firefox as a Flatpak of the user (Flathub, into the home folder) when no program opens https links, and makes it the default; without a browser it does not offer to start Claude and ends with the Bazaar instruction (round 2, FX-02). START-HERE names the fallbacks (Bazaar; `c` in Claude; github.com/login/device on a phone). The lab test checks that the test system has no browser before, that Firefox is then installed and the default for https links (read with xdg-mime over ssh), and that Firefox starts and draws a page (headless). No link was opened by xdg-open in a desktop session: that is first seen on the PC.

#### RP-2 (major): confirmed

**Finding** (tools/set-up-this-pc.sh (generated ~/.local/bin/tgos-claude); lines 150-160, the marker logic in the wrapper heredoc): The comment says "The first start passes the hand-off prompt". In fact the marker is written only when claude exits with status 0. A layman ends a session by closing the Konsole window, or by shutting the PC down. Konsole then sends SIGHUP, the wrapper dies before `touch`, and no marker is written. Every later click on the desktop icon starts a new session with "Read ~/tgos-handoff/START-HERE.md and continue the project." It also prints the "First start ... sign in" text again. With CLAUDE.md's "do not stop working", each click starts autonomous work from the stale hand-off state. START-HERE's "State at the hand-off" asks Claude to record the first physical result "carefully", which a repeated session could redo or duplicate. The reverse case is not verified: if Claude Code exits 0 when the maintainer aborts the onboarding with Ctrl+C (for example because no browser opened, RP-1), the marker is set without a sign-in and the hand-off prompt is never sent.

**Evidence given:** Wrapper line 157: `"$CLAUDE" "$FIRST_PROMPT" && mkdir -p ... && touch "$marker"`. The lab confirms that a killed session leaves no marker: lab/handoff-setup-test.sh:118-122 and evidence/handoff/setup-test.txt:210,214 ("first-start marker after the stop: absent"). That is the same as closing the window. START-HERE.md:58-61 tells the maintainer "Afterwards, start it with the desktop icon" and never says to end Claude with /exit.

**Skeptic:** The mechanism is real. Wrapper line 157 (`"$CLAUDE" "$FIRST_PROMPT" && mkdir ... && touch "$marker"`) writes the marker only after Claude exits with status 0. A non-interactive bash script keeps the default action for SIGHUP. So closing the Konsole window, or shutting the PC down, kills the wrapper before `touch` runs.

The lab shows the same for a killed first start: setup-test.txt:188 says "first-start marker after the stop: absent" (check at handoff-setup-test.sh:121; the reviewer's 210/214 point to an earlier version of the log). START-HERE:58-61 never tells the maintainer to end Claude with /exit. So in the likely case, every later click prints "First start of Claude Code: ... sign in ... in the browser that opens" and starts a new session with the hand-off prompt. The wrapper comment ("The first start passes the hand-off prompt") does not hold.

The consequences are overstated, so I rate it minor, not major:
- settings.json sets no permission mode, so a new session still asks before edits and commands. It is not unattended work.
- DEVELOPMENT.md and Claude's memory carry the current state, so a repeated "continue the project" is mostly harmless.
- The "redo the first physical result" risk is speculative.
- The reverse case (Claude exiting 0 when onboarding is aborted with Ctrl+C) is unverified.

The real harm is a misleading sign-in message every time and unwanted automatic starts.

**Done:** Fixed. The launcher's script decides by state: the hand-off prompt only while the project has no Claude session file (a `*.jsonl` in Claude's folder for it) and no marker; the marker is written only when a first start produced a session (round 2, FX-03), and it keeps later starts plain after Claude tidies old sessions away; a lock keeps the first start to one window. The lab test runs the script with a stand-in for claude in separate home folders (first start, after it, tidied sessions, a session without the marker, a first start without a session, a second click), and after the real first start it finds no session file and starts the launcher again (round 2, CL-08).

#### RP-3 (minor): confirmed

**Finding** (tools/set-up-this-pc.sh; lines 183-194 (step 8: sudo tgos status | tee, PIPESTATUS)): rc is sudo's exit status, and sudo also exits with 1 when it fails itself: three wrong passwords, or a user not in sudoers. In those cases tgos never ran, but the script prints "NOT MET: the failed checks ..." and "Saved ... the project's first result on real hardware". The file then holds only sudo's error lines. Also, `tee` empties an existing ~/tgos-handoff/first-status.txt on every run. A re-run answered with Enter (START-HERE: "Answer with Enter") replaces the first physical result, even when that run's sudo fails.

**Evidence given:** In docs/protected-gaming-mode.md:356-361, exit code 1 means "not met"; sudo uses the same code 1 for authentication failures. Lines 185-189 map rc 1 straight to NOT MET. Line 185: `tee "$HANDOFF/first-status.txt"` truncates the file without checking whether it already exists.

**Skeptic:** Line 185 takes rc from sudo (`PIPESTATUS[0]`). sudo exits 1 when it fails itself, for example after three wrong passwords. That is the same code tgos uses for "not met" (docs/protected-gaming-mode.md:357).

In that case lines 189 and 193-194 print "NOT MET: the failed checks ... are listed above" and "Saved ... the project's first result on real hardware". In fact tgos never ran, and the file only holds sudo's error lines.

Also, `tee` without -a empties first-status.txt on every run. Step 8 defaults to Yes, and START-HERE says "Answer with Enter". So a re-run replaces the first physical result, and a re-run with a failed sudo destroys it.

This is unlikely and has a small impact: the check can be repeated on the same PC, but the 'first' result is lost and the message is false. Minor.

**Done:** Fixed. `sudo -v` first (a refused password checks nothing and says so); the first result is never overwritten (later ones are `status-DATE.txt`); MET / NOT MET come from TGOS's verdict line together with the exit code. Tested in the lab with --yes (where the lab user's sudo needs no password and `sudo -v` is skipped) and, since round 2 (CL-04), through a terminal with a sudo that asks for a password: three wrong passwords, then the right one.

#### RP-4 (minor): confirmed

**Finding** (tools/set-up-this-pc.sh; line 39 (location check) and line 66 (cp -r "$HERE"/. "$HANDOFF"/)): After the first run the script also sits in ~/tgos-handoff, the obvious place to re-run it once the stick is gone. Running `bash ~/tgos-handoff/set-up-this-pc.sh` passes the check on line 39, because SHA256SUMS and repo/tgos.bundle are there. Line 66 then copies the folder onto itself. GNU cp refuses ("... are the same file", exit 1), and set -e ends the script at step 2 without an explanation. This contradicts the header ("so the script can be run again") and the re-run advice on lines 59 and 97.

**Evidence given:** HERE == HANDOFF in that case. cp never copies a file onto itself, and under `set -euo pipefail` (line 21) the non-zero status ends the script.

**Skeptic:** If the script is run as `bash ~/tgos-handoff/set-up-this-pc.sh`, HERE is the same folder as HANDOFF.

- The check at line 39 passes, because SHA256SUMS and repo/tgos.bundle are there.
- The checksum check at line 64 passes too.
- Line 66 then copies the folder onto itself (`cp -r ~/tgos-handoff/. ~/tgos-handoff/`). GNU cp refuses to copy a file onto itself ("... are the same file") and exits 1.
- Under `set -euo pipefail` (line 21) the script stops at step 2. Only cp's message is shown, with no explanation.

The documented way is to run it from the stick, so the impact is low. Still, the intent of the line-39 check is not enforced. The messages at lines 59 and 97 only say "run this again". Running it from ~/tgos-handoff is natural once the stick is gone, or for a later Claude session. Minor.

**Done:** Fixed. The script no longer copies its folder onto itself; the lab test runs it from `~/tgos-handoff`.

#### RP-5 (minor): confirmed

**Finding** (tools/set-up-this-pc.sh; lines 197-204 (step 9 and the closing text); wrapper lines 152-157): After step 9 has already started Claude in a new Konsole window, the closing text still says "Claude Code: click 'TGOS development (Claude Code)' on the desktop". It also repeats that "The first start asks you to sign in". The window started by `setsid -f konsole` from Dolphin's panel may also open without focus, behind Dolphin (Wayland activation; not verified). A layman who follows the last instruction starts a second Konsole. The marker is written only when the first session ends, so the second session also gets the hand-off prompt. The maintainer goes through onboarding and login twice, and two Claude sessions "continue the project" in the same ~/tgos working tree at the same time: conflicting edits and git index.lock errors. The same happens whenever the icon is clicked while the first session is still open.

**Evidence given:** Lines 201-204 are printed unconditionally after line 198 has started the window. The wrapper has no lock and no check for a running first session.

**Skeptic:** Lines 201-204 are printed every time, even right after line 198 has started Claude in a new Konsole window. So the last thing the maintainer reads tells them to click the desktop icon, and repeats that the first start asks for a sign-in.

The wrapper (lines 148-163) takes no lock. Its marker is written only after a first session ends. So a click while the first window is still open starts a second onboarding and sign-in, and a second session with the same hand-off prompt, in the same ~/tgos.

This needs the maintainer to click while the first session runs. That is plausible, because the last instruction says to do it. Whether the new window opens behind Dolphin on Wayland is unverified. The default permission mode (no override in settings.json) limits the damage. Minor.

**Done:** Fixed. After step 11 started Claude, the closing text says so instead of sending the maintainer to the icon; the lock of RP-2 keeps a second click from starting a second first session.

#### RP-6 (minor): confirmed

**Finding** (tools/set-up-this-pc.sh; DEVELOPMENT.md; set-up-this-pc.sh line 19; DEVELOPMENT.md line 229 (E-061: "the setup changes nothing outside it")): The script says "Nothing outside your home folder is changed", and E-061 says the setup changes nothing outside the home folder. Step 6 runs `brew install gh` into /home/linuxbrew/.linuxbrew, which is Homebrew's shared prefix, not $HOME. The lab's before/after check covers only the verdict, /etc, the packages and the booted image, so it cannot catch this. It is a small overclaim, against the project's rule on exact claims.

**Evidence given:** Line 125 sets BREW=/home/linuxbrew/.linuxbrew/bin/brew. Line 130 then runs `"$BREW" install -q gh`, which writes Cellar and bin entries there.

**Skeptic:** Line 19 says "Nothing outside your home folder is changed". But lines 125 and 130 run `brew install gh` into /home/linuxbrew/.linuxbrew. That is Homebrew's shared folder (/var/home/linuxbrew on TGOS), not $HOME; Homebrew puts gh's Cellar and bin entries there. The lab harness itself has to undo this with `brew uninstall gh` (handoff-setup-test.sh:48).

E-061 (DEVELOPMENT.md:229) repeats the claim ("the setup changes nothing outside it"). The lab's before/after check covers the verdict, /etc, the packages and the booted image, so it cannot catch this.

It is a small wording overclaim, against the project's rule on exact claims. It harms nothing. Minor.

**Done:** Fixed. The script and E-061 say exactly what changes: outside the home folder only Homebrew's `/home/linuxbrew` (gh). The lab compares the verdict, which files in /etc differ from the image and (since round 2, FX-08) their contents, layered packages, the booted image and the system's Flatpaks before and after, and lists the Homebrew packages that were added.

### security and privacy

#### SEC-1 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; lines 33-34 ("Before: nothing, if TGOS goes on the Toshiba disk") and item 7, lines 62-64): If the maintainer takes the recommended path (TGOS on the Toshiba disk, Windows kept), START-HERE tells them nothing needs doing about the signing keys. Item 7 only asks them to move the keys "before you wipe or give away the old PC", which will never happen because the old PC is this same PC. So both private update keys (main and spare) stay on this PC with no end date: in the folder on the Windows disk, which has no BitLocker, and inside the old WSL lab disk. Meanwhile the same PC becomes the TGOS development machine, with an AI agent that has a shell, games, and a Windows partition that TGOS can mount. This breaks the project's own key rule. Even a maintainer who follows item 7 would only delete the folder: the lab's copy (/srv/tgos-lab/keys/image-signing inside C:\tgos-lab\wsl\ext4.vhdx) is not mentioned as something to remove.

**Evidence given:** START-HERE.md:20 ("The new machine is the same PC"), :33-34, :62-64. docs/threat-model.md:319-321 (R8): "The spare and its passphrase belong offline", "never on the build PC or in the lab", and "both private keys are still on the development PC". .github/workflows/image.yml:28: "Keep the spare offline, never on the build PC." DEVELOPMENT.md:317 lists moving the spare off this PC as the maintainer's open step. Stick memory project-move-to-linux-2026-12-10.md:21-22 names both places. We listed C:\Users\<user>\TGOS signing keys (names only): READ ME.txt, TGOS update key (main).txt, TGOS update key (spare).txt. Session facts: no BitLocker on the Windows disk.

**Skeptic:** All citations check out. START-HERE.md:20 says the new machine is the same PC. :33-34 says "Before: nothing" for the Toshiba path. Item 7 (:62-64) ties moving the keys to "Before you wipe or give away the old PC", and on the recommended dual-boot path that never happens. The folder is still there today with both keys (we listed file names only: READ ME.txt, main, spare). The stick's memory note project-move-to-linux-2026-12-10.md:21-22 names the second copy in the old lab (/srv/tgos-lab/keys/image-signing). Item 7 mentions that copy, but its action only covers "that folder". The rule being missed is threat-model.md:319-321 (R8): the spare belongs offline, "never on the build PC or in the lab"; image.yml:28 says the same. So for the path the maintainer is told to take, START-HERE gives no step that will ever fire.

True severity is lower than major. The exposure is older than the hand-off: R8 already records "both private keys are still on the development PC". DEVELOPMENT.md:317 lists the move for the maintainer, and the next session reads section 5a first. The move does not make the exposure bigger: on TGOS the keys sit on the Windows disk, which is not mounted by default, instead of in the agent's working home folder. What is wrong is a stale instruction at the very moment the maintainer follows a checklist, so the step will most likely never be done. We grade it minor, but it is cheap and worth fixing now.

**Done:** Fixed in START-HERE: step 0 (before the installer, for either disk) copies the key folder to a second, offline stick and then removes it from Windows; step 7 for the same PC, with the old lab's copy. DEVELOPMENT.md section 5a says the same. Deleting the old lab's copy is the maintainer's decision.

#### SEC-2 (major): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\set-up-this-pc.sh; lines 136-137 (the GitHub sign-in, Enter = yes); START-HERE.md:55 and :65): Pressing Enter at the setup's GitHub question signs the maintainer in. That leaves a long-lived gh token on the PC in the same account the maintainer games in. The token has `repo` scope (full control of all the account's repositories) and `read:org`, plus `workflow` when Git sign-in is accepted. Any program running as that user can read it with `gh auth token`: a game, a mod, a launcher, a Wine/Proton program, or a misled agent. Push rights equal the signing key, because the sign and dev jobs run .github/scripts/sign.sh and dev.sh from the pushed commit with TGOS_SIGNING_KEY in their environment. A push of a changed dev.sh to `dev` therefore hands out the key. With the key, that program can publish a signed update that every TGOS PC installs within a day. START-HERE only says "Claude needs this to publish", and the open decision about branch and tag rules does not close this path. The Windows PC had the same exposure through Git Credential Manager; the hand-off carries it over by default instead of reducing it.

**Evidence given:** set-up-this-pc.sh:136-137. image.yml:25: "the secret can be read by any workflow that somebody with push rights adds"; image.yml:101-108 and :125-132 run scripts from the checked-out pushed tree with SIGNING_KEY. docs/threat-model.md row A5: whoever has an update key and can publish replaces the system on every TGOS PC within a day; R8 lines 314-315. gh source login_flow.go: minimumScopes "repo", "read:org". gh manual: "gh will fallback to writing the token to a plain text file".

**Skeptic:** The facts hold.
- set-up-this-pc.sh:35-36,136-137: the prompt is [Y/n], so Enter means yes, and `gh auth login --web` runs.
- gh's web flow asks for "repo", "read:org" and "gist" (cli/cli internal/authflow/flow.go), plus "workflow" when Git setup is accepted.
- Tokens do not expire unless --expiring or the expiring_credentials setting is used (GitHub changelog 2026-10-21: opt-in).
- The gh manual says the token goes into the system credential store, with a "fallback to writing the token to a plain text file". Either way, any process of the user can get it with `gh auth token`.
- image.yml:110-132: a push to `dev` runs .github/scripts/dev.sh from the pushed commit with SIGNING_KEY. Lines 12-14 say dev builds use the same key. Changing .github/scripts/ needs only `repo` (the `workflow` scope covers only .github/workflows/).
- So push rights mean the key, as image.yml:25 and R8 (threat-model.md:314-315) already say. START-HERE:55 says only "Claude needs this to publish", and item 8's rules for main and the tags leave `dev` open.

This is not new, though. gh was already signed in on the Windows PC (evidence/M4/0.1.7/github-publish.txt:2, `gh run view RUN --log`), games ran in that same account, and R8 already names the build PC as the likely theft route. The hand-off makes no false claim and nothing fails because of it, so "major" overstates it. It is a real, older exposure that the hand-off copies without telling a layman what the sign-in grants. True severity: minor for this deliverable. A separate account would not help against a misled agent, because the agent runs in the development account.

**Done:** Documented, decision open: the setup's GitHub question and START-HERE step 5 say plainly what a sign-in allows; DEVELOPMENT.md section 6 records that a push token on the development PC is as good as the update key, with the options (a separate key for -dev images, an environment limited to v* tags, branch and tag rules, signing outside GitHub).

#### SEC-3 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\set-up-this-pc.sh; line 137: `"$GH" auth login --hostname github.com --git-protocol https --web && "$GH" auth setup-git`): In a terminal with HTTPS chosen, gh asks the maintainer itself: "Authenticate Git with your GitHub credentials?" (default yes). If the maintainer answers No, gh leaves Git alone and does not request the `workflow` scope. The script then runs `gh auth setup-git` anyway, so Git uses the token against the maintainer's explicit answer. Because that token lacks `workflow`, any later push that changes .github/workflows/* is refused by GitHub ("refusing to allow an OAuth App to create or update workflow ... without workflow scope").

**Evidence given:** gh source pkg/cmd/auth/shared/git_credential.go: Prompter.Confirm("Authenticate Git with your GitHub credentials?", true); "workflow" is added only when gh is already the helper or the user chose setup. login_flow.go: the prompt runs when `opts.Interactive && gitProtocol == "https"`, which is true in Dolphin's terminal.

**Skeptic:** I checked gh's source (cli/cli trunk).
- login.go sets Interactive when the terminal can prompt and no token was given. That is true in Dolphin's terminal.
- shared/login_flow.go runs the Git question when `opts.Interactive && gitProtocol == "https"`, before the browser step.
- shared/git_credential.go asks Confirm("Authenticate Git with your GitHub credentials?", true). It adds "workflow" only if gh is already Git's helper or the user says yes. If the user says no, gh skips Git setup.

The login still succeeds and exits 0, so line 137's `&& "$GH" auth setup-git` then makes gh Git's helper anyway, against the maintainer's explicit no. The token lacks `workflow`, so GitHub will refuse later pushes that change .github/workflows/*. This only happens if the maintainer departs from START-HERE's "Answer with Enter" (Enter is yes there). In the yes case the extra call does nothing useful. Minor.

**Done:** Fixed. The setup no longer runs `gh auth setup-git` after the maintainer's own answer; if Git was not given the sign-in, it says how to do it later.

#### SEC-4 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\set-up-this-pc.sh; line 19 ("Nothing outside your home folder is changed"); DEVELOPMENT.md:229, E-061 ("the setup changes nothing outside it")): Step 6 runs `brew install gh`, which writes into Homebrew's shared folder /home/linuxbrew/.linuxbrew (that is /var/home/linuxbrew, outside the maintainer's home); Homebrew also updates itself there. The lab's before/after comparison covered only /etc, the rpm packages and the booted image, so E-061's wider statement goes beyond what was checked. The project's rule is not to overclaim results.

**Evidence given:** set-up-this-pc.sh:125 and :130. evidence/handoff/setup-test.txt:92-93 ("installing gh with Homebrew ... gh version 2.106.1") and :207-214 (what was compared: the verdict, /etc, the layered packages, the booted image).

**Skeptic:** set-up-this-pc.sh:19 says "Nothing outside your home folder is changed". But lines 125-130 run `brew install gh` in /home/linuxbrew/.linuxbrew (that is /var/home/linuxbrew, outside /var/home/USER), and brew may update itself there as well. The lab run did install it (evidence/handoff/setup-test.txt: "installing gh with Homebrew ... gh version 2.106.1"). The before/after comparison (end of the log) covers only the verdict, /etc, the layered packages and the booted image.

E-061 (DEVELOPMENT.md:229) therefore overclaims with "the setup changes nothing outside it". The system is not harmed, but a record states more than was checked. Minor.

**Done:** Fixed with RP-6.

#### SEC-5 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\set-up-this-pc.sh; line 96: `curl -fsSL https://claude.ai/install.sh | bash`): The official installer only compares the binary's SHA-256 with a manifest downloaded from the same server, and never checks the manifest's GPG signature. Anthropic's docs say Linux binaries are not code-signed and that native-installer users should check the signed manifest themselves. On the machine that will hold the project's GitHub push rights, the setup therefore trusts the download server alone, and it pipes an unsigned script from the network straight into bash. The signed dnf repository is not a good alternative here: on this bootc system it means layering, which LAB-NOTES advises against.

**Evidence given:** install.sh (fetched 2026-12-10, 261 lines): it downloads manifest.json and compares sha256, with no gpg, .sig or fingerprint step. code.claude.com/docs/en/setup.md, "Binary integrity and code signing": Linux "binaries are not individually code-signed"; for the native installer, "verify integrity with the manifest signature above".

**Skeptic:** I read today's installer without running it: https://claude.ai/install.sh redirects (302) to downloads.claude.ai/claude-code-releases/bootstrap.sh. It downloads manifest.json from the same host and compares sha256 only. It never fetches manifest.json.sig and has no gpg or fingerprint step. Then it runs `"$binary_path" install`. In both download paths the binary is checked against manifest.json.

The docs (setup.md, "Platform code signatures") say: "Linux: binaries are not individually code-signed". For downloads from the bucket or the native installer they say to verify integrity with the manifest signature. The fingerprint printed there (31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE) matches the reviewer's. So the first install trusts only HTTPS and the download host.

The benefit of fixing it is limited. Native installs update themselves in the background from the same host, and the docs do not say the updater checks the signature, so the check protects mainly the first install. A failed check must also not leave the maintainer without Claude. The dnf route would mean layering a package on the system, which LAB-NOTES.md:29-37 advises against. Minor: hardening that Anthropic's own docs recommend.

**Done:** Fixed. The setup does what the documentation describes and the installer leaves out: it checks the release's manifest.json against Anthropic's release key (fingerprint pinned in the script, as published), the program against the signed checksum, then lets it install itself. The lab shows a real release accepted; tests/test_setup_verify.py shows the refusals with throwaway keys (round 2, FX-06). A failed check no longer points to Anthropic's unchecked installer (round 2, BG-2).

#### SEC-6 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; lines 5-6 ("SHA-256 67f807a8..., written unchanged to the start of the stick"); the same claim in DEVELOPMENT.md:280): The stick's installer area is not the release ISO byte for byte. Adding the third partition rewrote the partition tables, and the media-check checksum was implanted again, so the stick does not hash to 67f807a8. Anyone who checks the stick against that number gets a mismatch. "Test this media" only proves the stick matches the checksum the stick builder implanted itself, not the release. The integrity statement next to the hash promises a check that cannot be done as written.

**Evidence given:** evidence/physical/usb-stick-0.1.7.txt: 66 bytes in the system area (partition tables) and 83 bytes in the primary volume descriptor (the implanted checksum) differ from the release ISO, and the checksum was "implanted again (implantisomd5 --force)"; only the installer's files and boot partitions are byte-identical.

**Skeptic:** evidence/physical/usb-stick-0.1.7.txt:11-17 records three things. With the third partition, the untouched installer failed the media check. The checksum was then implanted again (implantisomd5 --force). And 66 bytes in the system area plus 83 bytes in the primary volume descriptor now differ from the release ISO.

So START-HERE.md:5-6 ("written unchanged to the start of the stick", next to SHA-256 67f807a8...) and DEVELOPMENT.md:280 ("the 0.1.7 installer, unchanged (partitions 1 and 2 ...)") are not accurate. Hashing the ISO-sized start of the stick will not give 67f807a8, and "Test this media" checks against the checksum the stick builder implanted, not the release's.

The same record's line 16-17 claim that "both boot partitions are byte for byte those of the release ISO" is also too broad. GPT partition 1 begins at sector 64, which is byte 32768 (line 9). That is exactly the changed volume descriptor block (usb-stick-0.1.7-build.sh:39 counts bytes 32768-34815 as that area). Practical harm is small: every file, the boot code and the EFI partition are identical, and the media check passes. But it is an overclaim in a project that forbids them. Minor.

**Done:** Fixed. START-HERE and DEVELOPMENT.md say what is the release's (every file, the boot code, the EFI partition) and what differs (149 bytes of partition tables and media checksum).

#### SEC-7 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\plans\0.1.8-workflow.js; plans/0.1.8-workflow.js:11-15,27,135; plans/docs-to-0.1.7-workflow.js:10-12; plans/facts-0.1.7.md:4; claude/memory/tgos-lab-environment.md:20-22; claude/memory/project-move-to-linux-2026-12-10.md:22; tools/redact.py:17): These stick files contain the old Windows user name in paths (C:\Users\<name>\...). The public repository has kept that name out completely. On TGOS, tools/redact.py's `--user` defaults to $USER, which is the new Linux name, so the usual pre-commit redaction no longer catches the old name. START-HERE (lines 93-94) points the next session at plans/0.1.8-workflow.js to reuse, and the notes are read every session. Anything copied from them into evidence, docs or scripts would publish the name.

**Evidence given:** Searching tracked files for the Windows user name: 0 files. The stick files listed above contain it. redact.py:17: `default=os.environ.get("USERNAME") or os.environ.get("USER")`, and it accepts only one user name.

**Skeptic:** A search finds the old Windows user name in these stick files:
- plans/0.1.8-workflow.js:11-15, 27, 135
- plans/docs-to-0.1.7-workflow.js:10-12
- plans/facts-0.1.7.md:4
- claude/memory/tgos-lab-environment.md:20, 22
- claude/memory/project-move-to-linux-2026-12-10.md:22

`git grep` over all branches and tags, and `git log --all -S`, find it in no tracked file and nowhere in the history. evidence/README.md:39 shows the project removed it on purpose (616 places).

tools/redact.py:17 defaults --user to $USERNAME or $USER and takes only one name. On TGOS, $USER is whatever the maintainer types in the installer. No other check (tests, linkcheck, hooks) looks for the old name. So on the new machine the usual redaction step no longer catches it.

A leak still needs a future session to copy such a path into a committed file. Earlier sessions wrote "the user's home folder" instead, and START-HERE.md:93-94 already warns that the plans' paths are the old PC's. Low likelihood, but the safety net really is gone. Minor.

**Done:** Fixed. The setup writes the old PC's user names, found in the notes and plans, into `~/.config/tgos/redact-names` (outside the repository, readable by the user only); `tools/redact.py` now reads that file and takes several names (tests). START-HERE and the notes tell the next session.

#### SEC-8 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\repo\tgos.bundle; commit a8f775a "Initial commit" (public history; in the bundle); relates to set-up-this-pc.sh:89-90 and the gh sign-in at :137): This existed before the hand-off. The repository's first commit, made on github.com, carries a personal gmail address instead of the no-reply address used everywhere else, so the address is public and also in the stick's bundle. The setup's no-reply identity (lines 89-90) covers only commits made on this PC. Commits that GitHub creates itself use the account's e-mail setting, which was evidently not private on 2026-12-08. That includes merge commits from `gh pr merge`, and edits or merges on github.com, which the new gh sign-in makes easy for Claude.

**Evidence given:** `git log --all --format=%ae`: 50 commits use 366790058+mattgrass2001-bit@users.noreply.github.com and 1 (a8f775a, 2026-12-08) uses a gmail address. `git branch -r --contains a8f775a` returns origin/main, origin/dev and origin/next; `git tag --contains` returns v0.1.6 and v0.1.7.

**Skeptic:** `git log --all`: 50 commits use the no-reply address. One, a8f775a (2026-12-08), was created on github.com (committer "GitHub <noreply@github.com>") and has a personal gmail author address. It is in origin/main, dev and next and in the tags v0.1.6 and v0.1.7, so it has been public since the repository became public. evidence/M4/0.1.6/public-repository-check.txt searched only for keys and tokens, not e-mail addresses, so this is not handled anywhere else. The inference is sound: with "Keep my email addresses private" on, GitHub would have used the no-reply address for a commit it made itself.

The hand-off adds nothing, though. The bundle copies history that is already public. gh was already signed in on Windows (github-publish.txt:2). All three merge commits so far were made locally with the no-reply address, so the forward risk (`gh pr merge`, edits on github.com) is speculative. A real privacy issue, older than the hand-off. Minor.

**Done:** Left to the maintainer: it is their GitHub setting (START-HERE step 8). The public history is not rewritten.

### the maintainer's steps

#### LP-01 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Step 3, lines 46-47 ("The blue screen waits only 10 seconds for a key: press the down arrow, then Enter: 'Enroll MOK', 'Continue', 'Yes' ...")): Step 3 claims there are only 10 seconds, which is false for this screen. After an installation the installer sets `mokutil --timeout -1`. MokManager therefore opens straight on its menu, with "Continue boot" preselected, and waits. The 10-second "Press any key" countdown belongs to a different screen: the one after `mokutil --delete` (guide §7.3). The made-up deadline rushes the maintainer at the one step where the guide says "Do not just press Enter here".

If a countdown ever did appear, the keys given would be wrong. That can happen because line 31 of the kickstart ignores a failed `--timeout` with `|| true`. The first key only stops the countdown, and the menu then opens on "Continue boot". The Enter that follows chooses "Continue boot", which drops the key request, and TGOS then fails with "bad shim signature".

The short version also loses two things from the guide:
- each of the first three screens needs its own down arrow ("View key 0" and "No" are preselected);
- the way out if it goes wrong (§7.2).

**Evidence given:** - image/installer/interactive.ks:31 `mokutil --timeout -1 || true`.
- evidence/M5/0.1.7/iso/tgos-iso-mokmanager.serial lines 1-3: shim starts from Boot0004 and "Perform MOK management" is drawn at once, with no countdown.
- evidence/M5/0.1.4/by-hand/07-mokmanager.png shows the menu with "Continue boot" highlighted and no timer. 24-mokmanager-waits-10-seconds.png ("Booting in 10 seconds") is the §7.3 delete case.
- Guide lines 175-190: "shows a blue screen ... and waits", the table, and "'Continue boot' ... drops the request, and TGOS then does not start". Line 599: "it waits for you".

**Skeptic:** The 10-second claim is wrong for this screen. image/installer/interactive.ks:31 runs `mokutil --timeout -1` before it queues the key, and MokManager then skips its countdown and waits.

The lab evidence agrees:
- evidence/M5/0.1.7/iso/tgos-iso-mokmanager.serial lines 1-3: shim starts from Boot0004 and draws "Perform MOK management" straight away, with "Continue boot" highlighted and no "Press any key" screen.
- evidence/M5/0.1.4/by-hand/07-mokmanager.png shows the same menu with no timer.
- 24-mokmanager-waits-10-seconds.png ("Booting in 10 seconds") is the mokutil --delete case of guide §7.3.
- The guide says the screen "waits" (line 176) and "it waits for you" (line 599).

START-HERE:46-47 also:
- leaves it unclear that each of the first three screens needs its own down arrow ("View key 0" and "No" are preselected);
- drops "never Continue boot / do not switch off";
- drops the way out (§7.2).

The finding's second scenario (the keys go wrong if a countdown appears) needs a failed `mokutil --timeout`. The `|| true` would hide that failure, but the lab never saw it, so it is secondary.

Severity: major, as a false instruction at the most error-prone step. The practical risk is moderate, because "down arrow, then Enter" is right for the first screen.

**Done:** Fixed. Step 3 no longer names a time limit: the screen waits; one arrow per screen; never "Continue boot"; the way out (guide section 7.2).

#### LP-02 (major): refuted

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Step 1, line 36 ("Plug it in, restart ..."). The same happens whenever the maintainer plugs the stick into Windows to read START-HERE.md, which exists only on the stick.): The maintainer plugs the stick into the running Windows PC, and START-HERE does not repeat the guide's warning to press Cancel if Windows offers to format the stick.

The stick's partition 1 is a GPT "Microsoft basic data" partition that holds the installer in ISO9660 form. Windows cannot read ISO9660 on a USB disk, so it offers to format that drive. Clicking "Format disk" wipes the installer, and the stick can no longer install TGOS. Making it again needs the stick image, which sits in a temporary folder, plus an administrator tool. A layman cannot do that alone.

**Evidence given:** - The release ISO's partition table, read here (read-only): GPT entry 1 is type ebd0a0a2-b9e5-4433-87c0-68b6b72699c7 (Microsoft basic data), named 'ISO9660', sectors 64-12051639. Entry 2 is the EFI System partition.
- The stick keeps this layout (evidence/physical/usb-stick-0.1.7.txt line 9), and Windows mounts the stick's partitions (line 22: it shows TGOS-DATA).
- Guide line 122: "If Windows then offers to format the stick, press Cancel."

**Skeptic:** The premise is half right; the harm it claims does not happen.

Windows does mount the installer partition. On this PC right now the stick is disk 2: partition 1 is drive E: with file system "Unknown" and size 0, and TGOS-DATA is F:. So a "format" prompt is plausible.

But "Format disk wipes the installer" is wrong. The release ISO's GPT entry 1 carries the attributes 0x1000000000000001 (read-only bit 60 plus required), and Windows enforces them. Two read-only queries on this PC showed it:
- \\.\E: IOCTL_DISK_IS_WRITABLE fails with error 19 (write-protected); IOCTL_VOLUME_GET_GPT_ATTRIBUTES returns 0x1000000000000001.
- \\.\F: (TGOS-DATA) is writable, with attributes 0x0.

A format of E: from Explorer therefore ends in "write protected", and the installer stays intact. One part of the finding is also inaccurate: the stick image is no longer in the scratchpad.

What remains is a possibly confusing dialog: a nit, not a defect.

**Done:** Refuted (Windows cannot format the installer partition: its GPT attributes make it read-only). The guide's "press Cancel" line was added anyway.

#### LP-03 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Lines 29-31 ("Checked for this PC ... Nothing has to be changed in TGOS for this hardware. The setup in step 5 was tried out on an installed TGOS 0.1.7 in the lab."), and steps 1-4 (lines 36-49)): This overclaims, and it leaves the first real start without a way out.

To a layman the paragraph reads like a test on this PC. It was a file check inside the image, with nothing started on this PC. The setup test was a virtual machine run with --yes, so no sign-ins were done. "Nothing has to be changed in TGOS for this hardware" says more than a file check can show; the record itself says which Wi-Fi driver takes the card shows only on the PC.

No physical PC has ever run TGOS, yet steps 1-4 have no way out if:
- the installer's screen stays black on the RX 9070 XT, or
- Protected Gaming Mode hangs or stays black on the first start.

The guide's ways out are missing: "Troubleshooting" then basic graphics mode for the installer, and for the first start, tapping an arrow key in the 5-second boot menu and choosing "General (developer) mode". Also missing is what normally happens at the first start: one automatic restart by Bazzite's hardware setup, Bazzite's welcome window, and Steam downloading about 480 MB and then asking to sign in.

**Evidence given:** - evidence/handoff/hardware-support-0.1.7.txt header: "It is not a test on the hardware: that comes with TGOS's first start on the PC", and the note that wl and rtw89 both match the Wi-Fi card.
- DEVELOPMENT.md:229 (E-061): "(a) A file check, nothing booted on the PC" and "Not testable in the lab: the Claude sign-in".
- evidence/handoff/setup-test.txt line 48: run with `--yes`.
- Guide line 3: "No physical PC has run TGOS yet". Guide lines 199-206 (the first start), line 526 (first row of §7), line 531 (black installer screen).

**Skeptic:** The wording overclaims. START-HERE:29-31 tells a layman "Checked for this PC ... Nothing has to be changed in TGOS for this hardware." It does not say that this was a file check with nothing started on the PC. The record itself says:
- "It is not a test on the hardware" and "which driver takes the card shows only on the PC" (hardware-support-0.1.7.txt:10-13);
- "(a) A file check, nothing booted on the PC" (E-061).

The setup test was a VM run with --yes (setup-test.txt:48), so no sign-in was tried.

START-HERE also never tells the maintainer that this will be the first start of TGOS on any real PC (guide:3). It gives no way out for:
- a black installer screen (guide:531, Troubleshooting, then basic graphics mode);
- a hang or black screen at the first start (guide:200 and 526, General mode from the 5-second menu).
It also does not warn about the one automatic restart (guide:199-200).

One thing softens this: Windows stays, and step 4 says how to start it, so the maintainer can get back to Claude on Windows.

Severity: major. It breaks the project's rule against overclaiming, and recovery is missing on the riskiest boot. It is not critical, because of the Windows path.

**Done:** Fixed. START-HERE says that the hardware check was a check of files and that this is the first start on real hardware, and gives the ways out (basic graphics mode, General mode, Windows).

#### LP-04 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Steps 5-6, lines 55 and 58-60. Also tools/set-up-this-pc.sh:137 (`gh auth login ... --web`) and the launcher text at :154 ("sign in ... in the browser that opens").): Both sign-ins need a web browser to open on the freshly installed TGOS: GitHub's `gh auth login --web`, and Claude Code's login at its first launch. Neither was ever tried:
- The lab ran the setup with --yes, so no GitHub sign-in, and Claude was stopped at its first screen.
- E-061 says the Claude sign-in was not testable.
- The image has no browser in /usr/share/applications. Bazzite ships browsers as Flatpaks, and whether an ISO install of TGOS has one was never checked.

Step 6 also states as fact that Claude then "begins by itself" with the first prompt, which nobody has seen happen.

If no browser opens, the maintainer is stuck at the step that matters most ("Claude ready to be signed in"). Both tools have documented fallbacks, but START-HERE mentions none of them.

**Evidence given:** - setup-test.txt line 48 (`bash set-up-this-pc.sh --yes`), line 94 ("later: gh auth login"), lines 147-192 (stopped at "Choose the text style").
- DEVELOPMENT.md:229.
- Task facts: Firefox is not in the image's /usr/share/applications.
- Claude Code docs, authentication.md: "If the browser doesn't open automatically, press c to copy the login URL", and a code can be pasted at "Paste code here if prompted".

**Skeptic:** This is worse than the finding says: a fresh TGOS 0.1.7 install most likely has no web browser at all.
- Packages: 0.1.7's base (bazzite@sha256:b0c3d992..., pinned in image/Containerfile) lists 2,645 packages with no browser (evidence/M4/0.1.8/base/logs/compare/rpm-old-desktop.txt: no firefox, chromium, konqueror or falkon; lutris and bazaar are there).
- Installer: Bazzite gets Firefox from Flatpaks that its own installer adds (its ISO kickstart includes install-flatpaks.ks). TGOS's installer adds only interactive.ks, protected-kargs.ks and update-source.ks, with no Flatpak step.
- First boot: Bazzite's bazzite-flatpak-manager installs no apps; it only sets remotes and overrides (checked in Bazzite's source).
- Lab desktops: the hand-installed ones show no Firefox icon in the bar (0.1.5 by-hand/18, 0.1.6 by-hand-public/10; the orange icon has no globe and is likely Lutris).

Claude Code's docs: the first launch "opens a browser window". The fallback is to press c and "paste it into your browser", which still needs a browser. So step 6 and the launcher text (set-up-this-pc.sh:154) describe a flow that likely cannot happen.

gh (set-up-this-pc.sh:137) is less affected: its device code can be typed at github.com/login/device on a phone.

Neither sign-in was tried (setup-test.txt:48, 94 and 147-192; E-061). "Claude then begins by itself" was never observed.

Severity: at least major, likely critical. The maintainer would be stuck at the Claude sign-in with no instruction.

**Done:** Fixed with RP-1; step 6 no longer says that Claude begins by itself as a fact.

#### LP-05 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; "Before" (lines 33-34), step 7 (lines 62-64), compared with lines 20-23): One wrong click in the installer could destroy the only copies of the signing keys, and START-HERE does not guard against it.

"Before: nothing, if TGOS goes on the Toshiba disk" contradicts the guide, which says to back up what you need before an installation that erases the disk you mark. On this PC, the folder "TGOS signing keys" (main and spare update keys) and the old lab are both on the Samsung (Windows) disk. The spare key exists nowhere else, and GitHub's secret copy of the main key cannot be read back. A wrong mark in Installation Destination, followed by step 2's "Delete all, Reclaim space", erases them for good, together with Windows and its 1.38 TB.

Step 7 also still talks about "the old PC" ("Before you wipe or give away the old PC"), although lines 20-23 say the new machine is this same PC. A layman may conclude there is no old PC to worry about.

**Evidence given:** - START-HERE lines 20-23 ("Installing it on the NVMe erases ... the folder 'TGOS signing keys' and the old lab"), lines 33-34, lines 62-64 ("copies of both keys, main and spare ... in your user folder, and in the old lab").
- Guide lines 92-94: "Back up what you need, and unplug disks that must not be touched."

**Skeptic:** Verified: the folder "TGOS signing keys" (main and spare key files) is in the Windows user folder on disk 1, the Samsung 980 PRO that holds C:. The old WSL lab is on C: too. GitHub's copy of the main key is a write-only secret, and DEVELOPMENT.md:317 still asks the maintainer to move the spare off this PC, so its only copies are on this disk.

START-HERE:33 ("Before: nothing") departs from the guide's "Back up what you need" (guide:92-94). START-HERE:62-64 still speaks of "the old PC", although lines 20-23 say it is the same PC.

A wrong mark in Installation Destination, followed by "Delete all", would erase Windows, its 1.38 TB and the only spare key.

Severity: major by consequence. The likelihood is low, because step 2 is explicit and the lab showed that an unmarked disk stays untouched, but the loss would be irreversible and the backup takes a minute.

**Done:** Fixed with SEC-1, and step 2 now says that the "Reclaim space" window must list only the TOSHIBA disk.

#### LP-06 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Lines 5-6 ("... SHA-256 67f807a8... written unchanged to the start of the stick"). The same claim is in DEVELOPMENT.md:280, section 5a ("The stick holds the 0.1.7 installer, unchanged").): This is a false claim. The installer region of the stick is not the unchanged release ISO, so it does not have the SHA-256 printed next to it. For the third partition, the partition table was changed and the media check's checksum was written again: 149 bytes of the installer region differ from the release ISO.

Anyone who checks the stick against the given hash gets a mismatch and may think the stick is damaged or tampered with. That could be the next Claude session, or the maintainer using the guide's checksum step. The change itself is small and was boot-tested in a VM; only the wording is wrong.

**Evidence given:** - evidence/physical/usb-stick-0.1.7.txt lines 11-17: the media check failed with the third partition, so the checksum was implanted again with `implantisomd5 --force`. The record says: "66 in the system area (partition tables ...) and 83 in the primary volume descriptor".
- Commit 63338bc message, same facts.

**Skeptic:** The stick's installer region is not byte for byte the release ISO. Per usb-stick-0.1.7.txt:11-17, 66 bytes differ in the partition tables and 83 in the re-implanted media checksum. I also checked that the release ISO's GPT has two entries, while Windows shows three partitions on the stick.

So "written unchanged" (START-HERE:5-6) and "the 0.1.7 installer, unchanged" (DEVELOPMENT.md:280) are false. A hash of the stick against 67f807a8... would not match.

Every file is identical and the media check passes, so nothing breaks. It is minor in effect, but still a false statement under the project's rule against overclaiming.

**Done:** Fixed with SEC-6; DEVELOPMENT.md's sentence that the 0.1.7 ISO was on no stick was corrected too.

#### LP-07 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Step 4, line 48; step 5, line 56 (the "first result on real hardware"); line 79): START-HERE leaves out three facts about starting the two systems:
- In the firmware, TGOS's entry is called "Bazzite".
- It must stay first in the boot order.
- TGOS should start by itself, not be picked with F12, because a start through the firmware's menu can fail the check MB-2.

If Windows ever starts by itself instead (for example because Windows Boot Manager is put first again), the maintainer has no instruction. They would naturally pick TGOS with F12. Then `sudo tgos status`, which is saved as the project's first physical result, could say NOT_MET (MB-2, K-1) for a reason that has nothing to do with the hardware.

**Evidence given:** - evidence/M5/0.1.7/iso/tgos-iso-mokmanager.serial line 1: `BdsDxe: loading Boot0004 "Bazzite" ... \EFI\fedora\shimx64.efi`.
- Guide lines 83-85: "Make TGOS the first entry ... (it may be called 'Bazzite' there) ... a start of TGOS through the firmware's menu can fail the check MB-2".
- Guide line 546 (MB-2 row).

**Skeptic:** START-HERE never says that TGOS's firmware entry is called "Bazzite". The lab serial log shows it: Boot0004 "Bazzite". START-HERE also never says to keep that entry first, and line 22 even says "choose in the firmware's boot menu", against guide:83-85.

MB-2 does fail when firmware code runs before shim, and its own remedy names the one-time boot menu (src/tgos/policy/measured.py, _R_PRESHIM).

Two things are untested and conditional:
- whether this Gigabyte firmware's F12 menu triggers MB-2;
- whether Windows ever ends up first in the boot order.

It matters most right after the installation: if the firmware starts Windows instead of the blue screen, step 3 has no instruction.

Severity: minor.

**Done:** Fixed. START-HERE: TGOS is "Bazzite" in the firmware, keep it first, F12 only for Windows. Before TGOS's check the setup compares BootCurrent with the first entry of BootOrder and asks for a normal start if they differ.

#### LP-08 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Step 4, line 49 ("If Windows' clock is a few hours off after TGOS ran: Windows, Settings, Time, 'Sync now'.")): The clock fix contradicts the guide and lasts only until TGOS runs again. If TGOS keeps the hardware clock in UTC, every TGOS session sets it back, and Windows shows the wrong time again until its next automatic sync. The wrong time also breaks things on Windows such as two-factor codes and sign-ins. The guide's fix is one lasting command in TGOS.

**Evidence given:** Guide §3 "The clock", lines 262-267: if Windows shows a wrong time after you have used TGOS, run `sudo timedatectl set-local-rtc 1`.

**Skeptic:** START-HERE:49 offers Windows' "Sync now"; the guide's fix is `sudo timedatectl set-local-rtc 1` (guide:262-266).

If Windows' clock is off, the hardware clock is on UTC. TGOS then sets it back on every session, so "Sync now" only lasts until TGOS runs again.

The case is unlikely here. In the 0.1.5 hand test, with a Windows disk next to TGOS, the installer kept the clock on local time (by-hand/20-clock-and-disks.png, README row 20), and this PC's Samsung disk has Windows.

Severity: minor, a real but unlikely defect.

**Done:** Fixed. The guide's lasting command (`sudo timedatectl set-local-rtc 1`), then Windows' "Sync now" once.

#### LP-09 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; The whole "For you (the project lead)" section; step 2, line 38 ("the guide with pictures: docs/install-and-recovery.md, section 2")): The maintainer cannot read these steps while following them. START-HERE.md exists only on the stick, and during steps 1-3 the stick is in the PC and the PC is busy. The "guide with pictures" it points to is inside repo/tgos.bundle, which a layman cannot open. The guide asks readers to keep it open on another device for exactly this reason. START-HERE gives neither that advice nor the guide's public web address.

**Evidence given:** - `git ls-files` lists no START-HERE file, so it is not on GitHub.
- Guide lines 12-14: "keep this guide open on another device, because the PC itself is busy then".

**Skeptic:** START-HERE.md is not in git (`git ls-files` has no such file). It exists only on the stick and in a temporary folder. During steps 1-3 the stick is in the busy PC.

The pictures are pointed to only as a repository path (START-HERE:38). The guide asks readers to keep it open on another device (guide:12-14).

The repository is public: the lab VM fetched it without credentials (setup-test.txt:63 and 115-116), so a web link would work.

One thing softens this: the maintainer can read START-HERE on Windows before restarting, and can follow this conversation on a phone.

Severity: minor, but a real gap for a layman.

**Done:** Fixed. START-HERE begins with "read all the steps first", a photo, and the guide's address on GitHub.

### the evidence and the hardware check

#### HW-01 (major): refuted

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\evidence\handoff\hardware-support-0.1.7.txt; Header lines 12-13 (the wl note) and log line 69. The same conclusion appears in DEVELOPMENT.md line 229 (E-061, last column: "Nothing in TGOS has to change for this PC") and in the stick's START-HERE.md lines 30-31 ("Nothing has to be changed in TGOS for this hardware").): The wl note gets the consequence wrong. Which driver takes the Wi-Fi card can be known now: wl's own probe refuses every card that is not Broadcom, so rtw89_8922ae takes it. What the alias match does mean is that the proprietary Broadcom module wl will be loaded into this PC's kernel at every boot, in Protected Gaming Mode too. udev loads every module whose alias matches, whether or not it then binds. Loading wl marks the kernel as tainted by a proprietary module (taint flag P). The lab never showed this, because its VMs have no Wi-Fi card, and it is not specific to this PC (most Wi-Fi cards, Intel's included, report class 0x0280). The project's own notes say Epic's launcher pre-flight looks at module taint, and that Nobara left wl out because Epic reportedly would not accept it. TGOS's verdict would not show the taint either. So "nothing in TGOS has to change for this PC" is not established. The tool cannot tell whether anything blocks wl, because it reads no modprobe.d files, even though its docstring (lines 11-12) calls the alias match "the same rule the kernel uses to load drivers".

**Evidence given:** Log line 69: "driver: rtw89_8922ae, wl". broadcom-sta wl_linux.c: wl_id_table matches any vendor and device with class PCI_CLASS_NETWORK_OTHER (mask 0xffff00); MODULE_LICENSE is MIXED/Proprietary; wl_pci_probe returns -ENODEV when the vendor is not PCI_VENDOR_ID_BROADCOM. systemd src/shared/module-util.c, module_load_and_warn(): loops over every module returned by kmod_module_new_from_lookup and inserts each one, honouring only blacklists. RPM Fusion's broadcom-wl-blacklist.conf blacklists ssb, bcma, b43, brcmsmac and brcmfmac, not wl. 0.1.7's base contains broadcom-wl 6.30.223.271-29 and kmod-wl (evidence/M4/0.1.8/base/logs/compare/rpm-old-desktop.txt lines 139 and 929). wl.ko.xz is signed with the ublue kernel key (evidence/M4/0.1.8/base/check-logs/3-modules-old-desktop.tsv line 24), so it loads under lockdown once the MOK is enrolled. docs/requirements-matrix.md lines 102-105: Epic's pre-flight checks module taint, and the lab VM had only an out-of-tree taint. research/R8-distro-evaluation.md line 298: Nobara excluded wl over Epic's objection. src/tgos/policy/checks.py line 998: only taint bit 13 (unsigned module) counts.

**Skeptic:** The general mechanism is right. systemd's module_load_and_warn() inserts every module that matches an alias and honours only blacklists (it passes KMOD_PROBE_APPLY_BLACKLIST). wl.ko.xz is signed with the ublue key (3-modules-old-desktop.tsv line 24). checks.py line 998 counts only taint bit 13.

The finding's premise, that nothing blocks wl, is false for 0.1.7:
- Bazzite ships system_files/desktop/shared/etc/modprobe.d/default-disable-broadcom-wl.conf, whose whole content is 'blacklist wl'. Commit c914931 ('fix: Restore wl', 2026-09-20) added it together with the wl RPMs.
- The file is present, unchanged, at b42cdec64f91..., the BASE_REVISION that image/Containerfile line 33 pins for 0.1.7. GitHub's compare shows b42cdec is 568 commits ahead of c914931 and 0 behind.
- At that revision, build_files/bazzite/build.sh copies /tmp/system_files/desktop/shared/* to /, and system_files/overrides/etc has no modprobe.d.
- Nothing in TGOS's image/, lab/, src/ or tools/ touches modprobe.d (grep).
- Bazzite issue #5879 (44.20260921) shows the effect: the journal says wl 'is deny-listed (by kmod)'. The maintainer closed it with: 'Working as intended, this driver breaks other hardware. Enable it with ujust.'

So on the installed PC wl is not loaded automatically and adds no P taint, in either mode. The reviewer checked RPM Fusion's blacklist, not Universal Blue's, and admitted the tool 'cannot tell whether anything blocks wl'. 'Nothing in TGOS has to change for this PC' still stands. The proposed rewrite ('wl is still loaded at every boot') would put a false statement into the evidence.

Only a nit remains. The header's 'which driver takes the card shows only on the PC' is imprecise. hw-support.py ignores modprobe.d, so it lists a blacklisted module that matches by class as a driver. In principle that could hide a missing real Wi-Fi driver, but not here: rtw89_8922ae and rtw8922a_fw-4.bin are present.

**Done:** Refuted (Bazzite ships `blacklist wl` in /etc/modprobe.d). The tool now reads the modprobe.d blacklists and marks such matches (test), and the record says why wl does not take the card.

#### HW-02 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Lines 29-31: the "Checked for this PC" paragraph in the maintainer's section.): For a layman this reads as "every part of your PC will work under TGOS". The paragraph does not say that this was only a check of TGOS's files, made inside the image from Windows' device list, with nothing run on the PC. "All its parts" is also wider than what was checked. The device list held only the 40 PCI functions, the Bluetooth device and the TPM, and six of those PCI functions matched no driver at all. The 10 other USB devices (hubs and peripherals) and both sound codecs (Realtek ALC897 and the Radeon's HDMI codec) were never in the list, so "sound" means the two sound controllers only. "Nothing has to be changed in TGOS for this hardware" is a prediction the file check cannot support (see HW-01). "Tried out ... in the lab" does not say it was a virtual machine.

**Evidence given:** hardware-support-0.1.7.txt lines 10-11 say it is not a test on the hardware. The same log shows "none matches" at lines 78, 114, 134, 200, 204 and 208 (host bridge, LPC/eSPI, error handler, ISA bridge, SPI flash AE23, GNA). tools/windows-devices.ps1 lines 9-21 export only PCI functions, USB 0BDA:8922 and SecurityDevices. A read-only check on this PC today found 11 USB devices (10 besides Bluetooth) and the HD-audio codecs VEN_10EC&DEV_0897 and VEN_1002&DEV_AA01; none of them is in devices.json.

**Skeptic:** Real, but minor rather than major. START-HERE.md lines 29-31 (the maintainer's section) say 'Checked for this PC ... has the drivers and firmware for all its parts' without saying this was a check of TGOS's files, run inside the image against Windows' device list. Line 31's 'tried out on an installed TGOS 0.1.7 in the lab' does not say it was a virtual machine. The project's rules say a file check is not a hardware test and lab results are VIRTUAL.

The scope is also wider than what was checked. windows-devices.ps1 lines 9-21 export only PCI functions, USB 0BDA:8922 and SecurityDevices, and devices.json holds 40 PCI, 1 USB and 1 ACPI entry. My read-only Get-PnpDevice found 11 present USB devices and the HD-audio codecs VEN_10EC DEV_0897 and VEN_1002 DEV_AA01, none of them in the list. So 'sound' covers only the two sound controllers.

What is not a problem: the six unmatched PCI functions (log lines 78, 114, 134, 200, 204, 208) need no driver, so the sentence is true for the parts it names. HW-01's reason for disputing 'Nothing has to be changed' fails, because wl is blacklisted by default. Line 56 ('the project's first result on real hardware') hints that nothing has run on the PC yet, but a layman will not connect the two.

Net: an unlabeled and slightly too wide statement to a layman, with no false claim and no risk of failure.

**Done:** Fixed with LP-03.

#### HW-03 (major): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\hw-support.py; this_system(), lines 100-114, and main(), lines 179-216 (the RESULT line and the exit code). Line 185 prints in_use, but nothing reads it afterwards. No test covers --this-system.): On the real PC, the --this-system mode cannot catch a driver that failed. Its RESULT line and exit code still come only from the image's files: an alias match plus the firmware files on disk. Whether a driver actually took the device is printed for each device ("driver in use: none") but never counted. So if amdgpu, rtw89 or btusb fails on the real hardware, the tool still prints "RESULT: every essential device has a driver, and the firmware this PC's chips need is present" and exits 0. The TPM gets no "in use" at all, because this_system() sets in_use only for PCI and USB devices. In current mainline, tpm_crb binds as a platform driver (tpm_crb_acpi), not under /sys/bus/acpi. Yet START-HERE line 80 says this mode "checks the drivers on the real PC", and the evidence header (lines 10-11) says it "shows the drivers actually in use". This is the tool meant to give the project's first PHYSICAL driver result, so a PASS from it could be recorded as physical proof that it is not.

**Evidence given:** tools/hw-support.py lines 186-201: problems are added only for "no driver" or missing firmware, and in_use is never evaluated. Line 113: ACPI entries get no in_use. Mainline drivers/char/tpm/tpm_crb.c registers a platform_driver named tpm_crb_acpi. START-HERE.md line 80; hardware-support-0.1.7.txt lines 10-11.

**Skeptic:** Verified in tools/hw-support.py:
- Line 185 only prints in_use.
- Lines 186-201 add a problem only for an essential device with no alias match, or for missing firmware.
- Lines 212-216 take the RESULT line and the exit code from that problem list alone.
- this_system() line 113 gives the TPM no in_use entry at all.
- tests/test_hw_support.py has no --this-system test.

So if amdgpu, rtw89_8922ae or btusb failed to bind on the real PC, the tool would still print the passing RESULT and exit 0. Meanwhile START-HERE line 80 calls this mode the check of 'the drivers on the real PC'.

The TPM detail also holds. tpm_crb became a platform driver named tpm_crb_acpi (commit 48fe2cdd, merged for 7.1), so on TGOS's 7.3 kernel the binding does not appear under /sys/bus/acpi.

Severity: a real defect, but it misleads only if a driver actually fails, and that device's own line would still say 'driver in use: none'. We rate it minor, borderline major. It is the designated first physical driver check, so fix it before the maintainer's first boot.

**Done:** Fixed. With --this-system an essential device needs a driver bound to it, and the TPM is found through /sys/class/tpm (tpm_crb binds as a platform driver); test with a small /sys.

#### HW-04 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\evidence\handoff\hardware-support-0.1.7.txt; Header lines 15-16 (the TPM note) and log lines 224-227. Also tools/hw-support.py lines 56-68 and 192-195, tests/test_hw_support.py line 57, and the 8 "shpchp (built in)" lines (22, 26, 102, 106, 110, 138, 142, 212).): The TPM note gives the wrong reason. tpm_crb does declare the TPM's alias: its source has MODULE_DEVICE_TABLE(acpi, crb_device_ids) for MSFT0101. For drivers built into the kernel, the kernel's build tool (modpost) writes each alias only once into modules.builtin.modinfo, under the first built-in driver that declares it, here tpm_tis. The tool can therefore never see a second built-in driver for the same alias. As a result, its TPM pass rests on tpm_tis, and tpm_tis refuses firmware TPMs such as Intel PTT that use the CRB interface. tpm_crb appears only in a printed CONFIG line that the tool never checks, so a kernel without tpm_crb would still pass this PC's TPM. In this run CONFIG_TCG_CRB=y, so the conclusion holds. Other "driver:" lines are also alias matches rather than the driver that binds: the 8 PCIe root and switch ports show shpchp, which refuses ports without the SHPC capability. pcieport, which really drives them, declares no alias.

**Evidence given:** scripts/mod/file2alias.c, module_alias_printf(): its duplicate check compares only the alias string; the built-in module name is attached afterwards. scripts/mod/modpost.c writes MODULE_INFO(<module>.alias, ...) entries for vmlinux. drivers/char/tpm/tpm_crb.c declares MODULE_DEVICE_TABLE(acpi, crb_device_ids) with MSFT0101. drivers/char/tpm/tpm_tis.c, check_acpi_tpm2(): returns -ENODEV unless the TPM2 start method is ACPI_TPM2_MEMORY_MAPPED. Log line 226 shows tpm_tis as the driver; line 227 shows CRB=y. Test line 57 asserts the tpm_tis line.

**Skeptic:** Minor and latent; the conclusion for 0.1.7 is right.

The mechanism checks out:
- tpm_crb.c declares MODULE_DEVICE_TABLE(acpi, crb_device_ids) with MSFT0101.
- In scripts/mod/file2alias.c, module_alias_printf() has an 'avoid duplication' check that compares only the alias string. For vmlinux, the built-in module's name is attached later, in handle_moddevtable(). So the second built-in driver with the same alias (tpm_crb, linked after tpm_tis) leaves no entry in modules.builtin.modinfo.
- tpm_tis's check_acpi_tpm2() returns -ENODEV unless the TPM2 start method is ACPI_TPM2_MEMORY_MAPPED ('The tpm2_crb driver handles this device'). So tpm_tis does not drive Intel PTT.

The tool's TPM pass (log line 226) therefore rests on tpm_tis's alias. CONFIG_TCG_CRB is only printed (hw-support.py line 195), so a kernel without CRB support would still pass this PC's TPM. The header's words 'declares no alias in modules.builtin.modinfo' are literally true of that file, but they give the wrong cause.

In this run CONFIG_TCG_CRB=y (log line 227), and E-061 correctly says both drivers are built in.

The shpchp point holds too: shpchp's table matches class 060400 and its probe returns -ENODEV without the SHPC capability, while pcieport has no MODULE_DEVICE_TABLE. Those 8 lines are non-essential devices, so no verdict is affected.

**Done:** Fixed. The record's TPM note gives the right reason; a kernel without CONFIG_TCG_CRB now fails the TPM (test); the tool says that its driver lines are alias matches.

#### HW-05 (minor): refuted

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\DEVELOPMENT.md; Line 282: the section 5a hand-off bullet ("At the lead's request ...").): This status summary is what START-HERE tells the next session to read first. It says the image "was then checked against this PC's own devices (all drivers and firmware there ...)" and that the setup was "tested on the installed 0.1.7". It says neither that the first was a file check nor that the test was VIRTUAL. "All drivers ... there" is contradicted by the log: six PCI functions matched no driver, and the check covered only the PCI functions, the Bluetooth device and the TPM. The E-061 row itself is labelled correctly.

**Evidence given:** DEVELOPMENT.md line 282. E-061 (line 229) says "A file check, nothing booted on the PC" and "VIRTUAL lab". "none matches" appears at log lines 78, 114, 134, 200, 204 and 208. START-HERE.md line 73 points the next session to section 5a first.

**Skeptic:** The same section-5a bullet ends (DEVELOPMENT.md line 286) with 'Nothing has been started on a physical PC yet: the first start of TGOS on the new machine is also the first physical test'. A reader of 5a, which is what START-HERE line 73 sends the next session to, therefore cannot take either the device check or the setup test as physical. The sentence also points to E-061, whose row labels them 'A file check, nothing booted on the PC' and 'VIRTUAL lab'.

'All drivers and firmware there' is shorthand for E-061's 'every essential device has its driver'. The six unmatched functions (host, ISA and LPC bridges, the error handler, the CPU-side SPI flash, GNA) need no driver, and the log itself marks them 'nothing to drive'. At most a wording nit.

**Done:** Refuted; the optional precision was applied.

#### HW-06 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\evidence\handoff\hardware-support-0.1.7.txt; Header lines 13-15: "SOF's firmware for Arrow Lake-S is in the image too (intel/sof-ipc4/arl-s/sof-arl-s.ri.xz)".): The header says the SOF firmware is in the image, but nothing in the log shows that check. The tool has no SOF entry, and the Intel audio block (lines 160-162) lists drivers only, so nobody can reproduce the claim from the record. If SOF were ever chosen it would also need its topology file, which is not mentioned. The rest of the audio note is correct: the kernel uses SOF on Arrow Lake-S only when digital microphones or SoundWire are present, so plain HDA is used on this board.

**Evidence given:** Log lines 160-162 have no firmware lines. CHIP_FIRMWARE in tools/hw-support.py (lines 29-37) has no SOF pattern. sound/hda/core/intel-dsp-config.c: the ArrowLake-S entry is FLAG_SOF | FLAG_SOF_ONLY_IF_DMIC_OR_SOUNDWIRE, which confirms the HDA part.

**Skeptic:** Minor, close to a nit. The header (lines 13-15) says SOF's firmware for Arrow Lake-S is in the image, but the record does not show that check. The Intel audio block (log lines 160-162) has no firmware line, and CHIP_FIRMWARE (hw-support.py lines 29-37) has no SOF pattern.

The statement is very likely true: alsa-sof-firmware 2026.09.2-1.fc45 is in the base (rpm-old-desktop.txt line 55). It also does not matter on this board. sound/hda/core/intel-dsp-config.c gives ArrowLake-S 'FLAG_SOF | FLAG_SOF_ONLY_IF_DMIC_OR_SOUNDWIRE', so plain HDA is used.

Net: an unlogged claim in an evidence file, with no effect on the result.

**Done:** Fixed. The unlogged SOF sentence was removed from the record.

#### HW-07 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\windows-devices.ps1; Line 22 (Sort-Object vendor, device -Unique) against the comment on line 6 ("every present PCI device"), which the evidence header repeats.): Sorting with -Unique on vendor and device keeps one device per vendor:device pair and silently drops the rest, even when their subsystem or class code differs, and which one survives is arbitrary. So the script exports every present PCI device only when no two devices share an ID. A PC with two identical network cards, or functions that share an ID but have different classes, would be exported short, and a device could escape the check. It made no difference on this PC: a read-only check today found 40 present PCI functions with 40 distinct IDs, matching the 40 in devices.json.

**Evidence given:** An in-memory test in Windows PowerShell 5.1.26100 with three objects, two of them 8086:7F38 with different subdevice and class, kept 2 of 3; the second 7F38 was the one that survived. Get-PnpDevice today: 40 present PCI functions, 40 distinct vendor:device pairs.

**Skeptic:** Minor and latent, with no effect on this PC. I reproduced it in Windows PowerShell 5.1.26100.10248 with three in-memory objects, two of them 8086:7F38 with a different subdevice and class. 'Sort-Object vendor, device -Unique' kept 2 of 3, and the survivor was the second 7F38.

So windows-devices.ps1 line 22 silently drops any PCI function that shares vendor:device with another, even when its subsystem or class differ. Those fields go into the modalias and so decide which drivers match. This contradicts line 6 ('every present PCI device').

On this PC, Get-PnpDevice shows 40 present PCI functions with 40 distinct vendor:device pairs, and devices.json has 40 PCI entries, so E-061 is unaffected.

**Done:** Fixed. The export keeps devices that share vendor and device ID.

## Second round

After the fixes, three more reviewers checked that each fix is real (FX-), hunted for new bugs in the rewritten setup (BG-) and
compared the claims with the final logs (CL-); again a skeptic per lens (workflow `handoff-setup-review-2`).
**20 findings, 17 confirmed; each was dealt with before the stick was written.**

### are the fixes real?

#### FX-01 (major): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\redact.py; Repository-side fixes not committed or pushed: tools/redact.py (SEC-7), tools/hw-support.py (HW-01/03/04), tools/windows-devices.ps1 (HW-07), tests/test_*.py, lab/handoff-setup-test.sh, evidence/handoff/* (review.md, setup-test.txt, the HW-06 record), DEVELOPMENT.md (E-061, the SEC-1 maintainer item, the SEC-2 entry in section 6, the SEC-6/LP-06 wording), evidence/physical/usb-stick-0.1.7.txt (SEC-6). They are delivered by tools/set-up-this-pc.sh:82-96 and relied on at START-HERE.md:15, 104, 107, 112-117.): These fixes exist only in the Windows working tree. The maintainer's PC builds ~/tgos from the stick's git bundle (every head at e78ac13) and then fast-forwards to GitHub's main (6819546). Neither one contains the fixes. Unless they are committed and pushed before the maintainer runs step 5, the TGOS PC gets the old tools/redact.py. That version takes one --user (default $USER) and never reads ~/.config/tgos/redact-names. So START-HERE.md:115-117 ("tools/redact.py reads that file") is false there, and the SEC-7 safety net is missing: running the tool as instructed finds nothing for the old Windows name. The command at START-HERE.md:112, `python3 tools/hw-support.py --this-system` (the HW-03 first physical driver check), fails because the file does not exist. Also missing on the PC: E-061 (START-HERE.md:104 says to read E-054 to E-061), all of evidence/handoff/, the SEC-2 push-token entry in DEVELOPMENT.md section 6 (cited by the setup's own GitHub text at set-up-this-pc.sh:266), and the corrected stick record. review.md:8 says every confirmed finding "was dealt with before the stick was written", and nothing records that a push is still needed.

**Evidence given:** `git status`: ' M tools/redact.py', ' M DEVELOPMENT.md', ' M evidence/physical/usb-stick-0.1.7.txt', '?? tools/hw-support.py', '?? tools/windows-devices.ps1', '?? tools/set-up-this-pc.sh', '?? evidence/handoff/', '?? tests/test_hw_support.py', '?? tests/test_redact.py'. `git branch -a -v`: main, next, origin/main, origin/dev and origin/next are all 6819546, and no ref contains tools/hw-support.py. `git show HEAD:tools/redact.py` has `ap.add_argument("--user", default=os.environ.get("USERNAME") or os.environ.get("USER") or "")` and no names file. `git show HEAD:DEVELOPMENT.md | grep -c E-061` prints 0. `git bundle list-heads` on the stick's repo/tgos.bundle shows every head at e78ac134. The lab's ~/tgos was likewise at 6819546 with the old redact.py (setup-test.txt:73 and 194, "same as GitHub main: yes").

**Skeptic:** Severity: major. Not critical: the stick's own set-up-this-pc.sh is already the fixed one, so the maintainer still reaches a signed-in Claude.

The repository side:
- `git status`: tools/redact.py, DEVELOPMENT.md and evidence/physical/usb-stick-0.1.7.txt are modified but not committed. tools/set-up-this-pc.sh, tools/hw-support.py, tools/windows-devices.ps1, evidence/handoff/, tests/test_{hw_support,pty_screen,redact}.py, lab/handoff-setup-test.sh and lab/pty-screen.py are untracked.
- There is no stash, and `git log --all -- tools/hw-support.py tools/set-up-this-pc.sh` is empty.
- Every local ref is at 6819546. A read-only `git ls-remote` against GitHub today returns 6819546 for main, dev and next.

The stick side:
- The stick's repo/tgos.bundle lists every head at e78ac134.
- The stick has no tools/ or evidence/ files. Its 20 files are START-HERE, SHA256SUMS, the bundle, CLAUDE.md, memory, settings, plans, LAB-NOTES and the script.

What the TGOS PC would get:
- Step 3 (set-up-this-pc.sh:82-96: clone the bundle, fetch, fast-forward to origin/main) gives 6819546.
- In that commit, tools/redact.py has a single `--user` (default $USERNAME/$USER) and no names file.
- DEVELOPMENT.md has no E-061 (`grep -c` = 0).
- tools/hw-support.py and evidence/handoff/ do not exist.

Consequences on the TGOS PC:
- These statements become false: START-HERE.md:104 (read E-054 to E-061), :107 (setup-test.txt), :112-113 (`python3 tools/hw-support.py --this-system` and hardware-support-0.1.7.txt) and :115-117 (redact.py reads the names file).
- The designated first physical driver check fails with 'No such file'.
- SEC-7's safety net is missing.

Nothing records that a push is still pending: not DEVELOPMENT.md 5a, not the memory note project-move-to-linux-2026-12-10.md, and not review.md (line 8: every confirmed finding 'was dealt with before the stick was written').

One sub-point is weaker than stated: section 6 at HEAD already says that a workflow added by anyone with push rights can read the key. So the citation at set-up-this-pc.sh:266 is only partly out of date.

Other checks:
- image.yml:29-33 confirms that a push to main starts no workflow; only v* tags and dev do.
- The files to commit are clean: none contains the Windows user name or the host name.
- evidence/handoff/devices.json holds only model-level IDs (vendor, device, subsystem, class, rev, ACPI hid) and no serial numbers.

Side effect of this review: a `python -I -m py_compile` syntax check wrote three gitignored bytecode files:
- tools/__pycache__/redact.cpython-311.pyc
- tools/__pycache__/hw-support.cpython-311.pyc
- lab/__pycache__/pty-screen.cpython-311.pyc
They are harmless. They were left in place because this review may not delete files.

**Done:** Done: the hand-off work was committed and pushed to GitHub's main before the stick was written, and the stick's git bundle was made from that commit (the setup updates the project from GitHub anyway).

#### FX-02 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Steps 5-6 (lines 73-90); tools/set-up-this-pc.sh lines 181-193 (step 6) and 309-322 (step 11 and the closing text)): RP-1's Done line says START-HERE names the fallbacks "Bazaar; c in Claude; github.com/login/device on a phone". START-HERE never mentions Bazaar. Its only no-browser advice (step 6) is "paste the address into Firefox", which assumes the Firefox install worked. If the Flathub install fails or is declined, the script prints the Bazaar hint once (lines 189/192) and carries on. It still offers step 11, starts Claude, and closes with "Claude Code is opening in a new window ... Sign in there." It does not repeat that there is no browser. The maintainer then faces the Claude login with no browser, and START-HERE points to a Firefox that is not there; the only pointer to Bazaar has scrolled away in the Dolphin terminal. Also, step 5 says "Then it asks you three things", but after the RP-1 fix a run can ask five questions: Start?, Firefox, GitHub, the check, Claude.

**Evidence given:** Searching the stick folder for "Bazaar" finds it only in set-up-this-pc.sh:189 and :192, not in START-HERE.md. START-HERE.md:88-89: "If no browser opens: press `c` in the Claude window, paste the address into Firefox". START-HERE.md:78: "Then it asks you three things". set-up-this-pc.sh:310-317: step 11 and the closing text do not check whether a browser exists. review.md:37 is the Done claim.

**Skeptic:** Severity: minor.

The Done line is inaccurate:
- In the stick folder, 'Bazaar' appears only in set-up-this-pc.sh:189 and :192. START-HERE.md never mentions it.
- So review.md:37's Done line ('START-HERE ... names the fallbacks (Bazaar; ...)') is not accurate.
- START-HERE's only advice for a missing browser is step 6 (lines 88-89): press c and 'paste the address into Firefox'.

The failure path:
- If the Flathub install fails, or the question is answered No, the script prints the Bazaar hint once and carries on.
- Step 11 (309-312) and the closing text (314-322) never look at $browser.
- With started=1, the last words the maintainer reads are 'Claude Code is opening in a new window ... Sign in there.'
- In Dolphin's small F4 panel, the hint is followed by the output of steps 7-8, the GitHub text and gh's output, and about 50 lines of `tgos status`. So it scrolls out of sight.

Likelihood is low: step 1 already proved internet access, and START-HERE says to answer with Enter. But in that case the maintainer faces Claude's login while START-HERE points to a Firefox that is not installed.

The 'three things' remark is only a nit. A fresh run does ask five questions (lines 51, 181, 268, 282, 310), but 'Answer with Enter' at START-HERE:75 covers the Start and Firefox prompts.

**Done:** Fixed: START-HERE step 5 names Bazaar; the script remembers when there is no browser, then does not offer to start Claude and ends with the Bazaar instruction; 'three things' became 'answer every question with Enter ...; three of them are decisions'.

#### FX-03 (minor): uncertain

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\set-up-this-pc.sh; Launcher heredoc: line 223 (the condition) and line 232 (`&& touch` marker); lab/handoff-setup-test.sh lines 138-153): The reverse case of the confirmed finding RP-2 is still open. The launcher starts Claude plainly when the marker OR a session file exists. So the marker changes the outcome only when no *.jsonl exists, that is, when the first start ended before the hand-off prompt became a session, for example when the maintainer quits Claude because the browser sign-in did not work. If claude exits 0 then, line 232 writes the marker. From then on, the hand-off prompt and the "First start ... sign in" hint are never shown again. Nobody checked whether claude exits 0 after an aborted onboarding. The stub test never writes a .jsonl, so it also assumes that Claude creates no session file before the prompt is sent. The lab ran the real case, Claude killed during onboarding (lines 138-142), but checked only the marker, never ~/.claude/projects/<key>/. If Claude writes its .jsonl earlier, an aborted first start would also switch the launcher to plain starts. START-HERE's "If it waits with an empty prompt instead, type that sentence" softens both cases.

**Evidence given:** Generated launcher: `if [[ -e "$done_marker" ]] || compgen -G "$HOME/.claude/projects/$key/*.jsonl"` (line 223) and `"$CLAUDE" "$FIRST_PROMPT" && touch "$done_marker"` (line 232). review.md:41 states the reverse case; the Done line at review.md:57 does not address it. setup-test.txt:273 prints only "first-start marker after the stop: absent".

**Skeptic:** The code path is real, but nobody has seen it trigger, and its effect is already covered by START-HERE.

The code:
- Line 223 starts Claude plainly when the marker OR a *.jsonl file exists.
- Line 232 writes the marker on any exit 0.
- So the marker changes the outcome only when no session file exists, that is, when the hand-off prompt never became a session.

Whether this happens depends on two things nobody has observed:
1. Claude Code's exit status after an aborted onboarding. Claude's interface reads the terminal in raw mode, so Ctrl+C reaches it as a key rather than as a signal to the wrapper, and only claude's own exit status counts.
2. Whether a .jsonl file is written before the first prompt.

The lab cannot settle it:
- lab/pty-screen.py ends the run with SIGTERM and then SIGKILL to the wrapper itself (lines 159-164). So 'first-start marker after the stop: absent' (setup-test.txt:273) only shows that a killed wrapper writes nothing.
- The stub tests (handoff-setup-test.sh:146-154) never create a .jsonl file.
- Nobody listed ~/.claude/projects/<key>/.
- I cannot run Claude Code here.

If it does trigger, the only effect is a plain start with an empty prompt and without the launcher's hint lines. START-HERE step 6 (lines 85-88) gives the same steps and says 'If it waits with an empty prompt instead, type that sentence.' So it is at most minor, with little impact.

Against the proposed 'drop the marker': Claude deletes transcripts after its cleanupPeriodDays retention (settings reference: 'how many days Claude Code keeps transcripts before deleting them'). After that, the *.jsonl test alone would bring the hand-off prompt back. The marker guards exactly that case.

**Done:** Fixed although not settled: the marker is written only when the first start produced a session file. The lab shows a first start without a session writing no marker, and the next start passing the prompt again.

#### FX-04 (minor): refuted

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\set-up-this-pc.sh; Step 10, lines 287-294 (BootCurrent check, never-overwritten first-status.txt); lab/handoff-setup-test.sh line 55): LP-07's check compares BootCurrent with the first BootOrder entry, so it fires only when F12 picked an entry that is not first. MB-2 fails because of the firmware's menu application itself, whichever entry is picked. So these cases pass the check without the "(picked with F12?)" warning: an F12 pick of "Bazzite" while it is already first, or a start through the firmware setup's boot override. The resulting MB-2/K-1 NOT_MET is then saved as first-status.txt, which by design is never overwritten and which START-HERE calls "the first PHYSICAL result". The check is also untested: the lab only checks that efibootmgr exists, and the log shows no BootCurrent or BootOrder values. A silently empty read, which skips the check, looks the same as a pass.

**Evidence given:** src/tgos/policy/measured.py:1043-1049: "PCR 4 application(s) measured before the allowlisted ... shim ... (the firmware's setup or one-time boot menu application, ...)"; its remedy at 1448-1449 says "not through firmware setup or the one-time boot menu". set-up-this-pc.sh:288 `[[ -n "$cur" && -n "$first" && "$cur" != "$first" ]]`; line 294 keeps first-status.txt. START-HERE.md:111. setup-test.txt:116-117 goes straight from the step-10 heading to tgos output. handoff-setup-test.sh:55 checks only that the command exists.

**Skeptic:** The logical point is true: a BootCurrent equal to the first BootOrder entry cannot reveal that F12, or the setup's boot override, was used to pick that entry. But the finding shows no defect.

1. It states as fact that the menu application fails MB-2 'whichever entry is picked'. The project only says it 'can' (guide lines 84 and 546). LP-07's skeptic recorded that whether this Gigabyte firmware measures its F12 menu into PCR 4 is untested, and only the real hardware can show it.
2. The scenario needs the maintainer to go against START-HERE:69-70 ('Keep Bazzite first ... use F12 only for Windows') and against the script's own advice at line 290 ('restart, let TGOS start by itself').
3. If it does happen, nothing false is recorded and nothing is lost:
   - The file is TGOS's genuine output for that boot.
   - MB-2's own text names the cause ('the firmware's setup or one-time boot menu application', measured.py:1043-1049) and the remedy ('if you used one, reboot once without it', _R_PRESHIM, 1448-1449).
   - The setup prints 'NOT MET: the failed checks and what to do are listed above (the arrows)'.
   - Every later run is kept as status-DATE.txt (line 294).
   - The next session is told to record the result carefully.
   - Such a result would even answer the open question about this firmware.
4. 'Untested, and a silently empty read looks like a pass' does not make it a defect:
   - efibootmgr is in the image (setup-test.txt:26).
   - efivarfs entries can be read by a normal user.
   - The sed patterns match efibootmgr's output format (evidence/E-005/fc45-uki-probe.txt:125-127).
   - LP-07's Done line (review.md:429) does not claim a lab test.
   - An empty read only falls back to the behaviour before LP-07.

**Done:** Refuted; no change.

#### FX-05 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\tools\set-up-this-pc.sh; Launcher heredoc: comment lines 217-219, condition line 223, lock-refused branch lines 233-238): The RP-2/RP-5 lock path tells the layman something untrue. When the lock is refused, the launcher prints "Claude Code is already starting in another window: use that one" and then falls through to the unconditional "Claude Code has ended. This window stays open; type exit to close it." That reads as if the other Claude has ended, the opposite of the line before. The lab's grep (handoff-setup-test.sh:149 keeps only 'called with|already starting') hides the second line. Separately, the launcher's header comment says the hand-off prompt is used "Until the project has its first Claude session ... and that session has ended normally", meaning until session AND marker. The code (line 223) starts plainly when marker OR session exists, which is the behaviour review.md:57 describes and the lab tests. A later Claude session reading the comment would get the logic backwards for a window that was closed.

**Evidence given:** The launcher as the setup generates it (printed with the script's own variables): line 19 `echo "Claude Code is already starting in another window..."`, then line 23 `echo; echo "Claude Code has ended. This window stays open; type exit to close it."`; line 8 `if [[ -e "$done_marker" ]] || compgen -G ...`. setup-test.txt:283-284: "a session exists (window closed, no marker)" gives a plain start.

**Skeptic:** Severity: minor. I verified this by printing the launcher exactly as the setup's heredoc generates it, to stdout only.

The contradictory message (lines 18-23 of the generated script):
- The branch where the lock is refused prints 'Claude Code is already starting in another window: use that one (look in the bar at the bottom).'
- It then falls through to the unconditional 'Claude Code has ended. This window stays open; type exit to close it.'
- Claude never ran in this window, and the other one is still running. So the second line is untrue, and it reads as if the other Claude had ended.
- This is exactly RP-5's second-click case.
- The lab hides it: handoff-setup-test.sh:149 keeps only the 'called with' and 'already starting' lines.

The wrong comment:
- The header comment (set-up-this-pc.sh:217-219) says the hand-off prompt is used 'Until the project has its first Claude session ... and that session has ended normally'. That is an AND.
- Line 223 starts plainly when the marker OR a session exists.
- For a first window that was closed (a session, but no marker), the comment predicts the hand-off prompt. The code, the lab (setup-test.txt:283-284) and review.md:57 all give a plain start.

**Done:** Fixed: the second-click branch says that its window is not needed and no longer says that Claude has ended; the comment describes the logic as the code does it. Checked in the lab with the whole output.

#### FX-06 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\lab\handoff-setup-test.sh; Lines 79-80 (the SEC-5 lab checks); tools/set-up-this-pc.sh lines 113-124 (the verification)): SEC-5's "Checked in the lab" covers only a genuine release passing. key.asc, manifest.json and manifest.json.sig all come from downloads.claude.ai, so the whole protection rests on the pinned-fingerprint condition at lines 120-121. The lab's two checks match the success lines printed after verification. A regression that dropped or loosened the pin (for example accepting any VALIDSIG, from whatever key key.asc contains) would pass the lab unchanged, because the real manifest is signed by the real key. Nothing tests that a manifest signed by another key, a changed manifest, or a binary with a different checksum is refused. By inspection, and with synthetic gpg status lines, the current condition does refuse these cases; only the test is missing.

**Evidence given:** handoff-setup-test.sh:79-80 match "the list of checksums is signed by Anthropic's release key (31DD...)" and "the program matches the signed checksum". No file in tests/ or lab/ mentions VALIDSIG, CLAUDE_KEY_FPR or the refusal text "NOT signed by Anthropic".

**Skeptic:** Severity: minor. This is a test gap only; the code itself is correct.

The gap:
- The lab's two checks (handoff-setup-test.sh:79-80) match only the success lines.
- tests/ and lab/ contain no VALIDSIG, CLAUDE_KEY_FPR, 'NOT signed by Anthropic' or 'nothing was installed'.
- No test touches install_claude or set-up-this-pc.sh.

The code is correct. I fed the condition at lines 120-121 synthetic gpg status lines:
- Accepted: a VALIDSIG whose last field is the pinned primary key (signed by a subkey).
- Refused: a VALIDSIG of another key, BADSIG, EXPKEYSIG next to a valid VALIDSIG, ERRSIG with NO_PUBKEY, and an empty status.
- The pin matches Anthropic's setup page ('31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE', and 'compare the Primary key fingerprint line').

Why the test matters:
- key.asc, manifest.json and its .sig all come from downloads.claude.ai, so the pin is the whole protection.
- A regression that loosened it would still pass the lab, because the real manifest is signed by the real key.
- The script is about to be edited again after this review.

**Done:** Fixed: the check is two functions, and tests/test_setup_verify.py shows with throwaway keys that only the pinned key's signature is accepted; another key (also next to the pinned one in the key file), a changed list, a missing or broken signature and a malformed pin are refused.

#### FX-07 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\lab\handoff-setup-test.sh; Lines 106 and 124; evidence/handoff/setup-test.txt:205 and 222; review.md:37 (RP-1 Done)): RP-1's Done line says the lab checks "that Firefox opens web links afterwards", and the log says "+++ ok: Firefox opens web links". The check only reads the configured default with `xdg-mime query default x-scheme-handler/https` over ssh, without a desktop session, which is xdg-mime's generic lookup in ~/.config/mimeapps.list. No link was opened and Firefox never ran. On the maintainer's PC, both sign-ins go through xdg-open, then kde-open/KIO, in a Plasma session, and step 6's browser detection takes xdg-mime's KDE branch; neither path ran in the lab. This overclaims under the project's rule, at the very point the review rated critical.

**Evidence given:** handoff-setup-test.sh:106 `echo "browser: $(xdg-mime query default x-scheme-handler/https) | ..."`; line 124 labels it "Firefox opens web links, a Flatpak of the user". Line 131 says there is no screen over ssh (Konsole needed QT_QPA_PLATFORM=offscreen). setup-test.txt:42-44: polkit refused the ssh session, so it is not a desktop session.

**Skeptic:** Severity: minor. This is a wording overclaim.

What the lab checked:
- handoff-setup-test.sh:106 records `xdg-mime query default x-scheme-handler/https` and `flatpak list --user`.
- Line 124 labels the result 'Firefox opens web links, a Flatpak of the user' (setup-test.txt:205, 222).
- review.md:37 repeats that the lab 'checks ... that Firefox opens web links afterwards'.

What did not happen:
- Nothing in the log opens a link or starts Firefox. Its only Firefox lines are the install, setup-test.txt:100-107.
- The ssh session had no desktop: polkit refused it (setup-test.txt:42-43), and Konsole needed Qt's offscreen platform (line 131).
- So xdg-mime used its generic lookup. That reads back the mimeapps.list entry the setup itself had just written with `xdg-mime default` (set-up-this-pc.sh:184).
- On the maintainer's PC, both sign-ins go through xdg-open in a Plasma session, and that path never ran.

The label can be read as 'web links are set to open in Firefox', which mirrors the script's own 'web links open in:'. So it is wording, but it matters under the project's rule against overclaiming, at the RP-1 fix.

**Done:** Fixed: the check's name says what it reads (xdg-mime over ssh, no link opened), and a new check starts Firefox from its Flatpak and lets it draw a page (headless).

#### FX-08 (minor): confirmed

**Finding** (C:\Users\user\Claude Code\Trusted Gaming Linux\DEVELOPMENT.md; E-061 row (line 229), result (b); lab/handoff-setup-test.sh lines 28, 31 and 177): RP-6/SEC-4's Done line says E-061 now states exactly what changes. E-061 says the verdict, "/etc ... and the system Flatpaks are the same before and after". The lab compares /etc only by the count and the sorted names of `ostree admin config-diff`. 83 files there already differ from the image's defaults, and a content change in any of them would be invisible. System Flatpaks are compared only by their count. The claim is wider than the check, the same overclaim pattern that RP-6 and SEC-4 were about.

**Evidence given:** handoff-setup-test.sh:28 `config-diff | wc -l), list hash $(... config-diff | sort | sha256sum ...)`, which hashes names and status letters only; line 31 `flatpak list --system --columns=application | wc -l`. setup-test.txt:34 and 37, 322 and 325 ("files changed in /etc: 83", "system flatpaks: 0").

**Skeptic:** Severity: minor, and only the /etc half holds.

/etc:
- handoff-setup-test.sh:28 counts and hashes `ostree admin config-diff | sort`, which contains only status letters and paths.
- 83 files already differ from the image's defaults (setup-test.txt:34, 322). A content change inside any of them would not show.
- E-061 (b) nevertheless says '`/etc` ... the same before and after'. The record states more than the check compared.
- In practice /etc was very likely untouched: the setup runs as the normal user except for `sudo tgos status`, whose code only reads /etc. So this is a precision issue.

System Flatpaks: this half of the finding does not hold. The count was 0 before and 0 after (setup-test.txt:37, 325), and an empty set both times is fully 'the same'.

**Done:** Fixed: the lab also compares the contents of the files in /etc that differ from the image, and E-061 says what was compared.

### a fresh bug hunt

#### BG-1 (critical): confirmed

**Finding** (F:\ (TGOS-DATA, partition 3 of the physical hand-off stick); F:\START-HERE.md, F:\SHA256SUMS, F:\claude\memory\project-move-to-linux-2026-12-10.md, F:\set-up-this-pc.sh (missing). The records that say the stick was written: evidence/handoff/review.md:3 and :8, DEVELOPMENT.md:229 (E-061 (b) and (c)) and :282 (section 5a)): The physical stick does not hold the reviewed hand-off. It is still in its 14:27 state: there is no set-up-this-pc.sh, START-HERE.md is the version from before the review, and one memory note is older. The records already say the stick was written after the review. If this stick goes to the maintainer, they follow the old START-HERE. It has no setup script and no browser step (RP-1), and its step 3 says "Install Claude Code" without giving any command. It also still has the confirmed defects SEC-1 (keys only "before you wipe or give away the old PC"), SEC-6/LP-06 ("written unchanged") and LP-07 ("choose in the firmware's boot menu"). Following it, the maintainer cannot get to a signed-in Claude.

**Evidence given:** Read-only check at 16:39 CST. F: is disk 2, "General USB Flash Disk" with serial ending 097F, partition 3 at sector 12093440: the stick in evidence/physical/usb-stick-0.1.7.txt. F:\ holds START-HERE.md (7534 bytes, 14:27, sha256 dacb6cb5...), SHA256SUMS (1890 bytes, 19 entries, sha256 7ee89cce...) and Windows' 'System Volume Information'. There is no set-up-this-pc.sh. Its 19 files match its own SHA256SUMS. The reviewed staging folder (scratchpad\stick\TGOS-DATA) has START-HERE.md 5f7ad0ab... (14700 bytes, 16:08) and a SHA256SUMS with 20 entries, including set-up-this-pc.sh 73f3370c... Comparing the two lists gives three differences: START-HERE.md; claude/memory/project-move-to-linux-2026-12-10.md (7f9ca76f... on the stick, 1115b415... reviewed); and set-up-this-pc.sh missing from the stick. The other 17 files are identical. The old F:\START-HERE.md says at line 6 "written unchanged to the start of the stick", at line 21 "choose in the firmware's boot menu", at lines 36-37 "Install Claude Code, and sign in to GitHub yourself" (no command, no browser), and at lines 43-44 to move the keys "Before you wipe or give away the old PC". The records claim the opposite: review.md:8 "every confirmed one was dealt with before the stick was written"; DEVELOPMENT.md:282 "the data partition got `set-up-this-pc.sh` ... reviewed independently before the stick was written"; E-061 "copied to the stick's data partition" and "(c) Before the stick was written"; the reviewed memory note "changed the setup before it went on the stick". The stick record lists no write after the 14:35 update ("all 19 files"). setup-test.txt:2-6 shows that the lab used a copy of the staging folder (20 files), not the stick.

**Skeptic:** Every factual claim checks out, read-only, at 16:44 CST. F: is disk 2, 'General USB Flash Disk', serial ending 097F. It is partition 3 at offset 6191841280, which is sector 12093440 × 512. F:\START-HERE.md is 7534 bytes, dated 14:27, sha256 dacb6cb5...; F:\SHA256SUMS is 7ee89cce... with 19 entries, and all 19 check OK. There is no set-up-this-pc.sh on F:.

The staging copy differs: START-HERE.md 5f7ad0ab... (14700 bytes), SHA256SUMS 1cd0b007... with 20 entries, and set-up-this-pc.sh 73f3370c..., which equals tools/set-up-this-pc.sh. The two lists differ in exactly three places: START-HERE.md; claude/memory/project-move-to-linux-2026-12-10.md (7f9ca76f... on the stick, 1115b415... staged); and set-up-this-pc.sh, which the stick lacks.

The stick's START-HERE is the pre-review version. Line 6 says "written unchanged", line 21 says "choose in the firmware's boot menu", lines 36-37 say "Install Claude Code, and sign in to GitHub yourself" with no command, and lines 43-44 tie the keys to "Before you wipe or give away the old PC". Nothing on it mentions a browser.

The records say the opposite, and these edits are uncommitted:
- E-061 (b): "copied to the stick's data partition".
- E-061 (c): "Before the stick was written".
- Section 5a: "the data partition got `set-up-this-pc.sh` ... reviewed independently before the stick was written".
- review.md lines 3 and 8.
- Staged memory note, lines 27-28 ("the stick got set-up-this-pc.sh") and 33 ("before it went on the stick").

The stick record (usb-stick-0.1.7.txt lines 7 and 51-52) still lists 19 files and no later write. setup-test.txt lines 2-6 show the lab used a 20-file copy (/var/tmp/handoff-data), not the stick.

A rewrite script, scratchpad\handoff\stick-update.sh (15:24), is ready but was never run: the stick's files are from 14:27 and its bundle is unchanged. The task text itself says "the stick's set-up-this-pc.sh is identical", so the write could easily be skipped.

True severity: critical as a hand-off blocker. Booted as it is, the stick gives the maintainer no setup, no browser and no Claude install command. Right now it is a pending step whose records already claim it is done. It is cheap to fix.

**Done:** Done: the stick was written after these fixes (record: evidence/physical/usb-stick-0.1.7.txt).

#### BG-2 (minor): confirmed

**Finding** (tools/set-up-this-pc.sh; install_claude's failure returns at lines 120-123 (signature not from the pinned key) and 129-131 (download does not match the signed checksum), and the message at lines 139-142 that is printed for every failure): Two of install_claude's failures are the only signs of tampering: a signature that is not from the pinned key, and a download that does not match the signed checksum. After these, as after a network error, the script tells the maintainer how to install with Anthropic's installer "without the signature check". A layman will read that as the next step. That undoes the check in the one case it exists for, a spoofed or compromised download host. claude.ai/install.sh only redirects to the same host, and its bootstrap checks the binary only against the unsigned manifest's checksum. This PC will also hold the GitHub push token, which DEVELOPMENT.md section 6 treats as equal to the update key. START-HERE gives no instruction for a failure at step 4.

**Evidence given:** Lines 122 and 130 print "NOT signed by Anthropic's release key" and "does not match the signed checksum", and lines 140-141 then print "Anthropic's own installer, without the signature check, is: curl -fsSL https://claude.ai/install.sh | bash". Fetching https://claude.ai/install.sh returns 302 to https://downloads.claude.ai/claude-code-releases/bootstrap.sh. Read without running it, bootstrap.sh takes the expected SHA-256 from manifest.json (jq or a bash regex), compares the download with it, and runs `"$binary_path" install`; it has no gpg or .sig step. Anthropic's setup docs say: "Linux: binaries are not individually code-signed ... verify integrity with the manifest signature above".

**Skeptic:** The code is as described. Lines 120-122 (signature not from the pinned key) and lines 129-130 (download does not match the signed checksum) return 1. Lines 139-141 then print, after every failure, "Run this script again later. (Anthropic's own installer, without the signature check, is: curl -fsSL https://claude.ai/install.sh | bash)".

I fetched claude.ai/install.sh and got a 302 to https://downloads.claude.ai/claude-code-releases/bootstrap.sh. Read without running it, bootstrap.sh has no gpg, .sig or fingerprint step. It takes the checksum from $version/manifest.json on the same host and runs "$binary_path" install.

Anthropic's setup page says to compare the primary key fingerprint, and "Otherwise, don't use this manifest." It also says: "Linux: binaries are not individually code-signed ... verify integrity with the manifest signature above." The fallback uses exactly the manifest that just failed. START-HERE step 5 gives no instruction for a failure at the Claude step. DEVELOPMENT.md section 6 now says that on this PC "a stolen token is a stolen update key".

Two points make it worse than the finding says:
- The fallback is served from the same host, downloads.claude.ai. So it can never help when that host is unreachable. In practice it only ever serves to get past a failed check.
- An attacker who controls the host can also choose the "cannot be reached" or "cannot be downloaded" branches, for example by withholding manifest.json.sig. Keeping the hint for download errors, as the finding's fix allows, therefore still offers the bypass.

Also, line 129 treats a curl failure (a network drop) as "does not match the signed checksum".

The fallback was a deliberate choice in round 1 (SEC-5: "A failed check must also not leave the maintainer without Claude"). The auto-updater limits what the first-install check protects, and an attack is unlikely. Minor, as the finding rates it.

**Done:** Fixed: download problems and failed checks are told apart; a failed check says not to install Claude Code another way and what to do instead, and keeps gpg's status lines in ~/tgos-handoff/claude-install-error.txt; START-HERE says the same.

#### BG-3 (minor): refuted

**Finding** (lab/handoff-setup-test.sh; Line 106 (the query) and the check labels at lines 83 and 124 ("Firefox opens web links, a Flatpak of the user"). Also evidence/handoff/review.md:37 (RP-1 Done: "...and that Firefox opens web links afterwards") and tools/set-up-this-pc.sh:184-187): An overclaim. The lab never opens a link. The "opens web links" checks only run `xdg-mime query default x-scheme-handler/https` over ssh, with no Plasma session, so xdg-utils uses its generic backend (mimeapps.list and mimeinfo.cache). On the real PC the setup runs inside Plasma (Dolphin's terminal), where xdg-mime and xdg-settings take their KDE code paths. The script hides their failures with `|| true` (lines 184-185), and its message "Firefox is installed; web links open in: ..." (line 187) comes from the same query. A configuration lookup in another environment is recorded as behaviour, against the project's rule not to overclaim.

**Evidence given:** The first and second runs and the 'what the setup left' check all run through `gssh` (ssh), not in a desktop session (lines 74, 88-111). setup-test.txt:205 shows the query result "browser: org.mozilla.firefox.desktop", and setup-test.txt:222 shows "+++ ok: Firefox opens web links". E-061 itself claims only that Firefox is installed, and that the sign-ins and windows on a real screen were not testable.

**Skeptic:** The finding's key premise is wrong. It says that on the real PC, inside Plasma, "xdg-mime and xdg-settings take their KDE code paths". The 0.1.7 base has xdg-utils 1.2.1-6.fc45 (rpm-old-desktop.txt line 2586).

In upstream 1.2.1 (I read Debian's 1.2.1-2 copy, whose only xdg-mime patch adds a mkdir in make_default_generic):
- The query is dispatched as `if [ "$DE" = "kde" ] && [ "$KDE_SESSION_VERSION" -lt "6" ]; then defapp_kde`, and otherwise `defapp_generic` for every desktop but LXQt.
- The default is written with make_default_kde and then make_default_generic for every desktop but LXQt.

So on Plasma 6 (KDE_SESSION_VERSION=6), the setup's queries at lines 178 and 186 run the same defapp_generic function as the lab's queries over ssh. The only addition is the desktop-specific kde-mimeapps.list, read from XDG_CURRENT_DESKTOP, and that lookup checks that the .desktop file exists. The value the lab checked is the value the real PC's message reports.

Only xdg-settings takes a KDE path in Plasma, where it sets BrowserApplication in kdeglobals. Its hidden failure does not change the query result, and KDE honours the [Default Applications] entry in ~/.config/mimeapps.list. A failed `xdg-mime default` would not be hidden either: the follow-up query at lines 186-187 would print '?' or another program.

What remains is wording: "opens web links" against "is the default handler for https". The log prints the raw query output right above the label. E-061 claims only that Firefox is installed, and it already says the two sign-ins and windows on a real screen were not testable.

Caveat: Fedora's dist-git was unreachable (bot wall), so a Fedora-only patch to this dispatch cannot be ruled out, but nothing suggests one.

**Done:** Refuted (covered by FX-07).

### the claims against the final logs

#### CL-01 (critical): confirmed

**Finding** (DEVELOPMENT.md; Section 5a hand-off bullet (line 282: 'the data partition got set-up-this-pc.sh ... reviewed independently before the stick was written ... Written and read back identical'); 5a 'For the project lead' (line 317: 'the stick's START-HERE.md, steps 0 and 7'); E-061 (line 229: '(b) tools/set-up-this-pc.sh, copied to the stick's data partition', '(c) Before the stick was written', 'every one dealt with before the stick was written'); evidence/handoff/review.md lines 3 and 8; evidence/physical/usb-stick-0.1.7.txt lines 7, 10, 23, 51): The physical stick does not hold what the records say. Its TGOS-DATA partition still has the files of 14:27: the pre-review START-HERE.md, a SHA256SUMS listing 19 files, no set-up-this-pc.sh, and an older project-move memory note. The reviewed and tested files (START-HERE.md 5f7ad0ab..., set-up-this-pc.sh 73f3370c...) exist only in the session scratchpad. The lab ran on a 512 MB FAT image built from a copy of that folder, not on the stick. The stick's START-HERE is the text round 1 found wrong: 'written unchanged to the start of the stick', 'Before you wipe or give away the old PC', and 'Install Claude Code' with no setup script and no browser. Following it, the maintainer cannot complete the Claude sign-in (RP-1). The records still say, in the past tense, that the stick got the script and was written after the review, so nobody would think to rewrite it. usb-stick-0.1.7.txt has no entry for a later write. Its last entry, 'Afterwards (14:35 CST)', is itself mis-timed: commit 6819546 added that line at 14:27:11, and the files on the stick are dated 14:27.

**Evidence given:** Read-only on this PC: Get-Volume F: = TGOS-DATA FAT32; Get-Partition F: = disk 2, partition 3, offset 6191841280 (= sector 12093440, record line 6). F:\ holds SHA256SUMS (1,890 bytes, 14:27, 19 entries, no set-up-this-pc.sh), START-HERE.md (7,534 bytes, sha256 dacb6cb5..., 14:27), claude/, lab/, plans/, repo/. There is no set-up-this-pc.sh. F:\START-HERE.md line 6: 'written unchanged to the start of the stick'. Its steps run 1-7 with no step 0 and no browser. F: lists project-move-to-linux-2026-12-10.md as 7f9ca76f...; the staged copy is 1115b415.... The staged SHA256SUMS has 20 entries including set-up-this-pc.sh 73f3370c.... setup-test.txt lines 2-6: 'FAT32 image ... (copy of /var/tmp/handoff-data)'. git log: 6819546 is dated 2026-12-10 14:27:11 -0600 and adds record line 51 ('Afterwards (14:35 CST)').

**Skeptic:** Confirmed. Severity is critical if the stick is handed over as it is now. Read-only checks today at 16:38 CST: F: is TGOS-DATA (FAT32, disk 2, partition 3, offset 6191841280 = sector 12093440). Its root holds START-HERE.md (7,534 bytes, 14:27, sha256 dacb6cb5...) and SHA256SUMS (1,890 bytes, 19 entries). There is no set-up-this-pc.sh. F:\START-HERE.md is the pre-review text. Line 6 says 'written unchanged to the start of the stick'. Its steps run 1 to 7 with no step 0. Step 3 says 'Install Claude Code' with no method and no browser. Step 6 says 'Before you wipe or give away the old PC'. F:\claude\memory\project-move-to-linux-2026-12-10.md is 7f9ca76f... (the staged copy is 1115b415...). The tested set (START-HERE 5f7ad0ab..., script 73f3370c..., a 20-entry SHA256SUMS) exists only in the scratchpad, with the script also in the untracked tools/. Yet the records say otherwise. DEVELOPMENT.md 5a says 'the data partition got set-up-this-pc.sh ... reviewed independently before the stick was written'. E-061 (b) and (c) say the same, and so do review.md lines 3 and 8. 5a line 317 sends the maintainer to 'steps 0 and 7', which the physical stick does not have. usb-stick-0.1.7.txt records no later write. Its 'Afterwards (14:35 CST)' line was committed at 14:27:11 (6819546), and the F: files are dated 14:27:00, so '14:35' is wrong. The staged START-HERE line 24, '(added 2026-12-10, 14:35)', has the same error. A refresh script exists (scratchpad\handoff\stick-update.sh, 15:24) but was never run. As written it would also rebuild the bundle from the working repository and copy the live memory notes, whose project-move note already differs from the tested copy. So running it as is would put an untested set on the stick.

**Done:** Done with BG-1.

#### CL-02 (major): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; 'For the next Claude session': line 104 ('E-054 to E-061'), line 107 ('tested VIRTUAL: evidence/handoff/setup-test.txt'), lines 112-113 ('python3 tools/hw-support.py --this-system ... compare it with evidence/handoff/hardware-support-0.1.7.txt'), line 116 ('tools/redact.py reads that file'); review.md SEC-7 'Done:' (line 226); E-061 (b) 'the old PC's user names for tools/redact.py'; DEVELOPMENT.md line 280 ('the commit after it adds only the stick's record'); setup-test.txt line 184): The project the maintainer's PC receives lacks the hand-off's own tools and records, but START-HERE and the review say they are there. The stick's bundle ends at e78ac13. The final lab run cloned GitHub main 6819546. Neither commit has E-061, tools/hw-support.py, tools/set-up-this-pc.sh, tools/windows-devices.ps1, evidence/handoff/ or the new tools/redact.py: 6819546:tools/redact.py takes one --user and no names file. So the next session's first pointers lead to missing files. 'tools/redact.py reads that file' and SEC-7's 'Fixed ... tools/redact.py now reads that file' are true only of an uncommitted working tree on Windows. Without them, the safety net for the old user name is missing. The lab check 'the old PC's user names are kept for tools/redact.py' passed with a redact.py that ignores the file. 5a's bundle sentence is out of date: two commits, 63338bc and 6819546, follow e78ac13, and both change DEVELOPMENT.md. No record says these files must reach GitHub's main before the maintainer runs the setup.

**Evidence given:** git status: ?? tools/hw-support.py, tools/set-up-this-pc.sh, tools/windows-devices.ps1, evidence/handoff/, tests/test_redact.py; M tools/redact.py, DEVELOPMENT.md. git bundle list-heads of repo/tgos.bundle: every head at e78ac13. git rev-parse origin/main = 6819546. git ls-tree 6819546 contains none of the files above. setup-test.txt lines 193-196: 'project: 6819546 ...', 'same as GitHub main: yes', 'work tree: ?? CLAUDE.md'. No 'push' precondition appears in 5a or START-HERE.

**Skeptic:** Confirmed, major. `git ls-remote` today shows GitHub main = dev = next = 6819546. `git ls-tree 6819546` contains none of tools/hw-support.py, tools/set-up-this-pc.sh, tools/windows-devices.ps1, evidence/handoff/ or tests/test_redact.py. Its DEVELOPMENT.md has no E-061 (grep count 0). Its tools/redact.py takes one --user and no names file; the names-file version exists only as an uncommitted diff. Every head of the bundle (staged and on F:, 30313961...) is at e78ac13. The setup clones the bundle and fast-forwards to origin/main, so ~/tgos gets exactly 6819546. The lab run shows this (setup-test.txt lines 193-196: 6819546, 'same as GitHub main: yes'). START-HERE lines 104-116 then send the next session to E-061, evidence/handoff/setup-test.txt, tools/hw-support.py and hardware-support-0.1.7.txt, and say 'tools/redact.py reads that file'. That is false for the code the PC receives, so the SEC-7 safety net for the old user name would be missing. The lab check at setup-test.txt line 184 only counted the names written to the file. No record (5a, E-061, START-HERE, the memory note) says the hand-off must be committed and pushed, or re-bundled, before the setup runs. START-HERE allows the Samsung disk, and that choice would erase the uncommitted work on C:. The 5a sentence '(the commit after it adds only the stick's record)' is stale: two commits follow e78ac13 (63338bc and 6819546), both change DEVELOPMENT.md, and 63338bc also adds the build script.

**Done:** Done with FX-01.

#### CL-03 (major): confirmed

**Finding** (DEVELOPMENT.md; E-061 (line 229) '(b) VIRTUAL lab: ... run as the normal user on the ISO-installed 0.1.7 (tgos-iso ...)' and '(b) 49 checks pass: a fresh TGOS has no web browser'; 5a line 282 '(tested VIRTUAL on an ISO-installed 0.1.7 ...)'; START-HERE lines 40-41 'tried out on TGOS 0.1.7 installed in a virtual machine'; setup-test.txt line 32): The setup was not tested on an ISO-installed 0.1.7. tgos-iso was installed from the lab's unattended 0.1.6 ISO (E-059 c) and updated to 0.1.7 from GitHub by uupd. It was then switched to the NVIDIA image and back (E-059 d) and reused as it was left, with only earlier test runs' files deleted. The maintainer installs from the interactive 0.1.7 ISO. Their user's sudo asks for a password, and Homebrew is set up at that very first start. The lab VM had passwordless sudo (the unattended ISO's user), Homebrew ready for hours, and /etc merged from 0.1.6. So 'ISO-installed 0.1.7', 'TGOS 0.1.7 installed in a virtual machine' and 'a fresh TGOS' all describe a different starting point than the one tested.

**Evidence given:** lab/handoff-setup-test.sh line 9: VM default 'tgos-iso (an ISO-installed TGOS, as lab/github-nvidia-test.sh leaves it)'. lab/github-nvidia-test.sh line 6: 'as lab/github-update-test.sh leaves it'. lab/github-update-test.sh lines 2, 5, 11: 'a system installed from the previous version's ISO', 'OLD-UNATTENDED-ISO', 'tgos-iso, which is deleted and installed again'. evidence/M5/0.1.7/github-update.txt lines 8-10: 'installation of the previous version from its ISO ... running: 45.20261125-tgos.0.1.6'. setup-test.txt line 167: saved attestation 'FROM AN EARLIER BOOT', issued_at 1796924877 = 2026-12-10 17:47:57 UTC, the time of the NVIDIA test (github-nvidia.txt line 56). Harness lines 13 and 47-51: passwordless sudo, and earlier runs' files removed.

**Skeptic:** Confirmed, but the true severity is minor, not major. The facts hold. lab/handoff-setup-test.sh line 9 uses tgos-iso 'as lab/github-nvidia-test.sh leaves it'. lab/github-update-test.sh installs tgos-iso from OLD-UNATTENDED-ISO; github-update.txt lines 8-10 show it 'running: 45.20261125-tgos.0.1.6' before uupd moved it to 0.1.7. The saved attestation at setup-test.txt line 167 has issued_at 1796924877 = 2026-12-10 17:47:57 UTC, which is the NVIDIA test (github-nvidia.txt lines 53-56). image/installer/unattended-lab.ks.in gives the user 'NOPASSWD: ALL', a German locale, and disables uupd.timer. The maintainer's interactive install has password sudo, English, uupd running at the first start and Homebrew set up at the first start. So 'on the ISO-installed 0.1.7' (E-061, 5a), 'TGOS 0.1.7 installed in a virtual machine' (START-HERE) and 'fresh' describe a different starting point. The check 'a fresh TGOS has no web browser' ran after the harness deleted the user's Flatpaks and mimeapps.list (harness lines 47-49). Why only minor: every record labels the run VIRTUAL. The no-browser conclusion rests on round 1's package and ISO evidence, which covers both ISOs (system flatpaks: 0). The setup changes only the home folder, so an /etc merged from 0.1.6 does not affect it. The difference that matters, sudo with a password and the questions, is CL-04.

**Done:** Fixed: E-061, START-HERE and the test's header describe the VM as it was (installed from the lab's unattended 0.1.6 ISO, updated to 0.1.7, switched to the NVIDIA image and back); 'fresh' was dropped.

#### CL-04 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; 'What was checked', lines 40-41 ('tried out ... without the two sign-ins'); E-061 last column ('Not testable in the lab: the two sign-ins and windows on a real screen'); review.md RP-3 'Done:' (line 73)): The statement hides that the run used --yes. With --yes the script asks nothing, skips steps 9 and 11, and runs step 10 only because the lab user's sudo needs no password. So `sudo -v` (script line 291) never ran. Also never run: the password prompt, RP-3's branch for a refused password, the 'Start?' and Firefox questions, and step 11's `setsid -f konsole`. The maintainer does all of these. START-HERE names only the two sign-ins as left out. E-061 calls only the sign-ins and windows untestable, although the questions and the password can be driven in the lab with lab/pty-screen.py, as Claude's first screen was. RP-3's 'Tested in the lab' covers no execution of the new `sudo -v` code.

**Evidence given:** setup-test.txt line 57: 'bash set-up-this-pc.sh --yes'. set-up-this-pc.sh line 27 ('Option --yes: no questions ... Steps 9 and 11 are left out then, and step 10 runs only where sudo needs no password'), lines 45-46, 181, 268, 282, 291 ('(( YES )) || sudo -v'), 310-311. handoff-setup-test.sh lines 12-14. START-HERE lines 83-84: the password question and 'Start Claude Code now? Yes'.

**Skeptic:** Confirmed, minor. setup-test.txt line 57 runs `bash set-up-this-pc.sh --yes`. With YES=1, confirm() returns 0 without reading and offer() returns 1, so steps 9 and 11 are never offered. Step 10 runs only because `sudo -n true` succeeds (line 281). Line 291, `(( YES )) || sudo -v`, short-circuits. So `sudo -v`, the password prompt and the 'No administrator password was accepted' branch (RP-3's fix) never ran, and neither did step 11's `setsid -f konsole`. START-HERE lines 40-41 name only the two sign-ins as left out. E-061 says only 'the two sign-ins and windows on a real screen' cannot be tested. RP-3's Done line says 'Tested in the lab, where the user's sudo needs no password', which hints at the gap but does not say the new branch was never run. The interactive path can be tested in a VM with a pty driver. lab/pty-screen.py as written only answers terminal queries, so it would need a small input feature (the finding slightly overstates this). Reading the interactive code found no bug, so this is a coverage claim, not a failure.

**Done:** Fixed: a new lab step answers the questions through a terminal with a sudo that asks for a password (three wrong passwords, then the right one); START-HERE and E-061 list what is still untested.

#### CL-05 (minor): confirmed

**Finding** (DEVELOPMENT.md; E-061 last column (line 229): 'the installer stays the released, tested ISO (a per-PC installer would be a new, untested artifact)'): This is the 'unchanged' overclaim that SEC-6/LP-06 removed elsewhere, and this same cell lists it among the statements the review found. The stick's installer region differs from the release ISO in 149 bytes: new partition tables and a re-implanted media checksum. It does not hash to 67f807a8.... 'Tested' is also too broad. 0.1.7's installation test used the lab's unattended ISO. The interactive installer on the stick was not installed in any 0.1.7 test, and the stick image was booted in a VM only as far as the installer's welcome page.

**Evidence given:** usb-stick-0.1.7.txt lines 11-22 (66 + 83 bytes differ; 'implantisomd5 --force'; the VM boot test ends at 'WELCOME TO TGOS 45.'). START-HERE lines 5-9: 'the stick does not have the ISO's SHA-256'. evidence/M4/0.1.7/iso/artifacts.txt: iso-interactive 67f807a8... and iso-unattended f86ab3b9.... E-057: 'installation from the unattended ISO'. DEVELOPMENT.md line 290: 'it was not installed by hand'.

**Skeptic:** Confirmed, minor (a fix to one phrase). usb-stick-0.1.7.txt lines 11-18 show the stick's installer region differs from the release ISO in 149 bytes: new partition tables and a re-implanted media checksum (implantisomd5 --force). So the stick's installer is itself a slightly new artifact. The parenthetical 'a per-PC installer would be a new, untested artifact' implies it is not. The same E-061 cell lists 'unchanged' among the overclaims the review found. 'Tested' is broader than the record. 0.1.7's release run installed from the unattended ISO (E-057, judged-install.txt). The interactive ISO got only a structural check (iso-interactive-finish.txt). 5a line 290 says 'it was not installed by hand'. The stick image was booted only as far as the installer's welcome page (record lines 19-22). The precise facts already appear in 5a and START-HERE, so this is an internal inconsistency in E-061, not a hidden risk.

**Done:** Fixed: E-061 says what of the stick's installer is the release's, and that no 0.1.7 test installed from the interactive ISO.

#### CL-06 (minor): confirmed

**Finding** (DEVELOPMENT.md; E-061 last column (line 229): 'the review found the serious one the lab could not: without a browser neither sign-in would have worked'): The review record says the opposite on both points. The lab could have tested for a browser and did not. The GitHub sign-in works without a browser on the PC, through the device code entered on a phone. The final lab run does test for a browser, which shows the lab could. The sentence excuses a gap in the lab's coverage and overstates the failure.

**Evidence given:** review.md line 21: 'whether a browser exists can be tested'. Line 30: 'The lab test never checks for one, although that can be tested.' Line 35: 'GitHub is less affected: its device code can be entered on a phone at github.com/login/device'. setup-test.txt line 32: '+++ ok: a fresh TGOS has no web browser (review RP-1)'. set-up-this-pc.sh line 267 and START-HERE line 81 give the phone fallback.

**Skeptic:** Confirmed, minor. The review record that this sentence summarises says the opposite on both points. review.md line 21 (the reviewer): 'whether a browser exists can be tested'. Line 30 (the skeptic): 'The lab test never checks for one, although that can be tested'. Line 35: 'GitHub is less affected: its device code can be entered on a phone at github.com/login/device'. The final lab run does check for a browser (setup-test.txt line 32), which shows the lab could. The script (line 267) and START-HERE (line 81) now give the phone fallback for GitHub. So 'the lab could not' and 'neither sign-in would have worked' are both inaccurate. For a layman, only the Claude sign-in was effectively blocked.

**Done:** Fixed: E-061 says that the lab had missed the browser (it never looked for one), and that only the Claude sign-in was blocked (GitHub's code can be typed on a phone).

#### CL-07 (minor): confirmed

**Finding** (evidence/handoff/review.md; RP-1 'Done:' (line 37): 'START-HERE says so and names the fallbacks (Bazaar; c in Claude; github.com/login/device on a phone). The lab test checks ... that Firefox opens web links afterwards'; setup-test.txt line 222): The Done line claims more than START-HERE and the lab show. START-HERE never mentions Bazaar; only the script's error messages do. If the Firefox install fails, START-HERE step 6 still says 'paste the address into Firefox'. The lab did not check that Firefox opens web links. Over ssh, with no desktop session, it only read xdg-mime's configured default for https. No link was opened by xdg-open/kde-open, gh or Claude. The log's own check name ('Firefox opens web links') makes the same overclaim.

**Evidence given:** A search of START-HERE.md finds no 'Bazaar' (only set-up-this-pc.sh lines 189 and 192 have it). START-HERE line 88. handoff-setup-test.sh lines 106 and 124 (`xdg-mime query default x-scheme-handler/https`). setup-test.txt lines 205 and 222.

**Skeptic:** Confirmed, minor. 'Bazaar' does not occur anywhere in the staged START-HERE.md; it appears only in set-up-this-pc.sh lines 189 and 192. So the Done line's 'START-HERE ... names the fallbacks (Bazaar; c in Claude; github.com/login/device on a phone)' is wrong for one of the three. If the Flatpak install fails, START-HERE line 88 still says 'paste the address into Firefox'. The harness only compares `xdg-mime query default x-scheme-handler/https` with org.mozilla.firefox.desktop and lists the user's Flatpaks (harness lines 106 and 124). It does this over ssh, with no desktop session. Nothing ever opened a link: no xdg-open or kde-open call, no gh, no Claude. So the check name 'Firefox opens web links' (setup-test.txt line 222) and the Done claim say more than was tested. Note: the setup's own browser check (step 6) and the later link opening will run in the maintainer's Plasma session, whose environment (desktop and XDG variables) differs from the ssh session. The lab result is therefore only indicative there, though no failure was shown.

**Done:** Fixed with FX-02 and FX-07.

#### CL-08 (minor): confirmed

**Finding** (evidence/handoff/setup-test.txt; Lines 273-276: '+++ ok: a first start that is broken off leaves the first prompt for the next start'): The harness checks only that the marker file is absent. The launcher also starts Claude plainly, without the hand-off prompt, when any *.jsonl exists in Claude's folder for the project. After the real 25-second run, the harness neither looked for such a file nor started the launcher again. If Claude Code had written a session file during onboarding, this check would still pass while the next start lost the hand-off prompt. The ok line claims a result that was not tested.

**Evidence given:** handoff-setup-test.sh line 139 (only `[ -e ~/.config/tgos/claude-first-start-done ]`) and line 142. set-up-this-pc.sh line 223: `if [[ -e "$done_marker" ]] || compgen -G "$HOME/.claude/projects/$key/*.jsonl"`.

**Skeptic:** Confirmed, minor. The launcher passes the hand-off prompt only if there is neither a marker nor any ~/.claude/projects/<key>/*.jsonl (set-up-this-pc.sh line 223). After the real 25-second run, the harness checks only the marker (handoff-setup-test.sh lines 139 and 142). It never lists *.jsonl and never starts the launcher again. The stub tests (lines 144-160) use separate home folders and a fake claude, so they cannot show what the real Claude Code writes during onboarding. Claude Code probably writes no session file before the first message, but the ok line at setup-test.txt line 276 states a result that was not measured.

**Done:** Fixed: after the real first start the lab lists the session files (none) and starts the launcher again, which passes the prompt.

#### CL-09 (minor): confirmed

**Finding** (C:\Users\user\AppData\Local\Temp\claude\s\163163605145\scratchpad\stick\TGOS-DATA\START-HERE.md; Line 111 ('It is device-unique (TPM data): use it, summarise it, but never commit it as it is'); E-061 last column ('the output stays in the home folder, because it is device-unique'); set-up-this-pc.sh line 304 ('It names this PC's TPM'), shown to the maintainer): The code does not support calling the output of `sudo tgos status` device-unique TPM data. Locally, TPM-1 prints only whether the TPM is present and its major version. EK certificate and manufacturer details appear only in remote attestation results. cmd_status prints the checks, the verdict and, if one is saved, a short attestation summary. So the maintainer is told that something names their TPM when it does not. The project's first PHYSICAL result would then be kept out of the evidence as raw output for a reason that does not apply. The rule is meant for EK certificates and raw firmware logs.

**Evidence given:** src/tgos/cli.py lines 15-24 (_print_checks) and 82-118 (cmd_status). src/tgos/policy/checks.py lines 687-711: EK details only when ctx.mode == 'remote'; the local TPM-1 detail is '/dev/tpm0 present=..., TPM major version=...'. setup-test.txt lines 117-170 (the full saved output: no TPM identity).

**Skeptic:** Confirmed, minor. Plain `sudo tgos status` prints the checks, their details and the verdict (cli.py _print_checks). If an attestation is saved, it adds one summary line: state, signature status, lifetime, trust class, verifier name, issued_at (cmd_status). Locally, TPM-1 prints only '/dev/tpm0 present=..., TPM major version=...' (checks.py, local branch). EK details appear only in remote mode, and src/tgos/status reads no TPM manufacturer or EK. The full VM output (setup-test.txt lines 117-170) has no TPM identity. So 'It names this PC's TPM' (script line 304, shown to the maintainer), 'device-unique (TPM data)' (START-HERE line 111) and E-061's 'because it is device-unique' are false. One caveat: when MB-2 fails, it prints logged device paths, and describe_device_path renders HD(n,GPT,<partition GUID>), so a redaction check before committing the raw output is still sensible. Keeping the output out of git is cautious and harms no one's privacy. The defect is a false statement to the maintainer and a wrong reason in the record.

**Done:** Fixed: the script, START-HERE, E-061 and the notes say what the saved output holds (TGOS's checks and verdict, no EK certificate or TPM identity) and that it is read for anything identifying before any of it goes into git.
