# The keys that sign TGOS's updates

Every PC with TGOS takes an update only with a signature of a key that its running version names. This page says which keys there are, where
they are, how a version is signed, and what to do when a key is lost or stolen. The reasons are in [D-360](decisions.md#d-360) and [D-361](decisions.md#d-361), the risk in
the [threat model, R8](threat-model.md#r8--compromised-signing-key--open-by-nature).

**State on 2026-12-23:** the tools are ready and tried with test keys (UNIT, VIRTUAL). The new keys do not exist yet, so everything is still as before: the
first two keys are on the development PC, and the main one is a secret on GitHub ([KI-13, KI-14](known-issues.md#security-residual-risks)).
Every step below that uses a real key is **[UNTESTED]**.

## The keys

| Key | Signs | Accepted by | Where it belongs |
|---|---|---|---|
| `main` | every tested version | PCs with the version after 0.1.10 and later | working stick, safe stick |
| `spare` | nothing, until `main` is lost or stolen | the same PCs | safe stick only |
| `first-main` | every tested version too, for the PCs that know no other key | PCs with 0.1.6 to 0.1.10 | working stick, safe stick; on GitHub until `finish` |
| `first-spare` | nothing | PCs with 0.1.6 to 0.1.10 | safe stick only |
| `developer` | the developer builds | PCs with the version after 0.1.10 and later, and only for `tgos-dev` and `tgos-nvidia-dev` | GitHub (secret `TGOS_DEV_SIGNING_KEY`) |

Who has only one USB stick keeps the safe copy as a closed file instead ([below](#with-one-usb-stick)). Where this page says "safe stick", that file is meant too.

Which PCs with TGOS on them a thief could give a false update. With a key alone they still need a way to hand it out, as a rule the right to publish under the project's address:

| Stolen | Today | After all steps of this page, for PCs with the version after 0.1.10 |
|---|---|---|
| a login of the GitHub account, or a token that can push | every PC: a workflow can read the main key, and the same login can publish | only PCs that chose the developer builds |
| the files on the development PC | every PC: both keys are there | only PCs that chose the developer builds: the token for GitHub is there |
| the working stick or the safe copy without its passphrase | (there is none) | none |
| the working stick with its passphrase, and the GitHub login | (there is none) | every PC, until a version signed with `spare` replaces the key |

**New installations are another matter.** With the GitHub login a thief can also replace the installer, `tools/switch-from-bazzite.py` or this guide. A PC that is installed from those trusts the thief's keys from its first start. No signing key
can stop that ([below](#what-this-does-not-solve)).

## Once: make the keys

About ten minutes. It needs two USB sticks (the files on them stay), paper, and a PC with TGOS. A USB hard disk, or a memory card in a USB reader, counts as a stick; for one stick there is [another way](#with-one-usb-stick). Nothing is deleted. Take the program from the commit that was reviewed, not from a checkout that has moved on: `git log -1` has to name it.

```
python3 -I tools/update-keys.py make
```

The desktop does not open a stick by itself: click it in the file manager, or "Mount and Open" in the message that appears.

**The present keys** are in the folder where they were made. The program asks for it, only reads there, and stops if one of the two is missing. What the files are called does not matter. If the folder is on a drive that is not open yet, open it in
the file manager first. Copies made for this step are deleted as soon as `make` is done.

The program makes `main`, `spare` and `developer`. It shows a passphrase for each stick, once, and asks for it again from the paper. It writes each stick, waits until the stick was taken out
and plugged in again, reads every key back, opens it with the typed passphrase, and lets it sign. Two partitions of one stick do not count as two sticks. Only when both sticks are good does it
write `update-keys.json` and send the developer key to GitHub. That file has only public halves, and a proof for each: a text that the private half has signed.

**When `make` stops half way,** nothing is lost: the present keys are as they were. The new ones are worth nothing. Delete the folder `TGOS-update-keys` on the stick that the program names, tear up the papers, and start again.

### With one USB stick

```
python3 -I tools/update-keys.py make --one-stick
```

The stick becomes the working stick. The safe copy becomes one file, `TGOS-safe-copy.zip`, in the folder for downloads. Every key in it is closed with the passphrase "safe".

1. Put the file in a place that is neither this PC nor GitHub: a cloud drive that you use already (upload it in the browser), or a phone. Two-step login should be on for that account.
2. The program then deletes the PC's own copy and asks for the file again. Download it from its place and give it to the program, which opens it with the passphrase from the paper and lets every key sign. Only what came back counts.
3. The rest is as with two sticks. When a `make --one-stick` stops half way, delete the uploaded file too.

**Never keep the passphrase "safe" where the file is, or anywhere online:** no photo of the paper, no note on the phone, no password manager that is synced. The file and that passphrase together are all four keys. Write it on two papers, and keep one of
them in another house than the stick: after a fire the file is worth nothing without it.

What this gives up, compared with a second stick:

- The file is not offline. Whoever gets into the account can copy it, and nobody would notice. From then on only the passphrase protects it. It is chosen at random with 100 bits, which is out of reach of guessing, but it cannot be changed for a copy that is already gone.
- When the account is lost or closed, or the file is deleted there, the safe copy is lost without a sign. So the yearly check matters more.

**A second stick later** needs no new keys: download the file, unpack it onto the new stick (the folder `TGOS-update-keys`), and try that with `check --keys FOLDER` and the paper "safe". It is then a safe stick. Delete the file from its place after that.

### Afterwards

- The working stick stays at hand, not in the PC. The safe stick and its paper go to two other places. `to-print.txt` on the safe stick is the same keys
  for paper, in case the stick fails; it is worth nothing without the passphrase.
- The project puts `update-keys.json` into `release/` and runs `tools/new-update-keys.py` on a commit whose version is not published yet. It writes the
  public keys into the image, `data/update-source.json` and `tools/switch-from-bazzite.py`, and refuses a key without a good proof.
- **From that commit until its version is published,** a PC on developer builds cannot go back to the tested versions with `ujust tgos-updates`: `stable` has no signature that it accepts.
  It can start the previous version from the boot menu. For the same time `tools/switch-from-bazzite.py` of that commit cannot load `stable`.

## At every release: sign it

The order: the release test records both digests, the tag is pushed, GitHub builds the images again, compares them and uploads them without a signature. The job
`sign and publish` then stops and says that the version is not signed yet. Now plug in the working stick:

```
python3 -I /run/media/$USER/STICK/TGOS-update-keys/update-keys.py sign VERSION DIGEST-OF-TGOS DIGEST-OF-TGOS-NVIDIA
```

Both digests are needed whole, all 64 characters. A part of one can be forged: another image with the same first 12 characters is found in hours. They stand at the end of the log of the release run, in the lines
`tgos=sha256:...` and `tgos-nvidia=sha256:...` below "6. the digests for GitHub".

**Take them from the PC that ran the release run, noted there before anything was pushed.** Then a stolen GitHub login cannot change what is signed. When the release run ran on GitHub's machines, there is no such second source: its record comes from the
same login as the list. The signature then protects against a thief who has a key or who comes later, not against one who had the login during that run.

Before it asks for the passphrase, the program

- compares both with the list at the version's tag, and shows them whole;
- reads both images from the registry and checks their version;
- checks that the public keys and the rule in them are those of this stick. Another key there would be trusted by every PC from then on. (A repair of 0.1.10 that comes before the first version with new keys still has the first keys; it takes that too, and never after such a version;)
- stops when PCs with an earlier version would refuse the signatures, unless `--leave-behind` names those versions;
- stops when this stick has signed other images under that version before.

It writes `VERSION.json`. Take the stick out. The file goes into `release/signatures/` on `dev`, and the job is started again ("Re-run failed jobs", within 30 days). The job
puts the signatures next to the images and judges them as a PC of every version would.

The program runs from the stick and not from a checkout, because whoever can push can change a checkout. A new program for the stick is copied there only after its change was reviewed.

## Once, when 0.1.10 is on `stable`: take the old key off GitHub and off the PC

```
python3 -I /run/media/$USER/STICK/TGOS-update-keys/update-keys.py finish
```

It stops unless PCs get 0.1.10 or later and the newest developer builds have the new keys. Then it checks both sticks with their passphrases (a safe copy that is a file is downloaded for it and given to the program), and only after that deletes the
secret `TGOS_SIGNING_KEY`. **GitHub cannot give a key back.** The last step is by hand: delete the folder with the old keys on the PC, and every other copy (another system on the same PC, the bin, a backup, a cloud folder).

From then on a PC that runs a developer build from before the change, or 0.1.10 or an earlier version, cannot take a developer build: it does not know their key. It can follow the tested versions (`ujust tgos-updates`), and it can go to the developer
builds again when it runs the version after 0.1.10. A test that starts from an old installer and takes today's developer build (case 9.12) has to run before `finish`.

Do these two as well. They close the way by which a key was most likely to leave:

- **A smaller token on the development PC.** `gh auth login` gives a token that can do everything the account can. Take a fine-grained one for this repository instead, with *Contents*, *Workflows*,
  *Pull requests* and *Actions* to write, and nothing for *Secrets*, *Environments*, *Deployments* or *Administration*. (`make` and `finish` need the present one.) Then end the old one, because a copy of it stays good: <https://github.com/settings/applications>, "GitHub CLI", "Revoke". Not every version of `gh auth logout` does that.
- **The recovery codes of the GitHub account on paper.** Whoever has the account can publish; whoever loses it cannot.

## Once a year: check

`python3 -I …/update-keys.py check` on each stick, with its paper. For the file: download it from its place, run `check --keys TGOS-safe-copy.zip` from the working stick, and delete the download. `check` also says whether these are the keys that the project has.

- **The working stick fails:** copy the folder of the safe stick to a new one, or unpack the file onto it. It then has the safe stick's passphrase, and the spare is on it too. The file has no program in it, because whoever gets into its place could change it: take the
  program from a commit that was reviewed, and name the folder with `--keys`.
- **The safe stick or the file fails:** a copy of the working stick does **not** replace it, because the spare is not on that. Type the printed page into files again, or do what the table says for a lost safe stick.

## When something goes wrong

| What | What to do |
|---|---|
| The working stick is lost or broken, and its paper is safe | Sign with the safe stick, and copy its whole folder to a new stick, which then has the same passphrase (`finish` and `check` accept that). New keys are not needed: nobody opens the lost stick without the paper |
| The working stick **and** its passphrase may be in other hands | Sign the next version with the safe stick, `--with spare --with first-spare`, and ship new keys in it. Tell people on `ujust tgos-updates hold` to end it, and nobody should go back past that version ([D-177](decisions.md#d-177)) |
| The safe stick is lost | The working stick still signs, but there is no spare any more. Make new keys and ship them with the next version |
| Both are lost, and the printed page too | No PC gets an update any more. That is why there are two sticks, two papers and a page |
| The developer key is stolen (a GitHub login or token) | First cut the thief off: revoke every token, session and key of the account, look at collaborators, branches, tags and workflow runs. Then a new developer key in the next version. Tested versions were never at risk |
| A signature on a wrong image | It cannot be taken back. The image must not get the name `stable`: publish a higher version |

New keys always come the same way: the version that ships them is signed with a key that the version before knows, and an old key that is neither lost nor stolen signs along ([D-177](decisions.md#d-177)).
How PCs take such a change was tried on a whole TGOS (E-412, E-702; VIRTUAL). **`update-keys.py` can do only the first change so far**, from the keys of 0.1.6 to 0.1.10 to new ones. The next one needs an addition to it first: it
must take the keys from a stick, and sign a version that ships the keys of another pair ([KI-400](known-issues.md)). The `.key` files are ordinary encrypted PKCS #8, so `openssl` can use them too; it needs the passphrase in capital letters and without the dashes.

## What this does not solve

- **PCs with 0.1.6 to 0.1.10 trust the first two keys until they have the next version.** Both must count as possibly copied: they were on a PC in everyday use, and one was readable on GitHub.
- While the working stick is plugged in and opened, a program with the same account could read the key. That is minutes for each release instead of always. Signing on a live system without a network would close it; the
  digests can then not be compared with the registry.
- **New installations.** The installer on the release page, `tools/switch-from-bazzite.py` and the guides can be replaced by whoever has the GitHub login. The checksums and the signed record of the installer are made with the same login.
- When the release run ran on GitHub's machines, both numbers that are compared come from the same login ([above](#at-every-release-sign-it)).
- The signature says that the maintainer signed this image after its release test. It does not say that its source is good. Whoever gets a bad change through review gets it signed.
- The developer key is as easy to take as before. PCs on developer builds are as exposed as before.
