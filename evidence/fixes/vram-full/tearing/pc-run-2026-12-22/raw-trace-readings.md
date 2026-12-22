# Readings of the raw kernel traces (E-446)

PHYSICAL. These are readings of the raw kernel traces of the two gentle tearing tests (E-446), made on the development PC on
2026-12-22, after the runs. Four traces were read: run 1 (`gentle/`) with its parts `main`, `through` and `debug`, and run 2
(`gentle-2/`) with its part `main`, the only one it had. The raw traces stay on the PC and are not published, because they
name programs that ran there. Everything below comes from [raw-trace-readings.py](raw-trace-readings.py), which only reads,
or was read by eye where the text says so.

Times are CLOCK_MONOTONIC seconds, as in the rest of this folder. `DP-5` is KWin's commit thread, `kwin_wa-4401` its main
thread, `kwin_wa-4501` another thread of KWin, `python3` the balloon. "task N" is another program, with its number in the
published analysis of that run. A "picture" is a buffer of 33423360 bytes, one 3840x2160 framebuffer of KWin. Real kernel
addresses are replaced by labels; the names of 16 hex digits are hashed by the kernel. "fb" is a framebuffer id.

> Note, 2026-12-22, added by the session that wrote the records, without the raw traces: four places below are worded too strongly or leave something out.
> A note stands below each of them. More on how to read this file: [the record, section 4](README.md#4-the-open-observation-cleared-up-in-the-raw-trace).

## 1. Every check of a picture on the screen's plane, by where its buffer lay

`python3 -I raw-trace-readings.py checks` with the four traces, in the order above. A check is one
`amdgpu_dm_atomic_check` in a call of KWin, a test or a commit, with a picture on plane 83.

| flip | the picture's buffer lay | checks | refused (-22) |
|---|---|---|---|
| tearing (async flag 1) | on the card | 14172 | 0 |
| tearing (async flag 1) | off the card | 3 | 3 |
| no async flag | off the card | 22 | 0 |
| no async flag | on the card | 5486 | 0 |
| tearing (async flag 1) | not tied to one buffer | 4 | 0 |

**How a check is tied to a buffer.** A check names a framebuffer, a move (`amdgpu_bo_move`) names a buffer by its hashed
address. Two steps join them:

1. Framebuffer to address: the pin (`amdgpu_bo_pin`) inside a commit of the same framebuffer id. The pins before and after
   the check must name the same address (19680 checks). Where they do not, the pin with the same fence within 0.2 s decides
   (3 checks).
2. Address to hashed name: a move from GTT to the card inside that pin. Each of the three addresses has exactly one name in
   all four traces: buffer A `dcb1a17a` (8 times), buffer B `7b9c8c5e` (8 times), buffer C `96e0cfe1` (5 times).

Where a buffer lies follows from its moves. Before its first move it lies where that move starts.

**Limits.**

- The 3 refused checks belong to one event (run 1, turn 1, section 3) and to two pictures. The table shows that no tearing
  flip was refused with its picture on the card. That one off the card is always refused rests on these 3 checks.
- Fences are compared by their hashed address, and an address can be used again for a later fence.
- The 4 checks not tied to one buffer came at the beginning of turn 1 of run 1, 8 s before the first picture left the card.
- Calls that ended before the driver's check name no picture and are not in the table. By eye: 8 calls with -22 in run 1, each
  within 0.05 s of a turn's beginning, before the balloon. In run 2 the published analysis counts 6 calls with -22; none of
  them reached the driver's check with that result.
- The script and this text have one author. Nobody else has read the raw traces.

Every check that was refused, had its picture off the card, or could not be tied (trace 1 = run 1 main, trace 4 = run 2 main;
traces 2 and 3 have none):

```
  trace 1 70318.133958 kwin_wa-4401   fb 188 async 1 not tied     res 0
  trace 1 70318.134008 DP-5-289936    fb 188 async 1 not tied     res 0
  trace 1 70318.134452 kwin_wa-4401   fb 188 async 1 not tied     res 0
  trace 1 70318.147241 kwin_wa-4401   fb 188 async 1 not tied     res 0
  trace 1 70330.352584 DP-5-289936    fb 187 async 1 OFF the card res -22
  trace 1 70330.377787 kwin_wa-4401   fb 187 async 1 OFF the card res -22
  trace 1 70330.377801 kwin_wa-4401   fb 187 async 0 OFF the card res 0
  trace 1 70330.393717 kwin_wa-4401   fb 188 async 1 OFF the card res -22
  trace 1 70330.393729 kwin_wa-4401   fb 188 async 0 OFF the card res 0
  trace 1 70330.394197 DP-5-289936    fb 188 async 0 OFF the card res 0
  trace 1 70330.401796 DP-5-289936    fb 187 async 0 OFF the card res 0
  trace 1 70420.843167 DP-5-289936    fb 189 async 0 OFF the card res 0
  trace 1 70420.933166 DP-5-289936    fb 186 async 0 OFF the card res 0
  trace 1 70422.047252 DP-5-289936    fb 189 async 0 OFF the card res 0
  trace 1 70422.141861 DP-5-289936    fb 186 async 0 OFF the card res 0
  trace 4 71245.841972 DP-5-289936    fb 189 async 0 OFF the card res 0
  trace 4 71245.936099 DP-5-289936    fb 186 async 0 OFF the card res 0
  trace 4 71246.445512 DP-5-289936    fb 189 async 0 OFF the card res 0
  trace 4 71246.502481 DP-5-289936    fb 187 async 0 OFF the card res 0
  trace 4 71246.540642 DP-5-289936    fb 186 async 0 OFF the card res 0
  trace 4 71247.046061 DP-5-289936    fb 189 async 0 OFF the card res 0
  trace 4 71247.091929 DP-5-289936    fb 187 async 0 OFF the card res 0
  trace 4 71247.146124 DP-5-289936    fb 186 async 0 OFF the card res 0
  trace 4 71247.646467 DP-5-289936    fb 189 async 0 OFF the card res 0
  trace 4 71247.696427 DP-5-289936    fb 187 async 0 OFF the card res 0
  trace 4 71247.746455 DP-5-289936    fb 186 async 0 OFF the card res 0
  trace 4 71248.254953 DP-5-289936    fb 189 async 0 OFF the card res 0
  trace 4 71248.300377 DP-5-289936    fb 187 async 0 OFF the card res 0
  trace 4 71248.350391 DP-5-289936    fb 186 async 0 OFF the card res 0
```

## 2. Run 2, turn 1: the pin that brought a picture back

In this turn no check was refused, but `DP-5` brought a picture back to the card inside a tearing commit. The question was
whether a tearing flip to a picture off the card had passed the check. It had not: the picture left the card after the check.

| time | what |
|---|---|
| 71159.246477 | `DP-5`'s commit begins: fb 186, async flag 1 |
| 71159.246495 | the driver's check ends, result 0 |
| 71159.246497 | `prepare_fb` begins |
| 71159.275447 | `python3` (the balloon) moves buffer A off the card, 28.95 ms after the check |
| 71159.275494 | the pin of buffer A begins, 47 us after that move |
| 71159.290141 | buffer A is moved back to the card, inside the pin |
| 71159.290170 | the pin ends (14.676 ms) |
| 71159.290177 | the commit ends, result 0 (43.699 ms) |

Moves of pictures in this turn (`moves`, 71146 to 71167 s; the turn ended at 71166.747 s):

```
71154.480927 python3-1169567 00000000f1869c74 card -> GTT
71155.864275 kwin_wa-4501    000000007d0aded2 card -> GTT
71157.886714 python3-1169567 0000000019e98f5f card -> GTT
71158.265123 python3-1169567 000000003842ec14 card -> GTT
71158.511504 python3-1169567 000000007b9c8c5e card -> GTT
71159.275447 python3-1169567 00000000dcb1a17a card -> GTT
71159.290141 DP-5-289936     00000000dcb1a17a GTT -> card  inside a pin
71166.737064 kwin_wa-4501    000000007d0aded2 GTT -> card
71166.739929 kwin_wa-4501    000000007b9c8c5e GTT -> card
71166.769689 another program 000000003842ec14 GTT -> card
```

**The tie.** The move off the card and the move back carry the same hashed name, `dcb1a17a`. The move back lies inside the pin
of buffer A, the buffer that `DP-5` pinned for fb 186. There is no second candidate.

**Not seen.** The trace has no line of any task between 71159.246497 and 71159.275447. That `DP-5` waited there for the
buffer's lock, held by the eviction, is an interpretation.

**No test covered this picture before the commit.** The calls around it (`calls`, 71159.237 to 71159.293 s):

```
71159.237707 to 71159.237725 kwin_wa-4401   fb 186 fence 00000000e8bdccc1 async 1 check 0 at 71159.237724, call 0
71159.237807 to 71159.237820 DP-5-289936    fb 187 fence 00000000c82d0a20 async 1 check 0 at 71159.237815, call 0, pin of buffer C at 71159.237816
71159.241777 to 71159.241792 kwin_wa-4401   fb 187 fence 00000000c82d0a20 async 1 check 0 at 71159.241791, call 0
71159.246477 to 71159.290177 DP-5-289936    fb 186 fence 00000000555f0493 async 1 check 0 at 71159.246494, call 0, pin of buffer A at 71159.275494
71159.292308 to 71159.292333 kwin_wa-4401   fb 186 fence 00000000555f0493 async 1 check 0 at 71159.292331, call 0
```

The test just before the commit was for fb 187, with the fence of the picture before. The first test with the fence of the new
picture came after the commit.

The turn's longest gap between two shown pictures, 0.080 s, lies around this commit: 71159.220312 and 71159.299960
(`gentle-2/main/00-tearing-A/shown.csv`). Both were shown without vsync.

The trace lines. Left out: the four planes without a picture, the moves of smaller buffers by other tasks, and the 515 lines
inside the pin between 71159.275650 and 71159.290137. By eye, the whole call holds 130 calls of `ttm_bo_evict`; they moved
126 buffers of 4096 bytes and 2 of 2 MiB off the card, and 2 show no move.

> Note, 2026-12-22, added by the session that wrote the records, without the raw traces: the column with the processor's number is left out too.
> The script needs it, so it finds nothing in the lines as they stand here.

```
71159.237707 | kwin_wa-4401 |               |  drm_mode_atomic_ioctl(dev=<address>, data=<address>, file_priv=<address>) {
71159.237716 | kwin_wa-4401 |               |    amdgpu_dm_atomic_check [amdgpu](dev=<address>, state=<address>) {
71159.237720 | kwin_wa-4401 |               |      /* amdgpu_dm_plane_atomic_check: plane_id=83 plane_type=1 plane_state=0000000058e0a5e0 state=00000000c54c395e crtc_id=123 fb(id=186 fmt=AR30 planes=1 mod=144115188076389125) fence=00000000e8bdccc1 crtc_x=0 crtc_y=0 crtc_w=3840 crtc_h=2160 src_x=0 src_y=0 src_w=3840 src_h=2160 alpha=65535 pixel_blend_mode=0 rotation=1 zpos=3 normalized_zpos=0 color_encoding=1 color_range=0 visible=1 */
71159.237721 | kwin_wa-4401 |               |      /* amdgpu_dm_crtc_atomic_check: crtc_id=123 crtc_state=00000000c4479aeb state=00000000c54c395e commit=0000000000000000 changed(planes=1 mode=0 active=0 conn=0 zpos=0 color_mgmt=0) state(enable=1 active=1 async_flip=1 vrr_enabled=0 self_refresh_active=0 no_vblank=0) mask(plane=8 conn=2 enc=2) */
71159.237724 | kwin_wa-4401 |               |      /* amdgpu_dm_atomic_check_finish: state=00000000c54c395e res=0 async_update=0 allow_modeset=0 */
71159.237724 | kwin_wa-4401 |   8.197 us    |    } /* amdgpu_dm_atomic_check [amdgpu] ret=0x0 */
71159.237725 | kwin_wa-4401 | + 18.445 us   |  } /* drm_mode_atomic_ioctl ret=0x0 */
71159.237807 | DP-5-289936  |               |  drm_mode_atomic_ioctl(dev=<address>, data=<address>, file_priv=<address>) {
71159.237812 | DP-5-289936  |               |    amdgpu_dm_atomic_check [amdgpu](dev=<address>, state=<address>) {
71159.237813 | DP-5-289936  |               |      /* amdgpu_dm_plane_atomic_check: plane_id=83 plane_type=1 plane_state=0000000005b14f05 state=00000000e08e1ee8 crtc_id=123 fb(id=187 fmt=AR30 planes=1 mod=144115188076389125) fence=00000000c82d0a20 crtc_x=0 crtc_y=0 crtc_w=3840 crtc_h=2160 src_x=0 src_y=0 src_w=3840 src_h=2160 alpha=65535 pixel_blend_mode=0 rotation=1 zpos=3 normalized_zpos=0 color_encoding=1 color_range=0 visible=1 */
71159.237814 | DP-5-289936  |               |      /* amdgpu_dm_crtc_atomic_check: crtc_id=123 crtc_state=0000000087789827 state=00000000e08e1ee8 commit=0000000000000000 changed(planes=1 mode=0 active=0 conn=0 zpos=0 color_mgmt=0) state(enable=1 active=1 async_flip=1 vrr_enabled=0 self_refresh_active=0 no_vblank=0) mask(plane=8 conn=2 enc=2) */
71159.237815 | DP-5-289936  |               |      /* amdgpu_dm_atomic_check_finish: state=00000000e08e1ee8 res=0 async_update=0 allow_modeset=0 */
71159.237815 | DP-5-289936  |   2.853 us    |    } /* amdgpu_dm_atomic_check [amdgpu] ret=0x0 */
71159.237816 | DP-5-289936  |               |    drm_atomic_helper_prepare_planes(dev=<address>, state=<address>) {
71159.237816 | DP-5-289936  |               |      amdgpu_dm_plane_helper_prepare_fb [amdgpu](plane=<address>, new_state=<address>) {
71159.237816 | DP-5-289936  |               |        amdgpu_bo_pin [amdgpu](bo=<buffer C>, domain=0x4) {
71159.237816 | DP-5-289936  |   1.427 us    |          ttm_bo_validate [ttm](bo=<buffer C, its ttm part>, placement=<address>, ctx=<address>); /* ret=0x0 */
71159.237818 | DP-5-289936  |   1.890 us    |        } /* amdgpu_bo_pin [amdgpu] ret=0x0 */
71159.237818 | DP-5-289936  |   2.407 us    |      } /* amdgpu_dm_plane_helper_prepare_fb [amdgpu] ret=0x0 */
71159.237818 | DP-5-289936  |   0.059 us    |      amdgpu_dm_plane_helper_prepare_fb [amdgpu](plane=<address>, new_state=<address>); /* ret=0x0 */
71159.237818 | DP-5-289936  |   2.747 us    |    } /* drm_atomic_helper_prepare_planes ret=0x0 */
71159.237820 | DP-5-289936  | + 13.723 us   |  } /* drm_mode_atomic_ioctl ret=0x0 */
71159.241777 | kwin_wa-4401 |               |  drm_mode_atomic_ioctl(dev=<address>, data=<address>, file_priv=<address>) {
71159.241784 | kwin_wa-4401 |               |    amdgpu_dm_atomic_check [amdgpu](dev=<address>, state=<address>) {
71159.241788 | kwin_wa-4401 |               |      /* amdgpu_dm_plane_atomic_check: plane_id=83 plane_type=1 plane_state=0000000058e0a5e0 state=00000000c54c395e crtc_id=123 fb(id=187 fmt=AR30 planes=1 mod=144115188076389125) fence=00000000c82d0a20 crtc_x=0 crtc_y=0 crtc_w=3840 crtc_h=2160 src_x=0 src_y=0 src_w=3840 src_h=2160 alpha=65535 pixel_blend_mode=0 rotation=1 zpos=3 normalized_zpos=0 color_encoding=1 color_range=0 visible=1 */
71159.241789 | kwin_wa-4401 |               |      /* amdgpu_dm_crtc_atomic_check: crtc_id=123 crtc_state=00000000c4479aeb state=00000000c54c395e commit=0000000000000000 changed(planes=1 mode=0 active=0 conn=0 zpos=0 color_mgmt=0) state(enable=1 active=1 async_flip=1 vrr_enabled=0 self_refresh_active=0 no_vblank=0) mask(plane=8 conn=2 enc=2) */
71159.241791 | kwin_wa-4401 |               |      /* amdgpu_dm_atomic_check_finish: state=00000000c54c395e res=0 async_update=0 allow_modeset=0 */
71159.241791 | kwin_wa-4401 |   7.377 us    |    } /* amdgpu_dm_atomic_check [amdgpu] ret=0x0 */
71159.241792 | kwin_wa-4401 | + 16.319 us   |  } /* drm_mode_atomic_ioctl ret=0x0 */
71159.246477 | DP-5-289936  |               |  drm_mode_atomic_ioctl(dev=<address>, data=<address>, file_priv=<address>) {
71159.246488 | DP-5-289936  |               |    amdgpu_dm_atomic_check [amdgpu](dev=<address>, state=<address>) {
71159.246491 | DP-5-289936  |               |      /* amdgpu_dm_plane_atomic_check: plane_id=83 plane_type=1 plane_state=000000000ff6dede state=0000000083387a42 crtc_id=123 fb(id=186 fmt=AR30 planes=1 mod=144115188076389125) fence=00000000555f0493 crtc_x=0 crtc_y=0 crtc_w=3840 crtc_h=2160 src_x=0 src_y=0 src_w=3840 src_h=2160 alpha=65535 pixel_blend_mode=0 rotation=1 zpos=3 normalized_zpos=0 color_encoding=1 color_range=0 visible=1 */
71159.246492 | DP-5-289936  |               |      /* amdgpu_dm_crtc_atomic_check: crtc_id=123 crtc_state=00000000bbe4a062 state=0000000083387a42 commit=0000000000000000 changed(planes=1 mode=0 active=0 conn=0 zpos=0 color_mgmt=0) state(enable=1 active=1 async_flip=1 vrr_enabled=0 self_refresh_active=0 no_vblank=0) mask(plane=8 conn=2 enc=2) */
71159.246494 | DP-5-289936  |               |      /* amdgpu_dm_atomic_check_finish: state=0000000083387a42 res=0 async_update=0 allow_modeset=0 */
71159.246495 | DP-5-289936  |   7.016 us    |    } /* amdgpu_dm_atomic_check [amdgpu] ret=0x0 */
71159.246497 | DP-5-289936  |               |    drm_atomic_helper_prepare_planes(dev=<address>, state=<address>) {
71159.246497 | DP-5-289936  |               |      amdgpu_dm_plane_helper_prepare_fb [amdgpu](plane=<address>, new_state=<address>) {
71159.275447 | python3-1169567 |               |  /* amdgpu_bo_move: bo=00000000dcb1a17a, from=2, to=1, size=33423360 */
71159.275494 | DP-5-289936  |               |        amdgpu_bo_pin [amdgpu](bo=<buffer A>, domain=0x4) {
71159.275494 | DP-5-289936  |               |          ttm_bo_validate [ttm](bo=<buffer A, its ttm part>, placement=<buffer A, its placement>, ctx=<address>) {
71159.275510 | DP-5-289936  | + 10.431 us   |            amdgpu_vram_mgr_new [amdgpu](man=<address>, tbo=<buffer A, its ttm part>, place=<buffer A, its placements>, res=<address>); /* ret=-28 */
71159.275520 | DP-5-289936  | ! 125.514 us  |            ttm_bo_evict_alloc [ttm](bdev=<address>, man=<address>, place=<buffer A, its placements>, evictor=<buffer A, its ttm part>, ctx=<address>, ticket=0x0, ...); /* ret=-16 */
71159.275648 | DP-5-289936  |   1.439 us    |            amdgpu_vram_mgr_new [amdgpu](man=<address>, tbo=<buffer A, its ttm part>, place=<buffer A, its placements>, res=<address>); /* ret=-28 */
71159.275650 | DP-5-289936  |               |            ttm_bo_evict_alloc [ttm](bdev=<address>, man=<address>, place=<buffer A, its placements>, evictor=<buffer A, its ttm part>, ctx=<address>, ticket=0x0, ...) {
71159.290137 | DP-5-289936  |   1.978 us    |              amdgpu_vram_mgr_new [amdgpu](man=<address>, tbo=<buffer A, its ttm part>, place=<buffer A, its placements>, res=<address>); /* ret=0x0 */
71159.290140 | DP-5-289936  | * 14489.24 us |            } /* ttm_bo_evict_alloc [ttm] ret=0x0 */
71159.290141 | DP-5-289936  |               |            /* amdgpu_bo_move: bo=00000000dcb1a17a, from=1, to=2, size=33423360 */
71159.290170 | DP-5-289936  | * 14675.15 us |          } /* ttm_bo_validate [ttm] ret=0x0 */
71159.290170 | DP-5-289936  | * 14676.13 us |        } /* amdgpu_bo_pin [amdgpu] ret=0x0 */
71159.290172 | DP-5-289936  | * 43673.10 us |      } /* amdgpu_dm_plane_helper_prepare_fb [amdgpu] ret=0x0 */
71159.290173 | DP-5-289936  |   0.320 us    |      amdgpu_dm_plane_helper_prepare_fb [amdgpu](plane=<address>, new_state=<address>); /* ret=0x0 */
71159.290174 | DP-5-289936  | * 43675.24 us |    } /* drm_atomic_helper_prepare_planes ret=0x0 */
71159.290177 | DP-5-289936  | * 43699.07 us |  } /* drm_mode_atomic_ioctl ret=0x0 */
71159.292308 | kwin_wa-4401 |               |  drm_mode_atomic_ioctl(dev=<address>, data=<address>, file_priv=<address>) {
71159.292321 | kwin_wa-4401 |               |    amdgpu_dm_atomic_check [amdgpu](dev=<address>, state=<address>) {
71159.292326 | kwin_wa-4401 |               |      /* amdgpu_dm_plane_atomic_check: plane_id=83 plane_type=1 plane_state=0000000058e0a5e0 state=00000000c54c395e crtc_id=123 fb(id=186 fmt=AR30 planes=1 mod=144115188076389125) fence=00000000555f0493 crtc_x=0 crtc_y=0 crtc_w=3840 crtc_h=2160 src_x=0 src_y=0 src_w=3840 src_h=2160 alpha=65535 pixel_blend_mode=0 rotation=1 zpos=3 normalized_zpos=0 color_encoding=1 color_range=0 visible=1 */
71159.292328 | kwin_wa-4401 |               |      /* amdgpu_dm_crtc_atomic_check: crtc_id=123 crtc_state=00000000c4479aeb state=00000000c54c395e commit=0000000000000000 changed(planes=1 mode=0 active=0 conn=0 zpos=0 color_mgmt=0) state(enable=1 active=1 async_flip=1 vrr_enabled=0 self_refresh_active=0 no_vblank=0) mask(plane=8 conn=2 enc=2) */
71159.292331 | kwin_wa-4401 |               |      /* amdgpu_dm_atomic_check_finish: state=00000000c54c395e res=0 async_update=0 allow_modeset=0 */
71159.292331 | kwin_wa-4401 | + 10.697 us   |    } /* amdgpu_dm_atomic_check [amdgpu] ret=0x0 */
71159.292333 | kwin_wa-4401 | + 24.898 us   |  } /* drm_mode_atomic_ioctl ret=0x0 */
```

## 3. Run 1, turn 1: the refusal

The calls around it (`calls`, 70330.343 to 70330.448 s):

```
70330.343379 to 70330.343423 DP-5-289936    fb 186 fence 00000000bab66c9f async 1 check 0 at 70330.343414, call 0, pin of buffer A at 70330.343418
70330.343832 to 70330.343849 kwin_wa-4401   fb 186 fence 00000000bab66c9f async 1 check 0 at 70330.343847, call 0
70330.352572 to 70330.352586 DP-5-289936    fb 187 fence 00000000f2fdb587 async 1 check -22 at 70330.352584, call -22
70330.377772 to 70330.377789 kwin_wa-4401   fb 187 fence 00000000f2fdb587 async 1 check -22 at 70330.377787, call -22
70330.377796 to 70330.377801 kwin_wa-4401   fb 187 fence 00000000f2fdb587 async 0 check 0 at 70330.377801, call 0
70330.393703 to 70330.393718 kwin_wa-4401   fb 188 fence 00000000dd045d40 async 1 check -22 at 70330.393717, call -22
70330.393725 to 70330.393730 kwin_wa-4401   fb 188 fence 00000000dd045d40 async 0 check 0 at 70330.393729, call 0
70330.394187 to 70330.394468 DP-5-289936    fb 188 fence 00000000dd045d40 async 0 check 0 at 70330.394197, call 0, pin of buffer B at 70330.394199
70330.401787 to 70330.402478 DP-5-289936    fb 187 fence 000000002a2a20f4 async 0 check 0 at 70330.401796, call 0, pin of buffer C at 70330.401797
70330.443785 to 70330.443810 kwin_wa-4401   fb 187 fence 000000002a2a20f4 async 1 check 0 at 70330.443807, call 0
70330.447678 to 70330.447695 DP-5-289936    fb 186 fence 000000009b032c01 async 1 check 0 at 70330.447689, call 0, pin of buffer A at 70330.447692
```

The nine calls from the refused commit on:

| begin | task | fb | async flag | result |
|---|---|---|---|---|
| 70330.352572 | `DP-5`, commit | 187 | 1 | -22 |
| 70330.377772 | `kwin_wa`, test | 187 | 1 | -22 |
| 70330.377796 | `kwin_wa`, test | 187 | 0 | 0 |
| 70330.393703 | `kwin_wa`, test | 188 | 1 | -22 |
| 70330.393725 | `kwin_wa`, test | 188 | 0 | 0 |
| 70330.394187 | `DP-5`, commit | 188 | 0 | 0; the pin brought buffer B back at 70330.394438 |
| 70330.401787 | `DP-5`, commit | 187 | 0 | 0; the pin brought buffer C back at 70330.402457 |
| 70330.443785 | `kwin_wa`, test | 187 | 1 | 0 |
| 70330.447678 | `DP-5`, commit | 186 | 1 | 0 |

After each refused test, KWin's next call was a test of the same picture without the async flag, and it passed. No commit
followed the first of these; `DP-5`'s next commit was the one with fb 188.

> Note, 2026-12-22, added by the session that wrote the records, without the raw traces: this means that the picture of the first refused test was
> not committed after it. Framebuffer 187 was committed at 70330.401787, with another fence, so with a later picture.

**Who moved the two pictures off the card.** Moves of pictures in this turn (`moves`, 70318 to 70338 s; the turn ended at
70337.949 s):

```
70326.555819 python3-1129120 000000007d0aded2 card -> GTT
70328.332899 kwin_wa-4501    000000003842ec14 card -> GTT
70328.729022 kwin_wa-4501    000000007b9c8c5e card -> GTT
70330.345801 another program 0000000096e0cfe1 card -> GTT
70330.394438 DP-5-289936     000000007b9c8c5e GTT -> card  inside a pin
70330.402457 DP-5-289936     0000000096e0cfe1 GTT -> card  inside a pin
70330.695828 kwin_wa-4501    000000007b9c8c5e card -> GTT
70337.937921 kwin_wa-4501    000000003842ec14 GTT -> card
70337.938941 kwin_wa-4501    000000007b9c8c5e GTT -> card
70337.970493 another program 000000007d0aded2 GTT -> card
```

- fb 187, buffer C (`96e0cfe1`): task 1, a program of the desktop in `app.slice`, at 70330.345801, 6.77 ms before the refused
  commit began. By eye: between 70330.338706 and 70330.373957 task 1 moved 238 buffers (72.7 MiB, this picture included) off
  the card, and at 70330.374086 it moved one buffer of 64880640 bytes from GTT to the card. So an ordinary program that
  fetched its own memory pushed the picture out, and not the balloon. In an A turn the test leaves `session.slice`, where KWin
  runs, without protection (`dmem.low` 0); `app.slice` had 17095983104 in the readings before and after the run.
- fb 188, buffer B (`7b9c8c5e`): KWin's own thread `kwin_wa-4501`, at 70328.729022.

> Note, 2026-12-22, added by the session that wrote the records, without the raw traces: "its own memory" was not shown. By size and time the buffer
> of 64880640 bytes is one that KWin has open too ([gemwatch](gentle/gemwatch/main.csv.xz), handle `0x5a`). It had been pushed off the card
> 0.7 to 1.0 s earlier, while the balloon squeezed.

**Shown pictures** (`gentle/main/00-tearing-A/shown.csv`): 70330.341915 without vsync, 70330.400248 and 70330.408581 with
vsync, 70330.446081 and 70330.496081 without vsync. The gap at the refusal was 0.058 s.

**The journal.** KWin's one line "Atomic commit failed: Invalid argument" (70330.352665, [kwin-lines.txt](kwin-lines.txt))
belongs to the refused commit of `DP-5`, which ended 0.08 ms before it. The two refused tests left no such line.

## 4. What KWin's tests test

A tearing test of `kwin_wa` was compared with the last commit of `DP-5` before it:

| trace | tearing tests | with the framebuffer and the fence of the last commit |
|---|---|---|
| run 1, main | 2537 | 2186 |
| run 1, through | 1331 | 1151 |
| run 1, debug | 684 | 502 |
| run 2, main | 2699 | 2359 |

**What it means.** Most of KWin's tests named the picture that had already been committed, not the next one. Such a test says
nothing about where the next picture lies, so a refusal can first show at the commit, as at 70330.352572.

> Note, 2026-12-22, added by the session that wrote the records, without the raw traces: "the last commit" is the last one that reached the driver's
> check, also when it was refused or ended with an error. So the picture had not always "already been committed" with success.

**What it does not mean.** It does not show that KWin never tests a new picture: the other tests carried another framebuffer or
fence, and the two refused tests of section 3 carried the fence of their own picture. It does not show why KWin does this; its
source was not read for this file. And it rests on hashed fence addresses, which can be used again.
