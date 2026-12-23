# A version that updates skip is not downloaded any more (E-606, D-305, KI-351)

2026-12-23, for the version after 0.1.10.

## Why

TGOS skips a version that failed on this PC ([D-036](../../../docs/decisions.md#d-036)), that a person left (D-085), or that is older than the running one ([D-304](../../../docs/decisions.md#d-304)). It did so after the fact: the daily update loaded the version, and TGOS removed it again. That went on every day for as long as the address named that version, and had two costs.

- **The work, and often the download.** The version is unpacked anew each day. While it is still the PC's other version, its layers are there. Once it is not, for example after a package was installed and the PC restarted, they come from the network each day, because `rpm-ostree cleanup` also removes the layers of images that nothing uses (`container_prune`, read in rpm-ostree 2026.3). Between 0.1.7 and 0.1.8 those are 3.11 GB, between 0.1.8 and 0.1.9 0.27 GB ([sizes](layers.txt), [how](layers.py)).
- **What a person had loaded.** A package or a kernel parameter that waits for the next start is replaced by the update, and does not come back when the update is removed ([KI-92](../../../docs/known-issues.md)). The journal could only name it.

A gap stayed as well: when the PC was shut down in the middle of such an update, an older version could start ([D-304](../older-update/README.md#what-stays)).

## What was done

- The base's updater, `uupd`, takes the names of its tools from the environment (`UUPD_BOOTC_BINARY`, `UUPD_RPMOSTREE_BINARY`; read in the source of 1.5.10, and the image build asks the program itself). The drop-ins of both updaters name two small programs, `tgos-ask-first-bootc` and `tgos-ask-first-rpm-ostree`.
- Right before an upgrade they run `tgos-failed-updates offered`. It asks the registry with `skopeo inspect` which version the address names now. That is one manifest and one configuration, and took 0.8 s against GitHub's registry.
- If TGOS would have to remove that version again, the upgrade ends there. `uupd` goes on with its other work, the journal says which version was left out and why, and what was loaded for the next start stays.
- Every other call goes to the real tool unchanged. So does an upgrade when the question has no answer, for whatever reason. What an update loads is still looked at afterwards, as before.

The registry's answer is not checked against a signature here. It can only make the PC leave an update out, and whoever answers in the registry's place can withhold updates in any case.

## Seen

| What | Level | How |
|---|---|---|
| Which versions are left out and which are not; what a person loaded stays; no answer, a wrong answer, another answer a moment later; which addresses are asked; the two programs with stand-ins for their tools: arguments, exit codes, descriptor 3, every other call | UNIT, 65 tests. All 51 planted faults are noticed | `tests/test_ask_first.py` |
| `skopeo` of the base against GitHub's registry: digest and version of 0.1.9 as published | the program of the base, in a container | [sizes](layers.txt) |
| `uupd` 1.5.10 of the base takes both names from the environment | the program of the base, in a container | `uupd config-dump`, also in every image build (`image/build/build.sh`) |
| @@SEEN606@@ |

**[UNTESTED]** on a PC, and with GitHub's registry on a whole system.

## What stays

- The question and the update are two requests. When the registry names another version in between, the update loads it, and TGOS removes it afterwards.
- A person who runs `sudo bootc upgrade` or `sudo rpm-ostree upgrade` is not asked anything and gets the version, as before.
- On a PC with added packages an update that is left out does not bring newer versions of those packages either. Before, they went with the removed update.
- `ujust update` does not show that a version was left out; the journal and the page Updates do.
