# Response to the independent review of `b0cfa60` (E-154, KI-107, KI-108)

The review's verdict was "needs fixes". Each finding below says what changed and which tests show it. The tests are in part 5 of
`tests/test_input_access.py`. A test whose name has "control" passes on `b0cfa60` too and shows what must not change; every other new
test fails on `b0cfa60` ([output](tests-on-b0cfa60.txt)), except the two Keypad cases (see below). Everything is UNIT, in a container. No
real device was used: what a device or a program does was read in its sources, not run. The full record is [README.md](README.md),
section 9.

**RI-1 (Valve controllers over Bluetooth lose their hidraw node).** Fixed, more narrowly than proposed ([D-077](../../docs/decisions.md#d-077)).
`tgos-hid-keyboard` answers `valve-controller` for a hidraw node whose own HID device has Valve's number and declares a vendor-page collection
besides the keyboard; the rule keeps the tag on that answer, for hidraw only. `KERNELS=="*:28DE:*"` was rejected: it matches any parent, and
it would give back the Steam Deck's keyboard interface. Residual: those lizard-mode keys stay readable, and a device can claim Valve's number
([KI-109](../../docs/known-issues.md)).
Tests: `test_ri1_steam_keeps_a_valve_controllers_hidraw_node_that_also_declares_lizard_modes_keyboard` (4 cases),
`test_ri1_the_helper_names_a_valve_controller_only_by_its_own_hid_device`; controls `test_ri1_the_valve_exception_gives_no_keyboard_back` (5),
`test_ri1_control_a_keyboard_on_a_hub_with_valves_number_loses_its_event_and_usb_nodes`, `test_ri1_control_a_valve_hiddev_node_that_declares_a_keyboard_is_taken`.

**RI-2 (Logitech G mice lose their HID++ interface; wrong claims).** Written down, no exception. The rule's comment, D-075 alternative (6), the
test comment, KI-107, the record and [linux-annoyances.md](../../docs/linux-annoyances.md#what-a-security-fix-costs-lighting-of-some-keyboards-and-mice-input-remapper-for-other-accounts)
now say that OpenRGB and Solaar lose these mice and Logitech keyboards behind a receiver or over Bluetooth. They also give the way back for one device:
name its own HID device, never the receiver's USB numbers. The "no boot keyboard interface" exception is rejected as D-075 alternative (8): a boot
interface does not show where keys are, and it would not help Lightspeed mice. Tests (all controls, by design): `test_ri2_control_logitech_g_mice_lose_the_interface_that_also_declares_a_keyboard` (3),
`test_ri2_control_the_way_back_for_one_mouse_names_its_own_hid_device`. The review's two RI-2 tests still fail ([output](review/review-tests-on-fix.txt)).

**RI-3 (udev-check misses a USB node given back).** Fixed: `/dev/bus/usb/*` is among the nodes udev-check guards. A USB node's own attributes
count, so a rule that names them is followed. Tests: `test_ri3_udev_check_stops_a_rule_that_gives_a_usb_node_back` (4),
`test_ri3_a_later_rule_gives_the_usb_node_back_in_the_model`; control `test_ri3_control_udev_check_lets_usb_rules_before_the_file_be` (3).

**RI-4 (a rule or hardware database entry before the file changes what it reads).** Fixed: udev-check stops a rule read before the file, and
any hardware database entry, that sets `ID_INPUT_JOYSTICK`, takes away `ID_INPUT_KEY`, `ID_INPUT_KEYBOARD` or `ID_INPUT_MOUSE`, sets
`ID_USB_INTERFACES`, or imports what may do so. The 14 such lines of systemd v262.2's own `60-input-id.hwdb` were read and are listed
(`KNOWN_HWDB`; [base-like run](udev-check-base-like-review.txt)). Clearing the touch and tablet properties is not followed: libwacom does
that on purpose (residual in KI-107). Tests: `test_ri4_udev_check_stops_a_rule_that_changes_what_the_file_reads` (8),
`test_ri4_a_keyboard_called_a_game_controller_keeps_its_access_in_the_model`, `test_ri4_udev_check_stops_a_hardware_database_entry_that_changes_what_the_file_reads` (5);
controls `test_ri4_control_udev_check_lets_harmless_settings_be` (5), `test_ri4_control_systemds_own_hardware_database_passes`.

**RI-5 (touchpads, tablets, touchscreens).** Covered: the rule also takes event and mouse nodes with `ID_INPUT_POINTINGSTICK`,
`ID_INPUT_TOUCHPAD`, `ID_INPUT_TOUCHSCREEN`, `ID_INPUT_TABLET` or `ID_INPUT_TABLET_PAD`, unless `ID_INPUT_JOYSTICK=1`. Read: gamescope
opens input through a wlroots session (logind); Steam's DualSense touchpad comes through the controller's hidraw node, which stays. Not read:
wlroots itself, KWin, OpenTabletDriver (D-075 alternative (9)). Tests: `test_ri5_pointer_nodes_lose_the_tag_and_controllers_and_sensors_keep_it`
(5 cases; 3 control cases: motion sensors, a controller, a touchpad that is a controller). The changed test
`test_the_rule_is_read_after_the_base_and_before_the_helper` now asks for eight property lines.

**RI-6 (input-remapper's reader-service pipes in `/tmp`).** Recorded as [KI-110](../../docs/known-issues.md) (THEORETICAL, read in 2.2.1), in
D-076's consequences, and in the [input-remapper draft](upstream-drafts/input-remapper-dbus.md). The image does not change. Rated medium after a
second reading of `reader_service.py` and `reader_client.py`: the service reads any device whose name arrives on the commands pipe, for up to 15
minutes, and the GUI's pipes are open to every program of the person's account, not only to an account that makes the folder first.

**The planted fault that no test caught (the Keypad usage).** `test_the_helper_counts_a_keypad_collection_as_a_keyboard` (2 cases: a Keypad
collection whose keys are on the Button page, and the same usage in four bytes). They pass on `b0cfa60`, whose helper is right, and fail when
`0x07` is dropped from `KEYBOARD_USAGES` ([planted faults](planted-faults.txt)).

**The nit (controls counted as failing on the old code).** Of the 53 that [tests-on-old.txt](tests-on-old.txt) counts, 12 failed only because
the rule file was missing; with a file that holds only a comment, 41 fail ([recount](tests-on-old-recount.txt)). The record and E-154 now
say so.

**Counts.** 54 new test cases: 29 fail on `b0cfa60`, 23 are controls, 2 are the Keypad cases; one changed test also fails on `b0cfa60`.
Planted faults: 53 (22 new), all caught ([output](planted-faults.txt)). Whole suite: 3810 passed, 64 skipped ([output](whole-suite.txt)).
