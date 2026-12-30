# Recipe: the RADV half of SteamOS's sparse binding repair, on Mesa 26.3.3 with OGC's patches

Nothing here ran on an AMD card. READ means seen in source, RAN means executed here.

The diffs are under the license of the files that they change, not under this repository's Apache-2.0 ([D-098](../../../../../docs/decisions.md#d-098)).

In the logs and commands the machine's folders are replaced by the words `WORK`, `OUT`, `MESA`, `SERIES` and `CONFIG`. Nothing else in the logs is changed.

## Sources (public)

| What | Where | Id |
|---|---|---|
| Mesa | `https://gitlab.freedesktop.org/mesa/mesa`, tag `mesa-26.3.3` | commit `fdf425f62482414d8de33b623f2519819b5cb6a0` |
| Three patches | `https://github.com/OpenGamingCollective/mesa`, tag `26.3.3` | commit `0a865f58fb6a3deb2f272bfd9aa5ebdf47324f0d` |
| Series | `https://github.com/evlaV/mesa` (a public mirror of Valve's Mesa, not an official Valve address), tag `steamos-26.05.24` | commit `317215f4709c85035a9823a6252b619b79baf043` |

## Base

- The base is Mesa 26.3.3 plus three patches of the Mesa package that Bazzite uses: `limiter.patch`, `radv-defaults.patch`, `vram-overcommit.patch`, in this
  order. They apply with offsets only. The result has the tree `d47f5db75523206068eea1625da4c21385e481d6`.
- Why this base (READ, by git): terrapkg/packages, branch `f45` at 19be5dc8e8b99e6bf3869e69cbaadbc9bbf71271 (2026-12-30), `anda/lib/mesa/mesa.spec`:
  version 26.3.3, release 1, epoch 1. Patch30 to Patch32 are the three OGC patches from that tag.
  Patch10 (`0002-Revert-mesa-don-t-advertise-APIs-that-are-not-built.patch`) concerns the GL APIs, not RADV, and is not in this base.
  This is the packaging source. Which package a given Bazzite image contains was not checked.

## Commits, in order

All come from the SteamOS tag `steamos-26.05.24`. "conflict" means that `git cherry-pick` stopped. The last column says which section of
[conflict-resolutions.diff](conflict-resolutions.diff) belongs to the commit.

| No. | SteamOS commit | Result | What changed in the port | Section |
|---|---|---|---|---|
| 1 | eced31deec8 | conflict | kept `syncobj_points` (already in 26.3.3) and OGC's `AMDGPU_GEM_OP_SET_PRIORITY` | A |
| 2 | 606f934e96e | clean | | |
| 3 | 7a2204c5496 | conflict | context only | A |
| 4 | 9c30b88c81e | conflict | rename applied to 26.3.3's `AC_BARRIER_*` flags and `radv_emit_task_rings` call; kept 26.3.3's lines where the two differ | A |
| 5 | 4bb920c441c | clean | | |
| 6 | ee216df60e8 | conflict | kept 26.3.3's `GL2_BYPASS`, padding page unmap and clear sizes; dropped an assert on a field that moved; added an include | A |
| 7 | 8be8ceba5fd | conflict | option declared in `radv_drirc_gen.py`, read from `pdev->drirc`; winsys is created in `radv_device.c` | B |
| 8 | 70a35fb1fa6 | conflict | the file is `src/amd/vulkan/00-radv-defaults.conf` now | B |
| 9 | 36ac90bd73c | clean | | |
| 10 | 9ef1d839cdc | clean | | |
| 11 | aa5766887e4 | conflict | context only | A |
| 12 | 111e3f61f3f | clean | | |
| 13 | ff2a35ac282 | clean | | |
| 14 | 0f90a0487c4 | clean | | |
| 15 | b73996432f1 | clean | | |
| 16 | d46ac932389 | clean | | |
| 17 | 7ab4d1842ef | clean | | |
| 18 | e97629e67f8 | conflict | option is in `pdev->drirc`; `radv_physical_device.h`, which git merged without a conflict, reads it from there too | A |
| 19 | fa24d7a75b4 | conflict | arguments removed from 26.3.3's own calls; winsys creation as in 26.3.3 again | B |
| 20 | 81d82c33768 | clean | | |
| 21 | 71934456bd0 | clean | | |

12 clean, 9 with conflicts. The port keeps author and message of each original.
Commits 3 to 10 alone test for driver version 3.65, which Linux 7.4 uses for something else. Only the whole series tests for 3.66.

The tree that was built and tested is `97ec1a0533cfe4f7307971696c5213259ecb62c6`. One patch more is ours. It is not kept here. The tree named above
contains it, so a port made from the public sources and the files here differs from that tree in one file. The 21 commits alone give the tree
`c927640e5f2285c01a315d5725e15eb756325eeb`. That tree was not built by itself.

## Making the port

Fetch and make the base (RAN):

```sh
git clone --depth 1 --branch 26.3.3 https://github.com/OpenGamingCollective/mesa ogc-mesa
git init mesa && cd mesa
git config merge.conflictStyle diff3    # the A sections need this form of the conflict markers
git config core.abbrev 11               # and commit ids of this length in them
git fetch --depth 1 https://gitlab.freedesktop.org/mesa/mesa tag mesa-26.3.3
git remote add steamos https://github.com/evlaV/mesa
git fetch --depth 100 --filter=blob:none steamos tag steamos-26.05.24
git checkout -b port mesa-26.3.3
for p in limiter radv-defaults vram-overcommit; do git apply --index ../ogc-mesa/$p.patch; git commit -m "OGC: $p.patch"; done
git rev-parse 'HEAD^{tree}'             # d47f5db75523206068eea1625da4c21385e481d6
```

Then `git cherry-pick -x <commit>` for each row of the table, in order. Where it stops at a commit with an A section:

```sh
R=/path/to/conflict-resolutions.diff    # the file next to this one, as a full path
c=eced31deec8                           # the SteamOS commit of the row
awk -v c="=== SteamOS $c" 'index($0,c)==1{p=1;next} /^=== /{p=0} p' $R | patch -p1
git add -u && git cherry-pick --continue
```

Commits 7, 8 and 19 have a B section. It shows what the port made of each hunk and does not apply, so these three are resolved by hand. At commit 8, delete `src/util/00-radv-defaults.conf`, which git leaves behind. The tree must be
`fd3f1ec0a598b3704b49d1785a476eef123e18b5` after commit 7, `de3d013071634861943e620996963e5c6fd96974` after commit 8 and
`87fb185a3b4743e44426d485d027b392b6ab1910` after commit 19.

We ran these steps from the public addresses. At the three commits with a B section we took the port's own change instead of resolving it again by hand. The
tree was the port's after each of the 21 commits. The port commit ids in `conflict-resolutions.diff` are those of our own clone.

## Build and tests

libdrm is 2.4.133, built from the tag `libdrm-2.4.133` of `https://gitlab.freedesktop.org/mesa/drm` and installed into `WORK/libdrm-inst`: 26.3.3 needs that
version, and Ubuntu 24.04 has an older one. The other versions are in [versions.txt](versions.txt). `WORK/mesa-2633` is a checkout of the base,
`WORK/mesa-2633-port` one of the port. `HERE` is this folder.

```sh
# test only, in both trees, not part of the series
git -C WORK/mesa-2633 apply HERE/shim-log.patch
git -C WORK/mesa-2633-port apply HERE/shim-log.patch
# build, once with the base (mesa-2633, b-base) and once with the port (mesa-2633-port, b-port)
export PKG_CONFIG_PATH=WORK/libdrm-inst/lib/pkgconfig
meson setup WORK/b-port WORK/mesa-2633-port --buildtype=debugoptimized -Dvulkan-drivers=amd -Dgallium-drivers= -Dplatforms=x11,wayland \
 -Dllvm=disabled -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dopengl=false -Dgles1=disabled -Dgles2=disabled -Dglvnd=disabled \
 -Dvulkan-layers= -Dvideo-codecs=all -Damdgpu-virtio=true -Dvalgrind=disabled -Dlibunwind=disabled -Dlmsensors=disabled \
 -Dtools=drm-shim -Dbuild-tests=true -Dbuild-radv-tests=true -Dspirv-tools=disabled -Dgallium-rusticl=false --prefix=/usr --libdir=lib64
ninja -j2 -C WORK/b-port
# Mesa's own tests
LD_LIBRARY_PATH=WORK/libdrm-inst/lib meson test -C WORK/b-port --no-rebuild -t 10
# the small Vulkan program on Mesa's stand-in for the kernel; runshim.sh has WORK in it, to be replaced by the folder's path
mkdir WORK/shimlogs
gcc -g -O1 -o WORK/sparse HERE/sparse.c -I WORK/mesa-2633/include -lvulkan
bash HERE/runshim.sh port 66 gfx1201 forzahorizon6.exe NAME gfx sparse gfx-empty sparse-empty   # tree, minor, card, app, log name, scenarios
```

What to expect (RAN, with the tree that contains our patch):

- One compiler warning, the same in both trees ([patched](warnings-patched.txt), [unpatched](warnings-unpatched.txt)).
- 30 of 30 tests pass in both trees ([patched](test-patched.txt), [unpatched](test-unpatched.txt)). None of them covers sparse binding.
- Five logs of the stand-in: the unpatched driver with [3.64](shim-logs/base-64-gfx1201-forzahorizon6.exe.log) and with
  [another program at 3.66](shim-logs/base-66-gfx1201-other.exe.log), and the port with [3.64](shim-logs/port-64-gfx1201-forzahorizon6.exe.log),
  [another program at 3.66](shim-logs/port-66-gfx1201-other.exe.log) and [3.66](shim-logs/port-66-gfx1201-forzahorizon6.exe.log). The two logs at 3.64 are equal,
  and so are the two with another program.

`sparse.c` is shortened: a scenario that none of the kept logs used was taken out. The shortened program gave the same five logs again (RAN).

## What is not kept here

The exported patches of the port, the full build and test logs, and an alternative: the same repair as 8 commits, from the newer SteamOS tag
`steamos-26.12.0` (21bd52215f4, 69ae80120c5, 3af215c6418, 0325d3ea29b, d4abd000553, aa84caeb0ae, 703d138ca51, 051b834d2ef). It served as a cross-check.
It was not compiled.
