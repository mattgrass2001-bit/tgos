# The keys that sign TGOS's updates

Every PC with TGOS takes an update only with a signature of a key that its running version names. This page says which keys there are, where
they are, how a version is signed, and what to do when a key is lost or stolen. The reasons are in [D-360](decisions.md#d-360), [D-361](decisions.md#d-361) and [D-363](decisions.md#d-363), the risk in
the [threat model, R8](threat-model.md#r8--compromised-signing-key--open-by-nature).

**State on 2026-12-29:** the new keys exist. `make` ran once on the development PC (E-707, PHYSICAL), and their public halves, each with a good proof, are in [release/update-keys.json](../release/update-keys.json) and in the source of the version after 0.1.10.
Up to 0.1.10, PCs know the first two keys only, and GitHub's job has signed every version so far with the first main key, which is a secret there ([KI-14](known-issues.md#security-residual-risks)). The first developer build with the new keys is out, signed with that key and with the new developer key (E-709). The other steps below were tried with test keys (UNIT, VIRTUAL). With the real ones they are **[UNTESTED]**.

## The keys

| Key | Signs | Accepted by | Where it belongs |
|---|---|---|---|
| `main` | every tested version | PCs with the version after 0.1.10 and later | working stick, safe stick |
| `spare` | nothing, until `main` is lost or stolen | the same PCs | safe stick only |
| `first-main` | every tested version and developer build too, for the PCs that do not know `main` | PCs with 0.1.6 to 0.1.10 | GitHub (secret `TGOS_SIGNING_KEY`), [where it stays](#the-first-key-on-github-stays) |
| `first-spare` | nothing | PCs with 0.1.6 to 0.1.10 | no step of this page uses it |
| `developer` | the developer builds | PCs with the version after 0.1.10 and later, and only for `tgos-dev` and `tgos-nvidia-dev` | GitHub (secret `TGOS_DEV_SIGNING_KEY`) |

Who has only one USB stick keeps the safe copy as a closed file in a cloud drive ([below](#with-one-usb-stick)). In this table it is the safe stick.

Which PCs with TGOS on them a thief could give a false update. With a key alone they still need a way to hand it out, as a rule the right to publish under the project's address:

| Stolen | Today | After all steps of this page, for PCs with the version after 0.1.10 |
|---|---|---|
| a login of the GitHub account, or a token that can push | every PC: a workflow can read the first main key, and the same login can publish | only PCs that chose the developer builds |
| the files on the development PC | every PC: the token for GitHub is there | only PCs that chose the developer builds |
| the working stick or the safe copy without its passphrase | (there is none) | none |
| the working stick with its passphrase, and the GitHub login | (there is none) | every PC, until a version signed with `spare` replaces the key |
| the safe copy with its passphrase, and the GitHub login | (there is none) | every PC, and `spare` is no way out, because the thief has it too |

**PCs with 0.1.6 to 0.1.10** stay as they are in the middle column until they run the version after 0.1.10: they trust the first main key, and it stays on GitHub.

**New installations are another matter.** With the GitHub login a thief can also replace the installer, `tools/switch-from-bazzite.py` or this guide. A PC that is installed from those trusts the thief's keys from its first start. No signing key
can stop that ([below](#what-this-does-not-solve)).

## Once: make the keys

About ten minutes. It needs two USB sticks (the files on them stay), paper, and a PC with TGOS. A USB hard disk, or a memory card in a USB reader, counts as a stick; for one stick there is [another way](#with-one-usb-stick). Nothing is deleted, and nobody needs the first keys for it. Take the program from the commit that was reviewed, not from a checkout that has moved on: `git log -1` has to name it.

```
python3 -I tools/update-keys.py make
```

The desktop does not open a stick by itself: click it in the file manager, or "Mount and Open" in the message that appears. The program offers only USB sticks with an ordinary file system. It names a stick that it leaves out: one that is encrypted, or one with Btrfs.

**GitHub's first key has to be there.** The program looks with `gh` whether GitHub has the secret `TGOS_SIGNING_KEY`, and makes nothing when it is missing: PCs with 0.1.6 to 0.1.10 would not take a version with new keys then. When `gh` cannot tell, it names the page where you can look. On that page, only read the names in the list: never click the pencil or the bin in the line of `TGOS_SIGNING_KEY`. The only thing that is ever added there is `TGOS_DEV_SIGNING_KEY`, and only when the program asks for it.
GitHub never shows a value that it has: the box is empty when you open it, and that is normal. It only shows since when.

The program makes `main`, `spare` and `developer`. It shows a passphrase for each stick, once, and asks for it again from the paper. Write the word and the day and time that the program shows next to it, so that the paper of another run is not taken for this one. Type a passphrase only after a line that begins with "Passphrase" or "Type it": what is typed earlier does not count. **Do not copy a passphrase with the mouse:** the desktop remembers copied text, on the disk too, and only typing shows that the paper is right. The program refuses a passphrase that is pasted. And never put the text of that window
into a chat while a passphrase is on it. It writes each stick, waits until the stick was taken out
and plugged in again, reads every key back, opens it with the typed passphrase, and lets it sign. Two partitions of one stick do not count as two sticks. Only when both sticks are good does it
send the developer key to GitHub and write `update-keys.json`. That file has only public halves, and a proof for each: a text that the private half has signed.

**When `make` stops half way,** nothing is lost: PCs with TGOS and GitHub's first key are as they were. The new keys are worth nothing. Delete the folder `TGOS-update-keys` on the stick that the program names, tear up the papers with the day and time of this run, and start again. Closing the window counts as stopping it. Use Shift and Delete: Delete alone can leave the folder in the stick's trash.
The program says so when it could not delete what it had written. A stick that was pulled out is plugged in again, and the folder deleted. For a stick that has turned read-only take another one.
When a stick comes back without what was written, the program says that, too. Then stop it with Ctrl and C, start again, and use Safely Remove. If it happens again, take another stick.

At its end `make` also puts `update-keys.json` on each stick. It is the sign that the run got to its end, and `check` looks for it.

`make` runs once. When the project has new keys already, it stops. When only GitHub has a key for developer builds, it asks first. It sees that with `gh`; without it, it names the page where you can look. It also reads the newest developer build, and stops when that has a key of its own.
**Make keys again only while no version and no developer build with the first set is out.** PCs trust the keys of a build that they run. A second set would replace `TGOS_DEV_SIGNING_KEY`, the last key that signs for them, and they would refuse every later build. While none is out, a new set harms nobody. **Delete nothing before the program has looked:**

1. Take `release/update-keys.json` out of `dev`, with everything that `tools/new-update-keys.py` wrote, and wait five minutes. Rename `update-keys.json` on the PC, if it is still there.
2. Start `make`. When GitHub has a developer key, it looks at the newest developer build and stops when PCs have the first set already. Then keep every copy and every paper. When GitHub has none, nobody looks: read on the page of the packages that no developer build came out since the first set went into `dev`.
3. When it asks for the stick, delete the folder of the first set there. After it has said "Done", delete the file of the first set in the cloud drive, and tear up its papers.

### With one USB stick

```
python3 -I tools/update-keys.py make --one-stick
```

The stick becomes the working stick. The safe copy becomes one file, `TGOS-safe-copy-XXXXXX.zip`, which goes to a cloud drive. Every key in it is closed with the passphrase "safe". It needs three papers: two with the passphrase "safe", one with "working".
The six letters and digits in the name are different for every run, and the program shows them, so nobody takes the file of a stopped run for the good one.

1. The program makes the working stick first, as above. Then it writes the file into the folder for downloads.
2. Upload it in the browser to a cloud drive that you use already. Two-step login should be on for that account. Not to GitHub, and not only onto a phone, which is mostly where the stick is: one fire would take both.
3. The program deletes the PC's own copy. Download the file again, in a private window of the browser, into the same folder. The private window shows that the file is really there and that the login works. The program takes it only when it came to this PC after that and is the same file, byte for byte. Then it opens it with the passphrase from the paper and lets every key sign.
   It cannot see where the file was in between. So do not lay a copy by before you upload it.

When a `make --one-stick` stops half way, delete the file of that run too, in the cloud drive and in the folder for downloads. The program names it.

From then on:

- **Never delete the file in the cloud drive.** The download on the PC can go into a second cloud drive, at another company. Then one closed account is no loss. After that it is not needed on the PC anymore.
- **Never keep the passphrase "safe" where the file is, or anywhere online:** no photo of the paper, no note on the phone, no password manager that is synced. The file and that passphrase together are both keys.
- **One paper "safe" goes into another house, with what gets you into the cloud drive without the PC and the phone.** After a fire the stick, the PC and the phone may be gone, and then both are needed: the way into the account, and the passphrase. At Google these are the [backup codes](https://support.google.com/accounts/answer/1187538), at Apple a [recovery key](https://support.apple.com/109345) or a
  [recovery contact](https://support.apple.com/102641). The password of the
  account does not belong on the same paper.
- **The stick is for the releases only.** Move other files off it. Do not write an installer onto it, which erases it, and do not plug it into other PCs. Its paper "working" lies somewhere else than the stick.

What this gives up, compared with a second stick:

- The file is not offline. Whoever gets into the account can copy it, and nobody would notice. From then on only the passphrase protects it. It is made at random with 100 bits, which is out of reach of guessing, but it cannot be changed for a copy that is already gone.
- When the account is lost or closed, or the file is deleted there, the safe copy is lost without a sign. So the stick notes the day on which the file last came back and was good. `sign` shows it at every release, and asks for a [check](#once-a-year-check) when that was more than 60 days ago.
- The program sees a stick leave and come back. For the file it has to believe that it was away.

**A second stick later** needs no new keys: [`copy`](#a-new-stick-from-a-copy-that-is-left) makes a safe stick from the file. The file can stay in the cloud drive as a third copy. Deleting it helps only against a thief who comes later:
a copy that somebody took before stays good, with the same passphrase.

### Afterward

- The working stick stays at hand, not in the PC. The safe stick and its paper go to two other places. `to-print.txt` on the safe stick is the same keys
  for paper, in case the stick fails; it is worth nothing without the passphrase. A printed page is the last way out: it has to be typed into files again, `openssl` can open those, and `update-keys.py` cannot, because the page lacks `keys.json`.
- The maintainer looks once whether GitHub's list of secrets has `TGOS_DEV_SIGNING_KEY` beside `TGOS_SIGNING_KEY`. Without it no developer build with the new keys comes out.
- The project puts `update-keys.json` into `release/` and runs `tools/new-update-keys.py` on a commit whose version is not published yet (done on 2026-12-29). It writes the
  public keys into the image, `data/update-source.json` and `tools/switch-from-bazzite.py`, and refuses a key without a good proof.
- **When the first developer build with these keys is out,** the project checks that a PC with 0.1.10 accepts both editions, and notes its number [below](#the-developer-build-that-leads-across).
- The program ends with a look at GitHub. If `TGOS_SIGNING_KEY` is gone or another one since `make` began, it says so: then change nothing more on GitHub and read [the table](#when-something-goes-wrong). When GitHub does not answer, it asks you to look at the page.
- **From that commit until its version is published,** a PC on developer builds cannot go back to the tested versions with `ujust tgos-updates`: `stable` has no signature that it accepts.
  It can start the previous version from the boot menu. For the same time `tools/switch-from-bazzite.py` of that commit cannot load `stable`.

## At every release: sign it

The order: the release test records both digests, the tag is pushed, GitHub builds the images again, compares them and uploads them without a signature. The job
`sign and publish` then stops and says that the version is not signed yet. Now plug in the working stick:

```
python3 -I "/run/media/$USER/STICK/TGOS-update-keys/update-keys.py" sign VERSION DIGEST-OF-TGOS DIGEST-OF-TGOS-NVIDIA
```

STICK is the name of the stick. Keep the quotation marks, because the name can have a space. (Or open the folder `TGOS-update-keys` on the stick in the file manager, right-click in it, choose "Open Terminal Here", and run `python3 -I update-keys.py sign ...`.)

Both digests are needed whole, all 64 characters. A part of one can be forged: another image with the same first 12 characters is found in hours. They stand at the end of the log of the release run, in the lines
`tgos=sha256:...` and `tgos-nvidia=sha256:...` below "6. the digests for GitHub".

**Take them from the PC that ran the release run, noted there before anything was pushed.** Then a stolen GitHub login cannot change what is signed. When the release run ran on GitHub's machines, there is no such second source: its record comes from the
same login as the list. The signature then protects against a thief who has a key or who comes later, not against one who had the login during that run.

Before it asks for the passphrase, the program

- compares both with the list at the version's tag, and shows them whole;
- reads both images from the registry and checks their version;
- checks that the public keys and the rule in them are those of this stick. Another key there would be trusted by every PC from then on;
- finds the versions whose PCs do not know this stick's keys. For 0.1.6 to 0.1.10 it notes in `VERSION.json` that GitHub's first key has to sign along (`github_signs_for`). It stops when neither key reaches a version, unless `--leave-behind` names it;
- stops when this stick has signed other images under that version before, or when the project has signatures for others.

It writes `VERSION.json`. Take the stick out. The file goes into `release/signatures/` on `dev`, and the job is started again ("Re-run failed jobs", within 30 days). The job
puts the signatures next to the images, signs along with `TGOS_SIGNING_KEY` when the file asks for it, and judges the result as a PC of every version would. When the file asks for that key and GitHub does not have it, or has another one in its place, nothing gets the version's number.

A repair of 0.1.10 that comes before the first version with the new keys still ships the first ones. GitHub's job signs it by itself, as before, and `sign` says that there is nothing to do.

The program runs from the stick and not from a checkout, because whoever can push can change a checkout. A new program for the stick is copied there only after its change was reviewed.

## Before the first version with the new keys goes to all PCs: its way back

A bad version is taken back by the older content under a higher number ([D-304](decisions.md#d-304)). For the version that brings the new keys this is the only way ([D-362](decisions.md#d-362)). Its PCs refuse 0.1.10, by the daily update and by hand, because 0.1.10 is signed with the first keys only.
A PC that was installed with that version has no older one on its disk either. So its take-back is made and tested before `stable` moves. Below, BAD is the tag of the version with the new keys, for example `v0.9.0`, and NEW the next number, `0.9.1`:

```
git worktree add -b release/NEW ../take-back v0.1.10
cd ../take-back
git diff 9a60eceb^ 9a60eceb -- image tools tests lab/bazzite-switch-test.sh lab/helper-harness.sh \
  ':!image/README.md' ':!tests/test_update_source.py' ':!tests/test_edge_cases_lab.py' | git apply --3way --index
git checkout 9a60eceb -- data/update-source.json
git checkout 31a44ad1 -- tests/test_update_source.py
git checkout BAD -- .github/scripts .github/workflows/image.yml lab/github-scripts-test.sh tools/update-keys.py tests/test_update_keys.py release/update-keys.json release/tested-images.json \
  data/reference/{boot-files,deployments,kernel-modules,grub-allowlist,shim-allowlist}.json tests/fixtures/kernel
sed -i 's/^__version__ = .*/__version__ = "NEW"/' src/tgos/__init__.py
sed -i 's/^ARG TGOS_VERSION=.*/ARG TGOS_VERSION=NEW/' image/Containerfile
python3 -I tools/new-update-keys.py
```

This is 0.1.10 with a new number, the new public keys, and the part of [D-360](decisions.md#d-360) that knows a key for developer builds (`9a60eceb`). It **must** ship the new keys. With the first ones a PC would trust those again, which count as possibly copied, and `sign` refuses such a version.
The scripts that publish come from BAD, and so do their tests. `31a44ad1` on the branch `release/0.9.1` has the matching test file: that of D-360 with the later changes about these scripts, and without three tests that read what 0.1.10 does not have.
The commands were tried with keys made for the test ([record](../evidence/update-keys/README.md#a-way-back-from-the-version-with-the-new-keys-e-704)). With the real public keys they gave the source of 0.9.1, on the branch `release/0.9.1`; its images and its release run are still to come ([E-708](../evidence/update-keys/README.md#the-source-of-091-e-708)) **[UNTESTED]**.

Then, as for every version ([publishing](build-and-test.md#publishing-a-version)): the date floor when BAD has a newer base ([KI-09](known-issues.md), D-088), the boot files of NEW (with the versions and counts in `tests/test_boot_files.py`, as
`11b29435` did it for 0.1.10), a release run and its records. The version before it is BAD (one line in `lab/github/release.txt`), so the run also shows the way from BAD's system to that of NEW. Both images of NEW must not be dated before those of BAD: compare them now (`skopeo inspect --format '{{.Created}}'`), because on the day itself the job compares NEW with 0.1.10 only. Commit it all on the branch `release/NEW` and stop there: **no tag, no signature.** A signature is good forever.
One that lay ready on GitHub would let whoever has the login give every PC the older content, without the repairs made since, under a number that every PC takes.

The next ordinary version gets the number after NEW, so that NEW can still be published while that one is being tried. When it is `stable`, the branch can go. From then on two versions have the same keys, and `stable` can go back between them.

**On the day when BAD has to be withdrawn:**

1. So that nobody installs BAD anymore: put "(withdrawn)" into the name of its release on GitHub and a paragraph at the top of its text and of `release/notes-VERSION.md` that starts with `**Withdrawn.**` ([why this word](build-and-test.md#a-withdrawn-version)), mark the release of 0.1.10 as the latest one, and on `main` put the links, file names and checksums in the [README](../README.md) and the [guide](install-and-recovery.md) back to 0.1.10.
2. "Run workflow" on the tag BAD, with `version` set to `0.1.10` and `back_from` to the number of BAD, without which no run goes back ([D-488](decisions.md#d-488)). `stable` gives 0.1.10 again at once, so no other PC loads BAD. (One that has loaded it already starts it at its next restart, unless its owner runs `sudo rpm-ostree cleanup -p` before.) The run warns that PCs with BAD refuse 0.1.10. That is as expected: they stay on BAD until step 4. `tools/switch-from-bazzite.py` of BAD cannot load `stable` until then.
3. Push the tag of NEW from the prepared branch. GitHub builds it, compares it and waits for the signature: [sign it](#at-every-release-sign-it) with the working stick.
4. Go on as with every version, up to moving `stable` to NEW and to its release page. PCs with BAD and those with 0.1.10 or an earlier version take it with their next daily update.
5. **Before the next version gets its tag:** NEW's entries in `release/tested-images.json`, `data/reference/boot-files.json` and `data/reference/deployments.json` have to be on `dev` and `main`, too. Copy the entries, do not merge the branch: its code is older. Without them the job for the next version does not know NEW's keys, and stops because PCs with NEW would refuse it.

NEW has the update program of 0.1.10, which does not compare numbers ([D-304](decisions.md#d-304)): as with 0.1.10, whoever has the GitHub login can lead its PCs to an older version that is signed with their keys, and that is BAD. So the next ordinary version should follow soon.

Without the prepared branch the same steps begin with the commands above, and two builds and a release run come before the signature, some hours. A PC that still has the older version on its disk can go back sooner, with `ujust tgos-updates back`.

## The first key on GitHub stays

**Never delete, rename or replace the secret `TGOS_SIGNING_KEY`.** GitHub cannot give it back, and nobody can make it again. PCs with 0.1.6 to 0.1.10 accept the first two keys only, and this is the one that signs for them. No program and no workflow of this project can write or delete it
(`tests/test_update_keys.py` looks for that): `make` writes `TGOS_DEV_SIGNING_KEY` and nothing else. For the same reason, never delete or rename the repository, the account or the two packages, and never delete a version tag with its signature.

How much depends on that key gets less with each step:

| When the key is lost | What a PC with 0.1.6 to 0.1.10 can still do |
|---|---|
| before a build with the new keys is out | it gets no update anymore. (When the key is gone before `make`, the program stops, and needs an addition first. Nothing more is lost by waiting for it.) Its owner goes [back to stock Bazzite](install-and-recovery.md#71-going-back-to-stock-bazzite), and from there [to TGOS again](install-and-recovery.md#21-from-an-installed-bazzite-instead-of-the-iso) with the `tools/switch-from-bazzite.py` of a version with the new keys, once that is `stable`. Files in the home folder stay. Each half was shown in a VM (E-509, E-147), the whole way was not **[UNTESTED]** |
| after the first developer build with the new keys, which both keys sign | go there by [its own number](#the-developer-build-that-leads-across) and on to the tested versions: `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos-dev:gCOMMIT` (NVIDIA: `tgos-nvidia-dev`), restart, and when a tested version with the new keys is out `ujust tgos-updates`, restart. While `latest` is a build that both keys have signed, `ujust tgos-updates dev` does the same, from 0.1.7 on |
| after the first tested version with the new keys, which both keys sign, too | go there by its number, and on ([the way](install-and-recovery.md#6-updates)): `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:0.9.0` (NVIDIA: `tgos-nvidia:0.9.0`), restart, then the same with `stable`. A signature that is there stays good |
| never | nothing by hand: the daily update brings every version |

So the time in which a loss would leave those PCs only the long way ends with the first developer build that has the new keys, some hours after `make`. The second and third way were gone on a whole TGOS in a VM, with test keys and by the builds' own numbers ([E-706](../evidence/update-keys/README.md#new-keys-without-the-first-ones-e-706), VIRTUAL).

There is no date on which the key can go. Nobody can count the PCs that still run 0.1.10, because TGOS reports nothing. Whoever steals it can reach only those PCs, and the developer builds from before the change of keys.

Two steps make the loss less likely. The second also helps against theft. (A token that can push still lets a workflow read the key, as the [table above](#the-keys) says.)

- **A smaller token on the development PC, right after `make`.** `gh auth login` gives a token that can do everything the account can, also delete a secret. Take a fine-grained one for this repository instead, with *Contents*, *Workflows*,
  *Pull requests* and *Actions* to write, and nothing for *Secrets*, *Environments*, *Deployments* or *Administration*. (`make` needs the present one.) Then end the old one, because a copy of it stays good: <https://github.com/settings/applications>, "GitHub CLI", "Revoke". Not every version of `gh auth logout` does that.
- **Two-step login for the GitHub account, and its recovery codes on paper.** Whoever has the account can publish and delete; whoever loses it cannot publish anymore.

### The developer build that leads across

The first developer build with the new keys has to stay reachable. Until a tested version with the new keys is out, GitHub's job stops when the first key is missing or another one, and `latest` stays with the newest build that both keys have signed. After that it only warns, and `latest` goes on.
Every developer build also keeps the name `:gCOMMIT`, with the first seven characters of its commit. So the one that leads across is there for good:

```
sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos-dev:gCOMMIT
```

(NVIDIA: `tgos-nvidia-dev`.) The first one is **`g9a53e15`** of 2026-12-29. Both keys have signed it, in both editions ([E-709](../evidence/update-keys/README.md#the-first-developer-build-with-the-new-keys-e-709)). Never delete that build or its signatures.

## Once a year: check

`python3 -I "/run/media/$USER/STICK/TGOS-update-keys/update-keys.py" check` on each stick, with its paper. (The folder of the stick and "Open Terminal Here" do as well, as for [`sign`](#at-every-release-sign-it).) It also says whether these are the keys that the project has. **When it says that the project has other keys, throw nothing away.** The stick may come from a `make` that was stopped, or from before a change of keys. But whoever has the GitHub login can also change what the project has. Find out first which it is.

On a stick that was made with `--one-stick`, or from such a file, `check` then asks for the file as well: download it from the cloud drive at that moment, in a private window of the browser and once without the phone, to see that the way in for an emergency works. A download from before does not
count, because it says nothing about the cloud drive today. If you can, type the passphrase from the paper that lies in the other house. When the file is good, the stick notes the day.

- **The working stick fails:** make a new one from the safe copy ([below](#a-new-stick-from-a-copy-that-is-left)).
- **The safe copy fails:** if the PC still has a download of the file that `check --keys FILE` on the working stick finds good, upload that one again. Else the keys have only one copy left, and `check` says so after `skip`. [Double the working stick](#a-new-stick-from-a-copy-that-is-left) the same day, and then do
  what the [table](#when-something-goes-wrong) says for a lost safe copy.

## A new stick from a copy that is left

For a stick that is lost or broken, and for a second stick when there was only one. The copy that is left can be a stick (its folder `TGOS-update-keys`) or the file, downloaded from the cloud drive:

```
python3 -I tools/update-keys.py copy --keys "$HOME/Downloads/TGOS-safe-copy-XXXXXX.zip"
```

Take the program from a commit that was reviewed, as for `make`, or from another good stick. There is none in the file, on purpose: whoever gets into the cloud drive could change it. A program that lies in the file is not from this project.

| From | To | What the new stick has |
|---|---|---|
| the safe copy | `working` (the program asks) | `main` only, so the spare does not go to every release. It has a **new** passphrase: tear up the paper "working" with the earlier day and time |
| the safe copy | `safe` | every key, with the passphrase of the safe copy. Only this one can sign with `spare` |
| the working stick | a second working stick | the same key with the same passphrase. **No spare,** so it does not replace the safe copy |

The program has the new stick plugged in again and reads it back. The copy that it was made from is only read. When it stops half way, it deletes what it was writing, or says which folder on the **new** stick has to be deleted.
**If you are not sure which of two sticks is the new one, delete nothing yet:** take both out, plug one in, and run `check` from it. The good one says "The working stick can be read. Each of its keys opens and signs", or "The safe stick ..." when the copy was made from that one. When the project has other keys, it says so and asks before it goes on, because a copy does no harm. `sign` does not take the file itself.
The list of what the lost stick has signed is not on the new one. So `sign` also looks at the signatures that the project has, and stops when they are for other images of the same version.

A stick that was made from the file does not know the file byte for byte, unless the program ran from the stick that was made with it. `check` then compares the keys in the file with those on the stick instead, and stops when they are others.

## When something goes wrong

| What | What to do |
|---|---|
| The working stick is lost or broken, and its paper is safe | Make a [new working stick from the safe copy](#a-new-stick-from-a-copy-that-is-left) and sign with that. New keys are not needed: nobody opens the lost stick without the paper |
| The stick is good, and its paper "working" is lost | With a safe stick, or with a second USB stick: a [new working stick](#a-new-stick-from-a-copy-that-is-left). With one stick only: download the file, and run `python3 -I tools/update-keys.py check --keys FILE` with the paper "safe". When the file is good, delete the folder `TGOS-update-keys` on the stick (Shift and Delete), and run `copy --keys FILE` onto the same stick. Start both from the project's folder, not from the stick |
| The working stick **and** its passphrase may be in other hands | Sign the next version with the safe stick (from the file: with a new stick made of it, and there the answer is `safe`, because a `working` one has no spare), `--with spare`, and ship new keys in it ([KI-400](known-issues.md)). Tell people on `ujust tgos-updates hold` to end it, and nobody should go back past that version ([D-177](decisions.md#d-177)) |
| The safe stick is lost, or the file is gone from the cloud drive | First [double the working stick](#a-new-stick-from-a-copy-that-is-left), because it is the only copy now. It still signs, but there is no spare anymore, so new keys should come with one of the next versions. The program cannot do that yet ([KI-400](known-issues.md)) |
| Somebody else was in the cloud drive's account, and the passphrase "safe" was never online | No PC is at risk now. Change the way into the account, and run `check` on the working stick, which compares the file. The thief may have a copy for good, so the next change of keys should not wait for years |
| The safe copy **and** its passphrase may be in other hands | The gravest case: the thief has `main` and `spare`. Close the GitHub account first, because without it they can hand nothing out. Then ship new keys at once, in a version signed with `main` ([KI-400](known-issues.md)) |
| Both copies are lost, and the printed page too | No PC with the new keys gets a tested version anymore. That is why there are two copies in two places, and papers in two places. While no version and no developer build has these keys, [make new ones](#once-make-the-keys). Once a developer build has them, do not run `make`, and leave `TGOS_DEV_SIGNING_KEY` as it is: it is the last key that PCs on such a build take. The way on is a new `main` and a new `spare` with the same developer key. The program cannot do that yet ([KI-400](known-issues.md)) |
| `TGOS_SIGNING_KEY` on GitHub is gone, or somebody has replaced it | The job for developer builds says so. Until a tested version with the new keys is out it stops, so that `latest` stays a build that every PC takes; later it only warns. A version that needs the key does not get its number. Change nothing more. When nobody can bring it back, sign the version again with `--leave-behind 0.1.6 0.1.7 0.1.8 0.1.9 0.1.10`: PCs with the new keys go on as before. The job that moves `stable` reads the same list. It goes past PCs that are named there, with a warning, and stops for all others. The way by hand for the others ([above](#the-first-key-on-github-stays)) goes to the top of the release page and of the guide |
| `TGOS_DEV_SIGNING_KEY` is missing on GitHub, or signs nothing, or is another key | Only the developer builds stand still: their job stops before `latest` moves. Tested versions are signed by hand and do not need it. While no version and no developer build with the new keys is out, [make them again](#once-make-the-keys). Later, a new developer key comes with one of the next versions, as for a stolen one. The program cannot do that yet ([KI-400](known-issues.md)) |
| The GitHub account is lost or closed | No PC gets an update, whatever key signs it: all of them ask `ghcr.io/mattgrass2001-bit`. They go on working, and can go back to Bazzite ([how](install-and-recovery.md#71-going-back-to-stock-bazzite)). GitHub's support and the recovery codes are the way back |
| The developer key is stolen (a GitHub login or token) | First cut the thief off: revoke every token, session and key of the account, look at collaborators, branches, tags and workflow runs. Then a new developer key in the next version. Tested versions were never at risk. PCs on a developer build refuse the first build with another developer key, and get nothing more until their owners run `ujust tgos-updates`, restart, and run `ujust tgos-updates dev`. So the addition that this needs ([KI-400](known-issues.md)) has to give that build a signature that they know, too: `main`, by hand |
| A signature on a wrong image | It cannot be taken back. The image must not get the name `stable`: publish a higher version |

New keys always come the same way: the version that ships them is signed with a key that the version before knows, and an old key that is neither lost nor stolen signs along ([D-177](decisions.md#d-177)).
How PCs take such a change was tried on a whole TGOS (E-412, E-702; VIRTUAL). **`update-keys.py` can do only this first change so far.** The next one needs an addition to it first: it
must take the keys from a stick, and sign a version that ships the keys of another pair ([KI-400](known-issues.md)). The `.key` files are ordinary encrypted PKCS #8, so `openssl` can use them too; it needs the passphrase in capital letters and without the dashes.

## What this does not solve

- **PCs with 0.1.6 to 0.1.10 trust the first two keys until they have the next version.** Both must count as possibly copied: they were on a PC in everyday use, and one can be read on GitHub by whoever can push.
- While the working stick is plugged in and opened, a program with the same account could read the key. That is minutes for each release instead of always. Signing on a live system without a network would close it; the
  digests can then not be compared with the registry.
- **New installations.** The installer on the release page, `tools/switch-from-bazzite.py` and the guides can be replaced by whoever has the GitHub login. The checksums and the signed record of the installer are made with the same login.
- When the release run ran on GitHub's machines, both numbers that are compared come from the same login ([above](#at-every-release-sign-it)).
- The signature says that the maintainer signed this image after its release test. It does not say that its source is good. Whoever gets a bad change through review gets it signed.
- The developer key is as easy to take as before. PCs on developer builds are as exposed as before.
