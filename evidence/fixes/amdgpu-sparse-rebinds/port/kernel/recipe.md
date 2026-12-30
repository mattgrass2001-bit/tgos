# Recipe: Valve's amdgpu VM update series on v7.3.9-ogc2

Every claim carries one of four marks. READ: seen in source. BUILT: compiled here. RAN: executed here. INFER: our conclusion.
Nothing here ran on an AMD card. The driver module `amdgpu.ko` was not made, only the linked object `amdgpu.o`.

The diffs are under the license of the files that they change, not under this repository's Apache-2.0 ([D-098](../../../../../docs/decisions.md#d-098)).

In the logs and commands the machine's folders are replaced by the words `WORK`, `OUT`, `MESA`, `SERIES` and `CONFIG`. Nothing else in the logs is
changed. The summaries `objects-built.txt`, `options-switched-off.txt` and `per-commit.txt` were shortened, and they name more logs than are kept here.

## Sources (public, read by git only)

| What | Where | Id |
|---|---|---|
| Base | `https://github.com/OpenGamingCollective/linux`, tag `v7.3.9-ogc2` | commit `108021c9c8854664cea8dc7617c4f23dedcc39b3` |
| Series | `https://github.com/evlaV/linux-integration` (a public mirror of Valve's kernel, not an official Valve address), tag `7.3.9-valve2` | commit `e9757ae6f5c4ba5f2af481f3148a5ad4f8fe79ae` |
| Stable base of both | `Linux 7.3.9` | commit `d88db0afbbce4f1e9d73fcd16ec4ed872b6a5bc5` |

Result (RAN):

| Branch | Tip | Tree |
|---|---|---|
| `tgos/sparse-binding` (the port, 12 commits) | `0ebb2fd139583f360d9fe75091e34f83a4a4031b` | `a82a9e24348db3eb769d2b859b45754d185f4103` |

Commit ids change with the committer and the time. The tree ids do not, and they are what to compare.

## The twelve commits, in order

All twelve carry the subject prefix `[FOR-UPSTREAM] drm/amdgpu:`. Each port commit keeps the author, the date and the message of the
original and adds `(cherry picked from commit <id>)`. Six also carry a line `(ported to v7.3.9-ogc2: ...)`.

| # | Valve commit | Port commit | Subject | Pick |
|---|---|---|---|---|
| 1 | `339a18aca34f1a54c5f51ca25fcc9759ad5156f4` | `33b753771` | Add and use vm_update_ctx struct | conflict |
| 2 | `12448a858dfbf738e3194161ccbc43fcb00d7882` | `8cdb614e6` | Make amdgpu_vm_update_pdes take an update ctx | conflict |
| 3 | `f9688bc89467bad3f850637f5e706e5e81e54cc1` | `8c65e462c` | Make VM maps pending per update context | clean |
| 4 | `627526c9327b57cd04bd89e8f4de73aee1f709a7` | `b56111114` | Make removed/cleared mappings pending per update context | conflict |
| 5 | `d57a3141939b055d5389606369b38b0f38ef0cf6` | `9483bab14` | Track dirty bo_va structures in update ctx | conflict |
| 6 | `534053ac2834e545cd1c004f40e72500844f6eef` | `67784fca2` | Batch VM update submissions per update context | conflict |
| 7 | `d6d99a1e798170a729e5f900a5285aad7a3fd433` | `2c7e2a80c` | Split up amdgpu_vm_bo_update | conflict |
| 8 | `0803f820d816e2c6ee8de72fdfd188ce96453808` | `be70aa1ca` | Add function to roll back a VM update ctx | clean |
| 9 | `56a587c1bec78bc0a7024fe5f3db74419c24ad98` | `168fda9df` | Move some VA op validation to a helper | clean |
| 10 | `ac7b1dafd8817db728937d10e1ef4151f76dbbf2` | `b31c33373` | Only reject conflicting mappings if they are not cleared | clean |
| 11 | `27b3d45f437c3f445c2a8f88c7ad39344992868f` | `c97986c00` | Add new AMDGPU_GEM_VA2 ioctl | clean |
| 12 | `ffe7ee5338d53e4d8e6b821515ad2cad0d81b2c0` | `0ebb2fd13` | Bump minor version | clean |

## How each conflict was resolved

The conflicts have two causes. First, the series was written on Valve's tree, which has changes that this port leaves out (soft eviction,
buffer priorities, the retry loop in `amdgpu_vm_handle_moved`). Second, OGC's tree carries a backport that neither stable 7.3.9 nor
7.3.9-valve2 has: `f6526c026` "[FROM-ML] drm/amdgpu: switch vm->tlb_seq to dma_fence_chain handling v4" (READ). It changes
`amdgpu_vm_tlb_flush()`, `amdgpu_vm_tlb_seq()`, `amdgpu_vm_update_pdes()` and the fields `tlb_seq` and `last_seq_flush`.

The exact text of every resolution is in `conflict-resolutions/NN-*.diff`. Each file is the difference between a mechanical
pick (`git cherry-pick -X theirs`, which takes Valve's side of every conflicting hunk) and the port commit. No file means no difference.

1. **339a18aca** (files `amdgpu_gem.c`, `amdgpu_vm.c`, `amdgpu_vm.h`).
   `amdgpu_gem_va_update_vm()`: kept this tree's tail of the function (it merges `vm->last_tlb_inv` into the result fence, from stable
   commit 317dab6ac8), with `vm` replaced by `ctx->vm`. Valve resolved the same conflict the same way in its merge of 7.3.8 (`9cdfdf1f3`, READ).
   `amdgpu_vm_bo_update()`: kept this tree's check of the preferred domain; left out `amdgpu_vm_bo_needs_eviction()` and the second argument of
   `amdgpu_vm_bo_evicted()` (soft eviction, not ported). `amdgpu_vm_handle_moved()`: left out the `retry:` loop (Valve commit `3eaeae5c0`, not ported).
   Removed the variable `current_domain`, as in commit 7. `amdgpu_vm.h`: left out the inline
   `amdgpu_vm_tlb_seq()`; this tree has it out of line in `amdgpu_vm.c`.
2. **12448a858** (`amdgpu_gem.c`, `amdgpu_vm.c`). `amdgpu_vm_update_pdes()`: kept this tree's eviction lock, the `-EBUSY` check and the call
   `amdgpu_vm_tlb_flush(&params, chain, ...)` in place of `atomic64_inc(&vm->tlb_seq)`. One line that git merged without a conflict did not
   compile: `amdgpu_vm_eviction_unlock(vm)` became `amdgpu_vm_eviction_unlock(ctx->vm)`. `amdgpu_gem.c`: as in commit 1.
3. clean.
4. **627526c93** (`amdgpu_vm.c`). `amdgpu_vm_bo_clear_mappings()` conflicts with stable commit adc929d0ab ("clear entire mapping when partially
   unmapping"). Valve's side was taken whole, as Valve did in its merge of 7.3.9 (`1145594f2`, READ). The result is the same as a mechanical pick.
5. **d57a31419** (`amdgpu_object.h`, `amdgpu_vm.c`). Left out the field `priority` of `struct amdgpu_bo_va` and its initialization (Valve commit
   `d28b173b3`, not ported). Only the context lines differed.
6. **534053ac2** (`amdgpu_vm.c`, `amdgpu_vm.h`). The only place with code of our own. The context holds `struct dma_fence_chain *tlb_chain`
   where Valve's holds `struct amdgpu_vm_tlb_seq_struct *tlb_cb`. It is allocated in `amdgpu_vm_begin_prepare_update()`, handed to
   `amdgpu_vm_tlb_flush()` in `amdgpu_vm_commit_update()` and freed with `dma_fence_chain_free()`. In this tree `amdgpu_vm_tlb_flush()` must
   run under the eviction lock and cannot take a NULL fence. So `amdgpu_vm_commit_update()` takes the lock around the call when the context is
   not in its critical section, and passes the signaled stub fence when there is no fence. `amdgpu_vm_update_pdes()` keeps this tree's form.
7. **d6d99a1e7** (`amdgpu_vm.c`). `amdgpu_vm_bo_finish_update()`: kept this tree's check of the preferred domain, as in commit 1, and removed
   the variable `current_domain`, which is unused without soft eviction.
8. to 12. clean.

## Commands

There are two ways to the tree. Only way B can be followed with what is public: it needs the two public trees and the five diffs in this folder. Way A needs
the port's exported patches, which are not kept here.

Fetch and prepare (RAN; the two fetches took a few minutes):

```sh
mkdir linux-ogc && cd linux-ogc && git init
git fetch --depth 1 https://github.com/OpenGamingCollective/linux tag v7.3.9-ogc2
git checkout -b tgos/sparse-binding v7.3.9-ogc2
git remote add valve https://github.com/evlaV/linux-integration
git fetch --filter=blob:none --shallow-since=2026-10-19 valve tag 7.3.9-valve2
git config merge.renames false
git config diff.renames false
```

Way A, from the exported patches in SERIES (not kept here; gives tree `a82a9e24...`):

```sh
git am SERIES/*.patch
git rev-parse 'HEAD^{tree}'
```

Way B, from Valve's commits plus our resolutions (RAN in a scratch worktree: the tree matched the port after each of the 12 commits):

```sh
R=/path/to/conflict-resolutions     # the folder next to this file, as a full path
n=0
for v in 339a18aca34f1a54c5f51ca25fcc9759ad5156f4 12448a858dfbf738e3194161ccbc43fcb00d7882 \
         f9688bc89467bad3f850637f5e706e5e81e54cc1 627526c9327b57cd04bd89e8f4de73aee1f709a7 \
         d57a3141939b055d5389606369b38b0f38ef0cf6 534053ac2834e545cd1c004f40e72500844f6eef \
         d6d99a1e798170a729e5f900a5285aad7a3fd433 0803f820d816e2c6ee8de72fdfd188ce96453808 \
         56a587c1bec78bc0a7024fe5f3db74419c24ad98 ac7b1dafd8817db728937d10e1ef4151f76dbbf2 \
         27b3d45f437c3f445c2a8f88c7ad39344992868f ffe7ee5338d53e4d8e6b821515ad2cad0d81b2c0
do
    n=$((n+1))
    git cherry-pick --no-commit -X theirs $v
    d=$(ls $R/$(printf '%02d' $n)-*.diff 2>/dev/null)
    [ -n "$d" ] && git apply --index "$d"
    git commit -C $v
done
git rev-parse 'HEAD^{tree}'     # a82a9e24348db3eb769d2b859b45754d185f4103
```

Way B keeps Valve's messages as they are. The port commits add the two lines named above to each message.

Build check (RAN, gcc 13.3.0; see `compiler.txt`, `objects-built.txt`, `warnings-patched.txt`, `options-switched-off.txt`, `per-commit.txt`):

```sh
O=/path/to/objdir
cp CONFIG $O/.config        # see below
make O=$O olddefconfig
make O=$O -j2 modules_prepare
A=drivers/gpu/drm/amd/amdgpu
make O=$O -j2 W=1 $A/amdgpu_vm.o $A/amdgpu_gem.o $A/amdgpu_cs.o $A/amdgpu_csa.o $A/amdgpu_drv.o $A/amdgpu_seq64.o \
    $A/amdgpu_amdkfd_gpuvm.o $A/amdgpu_userq.o $A/amdgpu_dma_buf.o $A/amdgpu_vm_sdma.o $A/amdgpu_vm_cpu.o $A/amdgpu_vm_pt.o \
    $A/amdgpu_vm_tlb_fence.o $A/amdgpu_kms.o $A/amdgpu_ids.o $A/amdgpu_object.o $A/amdgpu_amdkfd.o $A/amdgpu_ttm.o \
    $A/../amdkfd/kfd_svm.o $A/../amdkfd/kfd_chardev.o $A/../amdkfd/kfd_process.o
make O=$O -j2 $A/amdgpu.ko
```

`CONFIG` is the file `/lib/modules/7.3.9-ogc2.1.fc45.x86_64/config` of the package `kernel-core-7.3.9-ogc2.1.fc45.x86_64`, which is in the image `ghcr.io/ublue-os/akmods` with the tag `ogc-45-7.3.9-ogc2.1.fc45.x86_64`.

What to expect (RAN, on the patched tree):

- The 21 objects: exit 0, no compiler warning, and 15 different warnings about comments (`objects-W1-patched.log`, `warnings-patched.txt`).
- The last command compiles 1,043 files and links `amdgpu.o`. Then `modpost` stops, because a build of one module has no `vmlinux.o` to look the kernel's
  symbols up in, and `make` ends with exit 2 (`amdgpu-ko-patched.log`). That is the expected end. `amdgpu.ko` is not made: it needs a full kernel build, which
  was not done.
- `per-commit.txt`: `CC` is the number of files that `make` compiled again in the same object folder. Commits 9 and 10 change one C file each, so the
  other 20 objects were up to date. Commit 12 is the patched tree itself.
