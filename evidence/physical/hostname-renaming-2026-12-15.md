# The PC's name changes while it runs: seen on the development PC (2026-12-15)

**Level: PHYSICAL, relayed.** The development PC's `hostnamectl` and journal were read on 2026-12-15, and this note was written from an account of what they say, not from the output itself. The raw
output is **not** in this repository: it holds the PC's names. The TGOS version and the mode of that start were not stated. Nothing here was run by the writer of this
note.

What was seen:

- `hostnamectl` shows "Static hostname: (unset)". The transient hostname is a string of twelve hexadecimal digits, not a name that a person chose.
- The journal has NetworkManager's line "policy: set-hostname: set hostname to ... (from DHCPv4)", followed by systemd-hostnamed's "Hostname set to ... (transient)".
- The PC started with the name "bazzite" and was renamed once or twice per start, to names that its network gave.

What follows from it: the renaming is NetworkManager's `hostname-mode=default`, taking the name from DHCP because no static hostname is set. That is what the fix of
[docs/linux-annoyances.md](../../docs/linux-annoyances.md#5-the-pcs-name-changes-during-a-session) (`hostname-mode=none`) stops. That the fix stops it on this PC was **not** shown:
it is UNIT only, and the PC has not run an image that has it.

What this does not show: that the renaming broke anything on this PC. No program or login failure was reported.
