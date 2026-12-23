# The keys that sign TGOS's updates

Every PC with TGOS takes an update only with a signature of a key that its running version names. This page says which keys there are, where
they are, how a version is signed, and what to do when a key is lost or stolen. The reasons are in [D-360](decisions.md#d-360), the risk in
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

Which PCs a thief could give a false update. With a key alone they still need a way to hand it out, as a rule the right to publish under the project's address:

| Stolen | Today | After all steps of this page, for PCs with the version after 0.1.10 |
|---|---|---|
| a login of the GitHub account, or a token that can push | every PC: a workflow can read the main key, and the same login can publish | only PCs that chose the developer builds |
| the files on the development PC | every PC: both keys are there | none |
| the working stick without its passphrase | (there is none) | none |
| the working stick with its passphrase, and the GitHub login | (there is none) | every PC, until a version signed with `spare` replaces the key |

## Once: make the keys

About ten minutes. It needs two USB sticks (the files on them stay), paper, and a PC with TGOS. Nothing is deleted.

```
python3 -I tools/update-keys.py make
```

The program finds the present two keys in their folder, whatever the files are called, and stops if one is missing. It makes `main`, `spare` and
`developer`. It shows a passphrase for each stick, once, and asks for it again from the paper. It writes each stick, waits until the stick was taken out
and plugged in again, reads every key back, opens it with the typed passphrase, and lets it sign. Only when both sticks are good does it
send the developer key to GitHub, and it writes `update-keys.json`. That file has only public halves, and a proof for each: a text that the private half has signed.

Afterwards:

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

The first 12 characters of each digest are enough. They come from the release run's own record, not from GitHub, where a stolen login could change them. Before it asks for the
passphrase, the program

- compares them with the list at the version's tag;
- reads both images from the registry and checks their version;
- checks that the public keys and the rule in them are those of this stick. Another key there would be trusted by every PC from then on;
- stops when PCs with an earlier version would refuse the signatures, unless `--leave-behind` names those versions;
- stops when this stick has signed other images under that version before.

It writes `VERSION.json`. Take the stick out. The file goes into `release/signatures/` on `dev`, and the job is started again ("Re-run failed jobs", within 30 days). The job
puts the signatures next to the images and judges them as a PC of every version would.

The program runs from the stick and not from a checkout, because whoever can push can change a checkout. A new program for the stick is copied there only after its change was reviewed.

## Once, when 0.1.10 is on `stable`: take the old key off GitHub and off the PC

```
python3 -I /run/media/$USER/STICK/TGOS-update-keys/update-keys.py finish
```

It stops unless PCs get 0.1.10 or later and the developer builds have their own key. Then it checks both sticks with their passphrases, and only after that deletes the
secret `TGOS_SIGNING_KEY`. **GitHub cannot give a key back.** The last step is by hand: delete the folder with the old keys on the PC, and every other copy (bin, backup, cloud folder).

From then on a PC that runs a developer build from before the change gets no more of them. It goes to the tested version first (`ujust tgos-updates`), and back.

Do these two as well. They close the way by which a key was most likely to leave:

- **A smaller token on the development PC.** `gh auth login` gives a token that can do everything the account can. Take a fine-grained one for this repository instead, with *Contents*, *Workflows*,
  *Pull requests* and *Actions* to write, and nothing for *Secrets*, *Environments*, *Deployments* or *Administration*. (`make` and `finish` need the present one.)
- **The recovery codes of the GitHub account on paper.** Whoever has the account can publish; whoever loses it cannot.

## Once a year: check

`python3 -I …/update-keys.py check` on each stick, with its paper. A stick that fails is replaced at once: copy the folder of the good one to a new stick. It keeps that one's passphrase.

## When something goes wrong

| What | What to do |
|---|---|
| The working stick is lost or broken, and its paper is safe | Sign with the safe stick, and copy its whole folder to a new stick, which then has the same passphrase. New keys are not needed: nobody opens the lost stick without the paper |
| The working stick **and** its passphrase may be in other hands | Sign the next version with the safe stick, `--with spare --with first-spare`, and ship new keys in it. Tell people on `ujust tgos-updates hold` to end it, and nobody should go back past that version ([D-177](decisions.md#d-177)) |
| The safe stick is lost | The working stick still signs, but there is no spare any more. Make new keys and ship them with the next version |
| Both are lost, and the printed page too | No PC gets an update any more. That is why there are two sticks, two papers and a page |
| The developer key is stolen (a GitHub login or token) | First cut the thief off: revoke every token, session and key of the account, look at collaborators, branches, tags and workflow runs. Then a new developer key in the next version. Tested versions were never at risk |
| A signature on a wrong image | It cannot be taken back. The image must not get the name `stable`: publish a higher version |

New keys always come the same way: the version that ships them is signed with a key that the version before knows, and an old key that is neither lost nor stolen signs along ([D-177](decisions.md#d-177)).
How PCs take such a change was tried on a whole TGOS (E-412, E-702; VIRTUAL). **`update-keys.py` can do only the first change so far**, from the keys of 0.1.6 to 0.1.10 to new ones. The next one needs an addition to it first: it
must take the keys from a stick, and sign a version that ships the keys of another pair ([KI-400](known-issues.md)). The `.key` files are ordinary encrypted PKCS #8, so `openssl` can use them too.

## What this does not solve

- **PCs with 0.1.6 to 0.1.10 trust the first two keys until they have the next version.** Both must count as possibly copied: they were on a PC in everyday use, and one was readable on GitHub.
- While the working stick is plugged in and opened, a program with the same account could read the key. That is minutes for each release instead of always. Signing on a live system without a network would close it; the
  digests can then not be compared with the registry.
- The signature says that the maintainer signed this image after its release test. It does not say that its source is good. Whoever gets a bad change through review gets it signed.
- Both builds that are compared run at GitHub when the release run runs there. A lab run on a PC of our own compares two builds from different places.
- The developer key is as easy to take as before. PCs on developer builds are as exposed as before.
