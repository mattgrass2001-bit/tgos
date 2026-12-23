# btrfs: on a full disk each page of a mapped, preallocated NOCOW file waits for the space reclaim, and systemd-journald hangs for minutes

**Status: a report without a patch, not sent.** A web search on 2026-12-22 found no report of it. The archive of the `linux-btrfs` list was not
searched by hand.

## The fault, in short

`btrfs_page_mkwrite()` reserves data space first, and looks only after that has failed whether the range can be written in place
([`fs/btrfs/file.c`](https://github.com/torvalds/linux/blob/master/fs/btrfs/file.c), the same in 7.1 and on `master` on 2026-12-22):

```c
ret = btrfs_check_data_free_space(inode, &data_reserved, page_start, reserved_space, false);
if (ret < 0) {
        ...
        if (btrfs_check_nocow_lock(inode, page_start, &write_bytes, false) <= 0)
                goto out_noreserve;
```

The second half came with commit 6599716de2d6, which made such a write succeed on a full disk (before, the program got a bus error). It succeeds, but the first
half has to fail first, and for that `reserve_bytes()` waits until the kernel's reclaim of space has gone through all its steps. That happens again at the next page.

`systemd-journald` writes its files exactly so: preallocated, attribute C, through `mmap`. When it moves the journal of a start to the disk, it touches thousands
of pages one after the other, and does nothing else meanwhile.

**Who is affected:** a PC with the journal on a btrfs whose free space ends just after journald could still make its new file. The start waits 90 seconds for
`systemd-journal-flush.service`, and what writes to the journal waits longer.

## What was seen

VIRTUAL, E-424: a PC in a VM (4 processors, SELinux enforcing, a 7.3 kernel) with 0 bytes free on `/var`, 118 starts. In 11 the flush waited its whole 90 seconds, in 8 of
those the login screen did not come up. In the starts that were watched, journald was in state D for more than seven minutes, each time here
([output](../../evidence/edge-cases-1.0/vm/the-login-screen-on-a-full-disk.txt)):

```text
handle_reserve_ticket
reserve_bytes
btrfs_reserve_data_bytes
btrfs_check_data_free_space
btrfs_page_mkwrite
do_page_mkwrite
```

It used almost no processor time in it. An attempt to show it with the image's systemd in a container on a small btrfs did not succeed in three rounds
(kernel 6.18), so there is **no small reproducer yet**. Without one the report is weak.

## What a change could look at

- For an inode with NODATACOW or PREALLOC: ask `btrfs_check_nocow_lock()` first, and reserve data space only when the range cannot be written in place. The cost is a look at the
  extent at each first write to a page, also with much room.
- Or reserve without the reclaim first, then ask, then reserve with it.

Both are guesses from reading. Neither was built. The buffered write (`reserve_space()` in the same file) has the same order.

**In TGOS:** with less than 64 MB free the journal of a start stays in memory (KI-235, [D-198](../decisions.md#d-198)); 120 of 120 such starts then showed the login screen (E-426).
