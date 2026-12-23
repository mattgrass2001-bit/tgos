# Whole-PC tests of 2026-12-23

Raw output of cases of `lab/edge-cases.py`. All of it is **VIRTUAL**: each case ran in a VM with Secure Boot, a virtual TPM and an IOMMU, in the lab's container on the development PC. Nothing here was seen on
real hardware, and the Wi-Fi cards of the network case are simulated by the kernel (`mac80211_hwsim`).

| Folder | What ran | Case | Result |
|---|---|---|---|
| `this-build/` | a developer build of 0.1.10 (`sha256:340d9c2a1ce0...`) with changes that were not on `dev` yet, among them D-304 and D-305 | `an-older-version-does-not-come-by-itself` | PASS, 17 of 17 checks |
| `this-build-2/` | the same with the repaired limits of D-306 (`sha256:bd3eba61f55c...`) | `the-networks-services-keep-only-what-they-use`, as of commit `ee57dd7d` | PASS, 31 of 31 checks |
| `0.1.9/` | the published 0.1.9 (`sha256:739541a962cb...`), for comparison | the same case, as of commit `d0baed9f` | FAIL, 27 checks passed and 4 failed. Expected: the 4 ask for the limits, which 0.1.9 does not have |

Before that, the network case ran in its first form, with the limits as they were first written (commit `5b6faaaf`):

| Folder | What ran | Result |
|---|---|---|
| `first-round/this-build/` | the build of `this-build/` | FAIL, 26 checks passed and 4 failed |
| `first-round/0.1.9/` | the published 0.1.9 | FAIL, 22 checks passed and 8 failed |

- Between the rounds the limits were made tighter and the case was corrected. **Four failures of the first round, on the build with the limits, were the case's own:** SELinux refuses that `wpa_supplicant` saves its own list. It does so on 0.1.9 too, so the case now expects it and no longer counts
  that refusal. The test program for `avahi-daemon` lay where the service does not see it. `wpa_cli` was asked before the card had joined (`SCANNING`), on both versions.
- **One failure on 0.1.9 did not come again:** in the first round "another computer finds the PC by its name" got an answer without an IPv4 address; in the repeat it passed. The case of `ee57dd7d` waits for that address; the
  repeat on 0.1.9 did not have this change yet.
- **What a PASS of the network case does not show:** a program that runs as one of the two services may still ask systemd to start a program for it ("ask systemd to start a program: yes", in `this-build-2/` and in `0.1.9/`;
  the first round did not try it). The case counts that as allowed. The test program has no SELinux domain of the service, so whether SELinux stops the real service there was not tried here.
- `prepare.txt` in each folder is the start of the same run: which image it was, and that it was healthy before the case began.
- D-304, D-305 and D-306 are decision records of changes that are not merged yet, so `docs/decisions.md` does not have them on this branch.
- The commits that the first lines name (`7cdd75a5`, `40ed8a4d`, `6c656381`, `4bff8f8b`) are not in this repository.

## Repairs of the lab scripts

`lab-repairs.patch` holds what these runs needed in `lab/pc-day.sh` and `lab/host-container.sh`. It is for commit `3392658f` of the branch `wip/pc-tests-1223` and has no context lines: `git apply --unidiff-zero pc-day/lab-repairs.patch`.
The choice of cases of that day is left out. The watcher was tried by hand on a throwaway container, without a log, so that is reported, not recorded.

- **The watcher** (`pc-day.sh`): it also hears the desktop say that input has begun again, because on a PC whose screen never goes off and never locks nothing else shows that somebody is back. However it ends, the lab ends with it, and an
  error of podman no longer counts as "the lab is gone".
- **Results** (`pc-day.sh`): a lab that was stopped gives "No result" instead of a failed case; `keep` saves everything that the run wrote, with its log; nothing starts while `evidence/` holds an earlier run's changes. In `host-container.sh`, git
  works in the lab from a worktree too, so a result can name its commit.
- **Labs side by side** (`pc-day.sh`): name and memory can be set, and a command acts only on the lab of its own checkout. On btrfs the VMs' folders are made without copy on write (a disk had 163,000 pieces), and an existing VM is moved aside.
- **Left:** `tools/capped.sh` counts only the lab with the name `tgos-lab`, so the memory limit for all work together is not kept when two run. A lab that starts while another one holds loop devices can be refused those numbers
  later, when they are free again.
