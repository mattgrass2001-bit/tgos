"""The picture of the start and the question for a disk's password (packaging/look/draw/boot.py, the theme tgos of Plymouth).

Plymouth itself has drawn them in a small virtual PC (evidence/start-picture); here is what a change could break without anybody seeing it before the next start: a file that Plymouth
needs is missing, a picture has another size than the places that are written into the theme, a text can't be read on black, or the initramfs keeps the old letters."""
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from test_look import LOOK, program

THEME = LOOK / "files/usr/share/plymouth/themes/tgos"
MODULE = LOOK / "files/usr/lib/dracut/modules.d/46tgos-look/module-setup.sh"
sys.path.insert(0, str(LOOK / "draw"))
NAMES = 26547                                       # how wide the picture with the layouts' names is
SHIELD = ([0, 0, 0, 0, 0, 0, 0, 0, 0, 0],           # how much of each 9 by 9 points it covers, in tenths
          [0, 0, 2, 6, 9, 9, 6, 2, 0, 0],
          [0, 3, 10, 10, 10, 10, 10, 10, 3, 0],
          [0, 3, 10, 10, 10, 10, 6, 10, 3, 0],
          [0, 3, 10, 6, 10, 4, 5, 10, 3, 0],
          [0, 3, 10, 5, 1, 4, 10, 10, 3, 0],
          [0, 0, 9, 10, 7, 10, 10, 9, 0, 0],
          [0, 0, 4, 10, 10, 10, 10, 4, 0, 0],
          [0, 0, 0, 3, 9, 9, 3, 0, 0, 0],
          [0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
boot, colors, check = program(LOOK / "draw/boot.py"), program(LOOK / "draw/colors.py"), program(LOOK / "check.py")


def png(path):
    """Width, height and the rows of a picture with 8 bits for red, green, blue and alpha."""
    data = path.read_bytes()
    width, height, depth, kind, _, _, interlace = struct.unpack(">IIBBBBB", data[16:29])
    assert (depth, kind, interlace) == (8, 6, 0), f"{path.name}: another kind of PNG than Plymouth was tried with"
    at, packed, kind = 8, b"", b""
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        assert zlib.crc32(data[at + 4:at + 8 + size]) == struct.unpack(">I", data[at + 8 + size:at + 12 + size])[0], f"{path.name} is damaged: Plymouth would show plain text"
        packed += data[at + 8:at + 8 + size] if kind == b"IDAT" else b""
        at += size + 12
    assert kind == b"IEND", f"{path.name} is cut short"
    flat, rows, last = zlib.decompress(packed), [], bytes(4 * width)
    for y in range(height):
        how, row = flat[y * (4 * width + 1)], bytearray(flat[y * (4 * width + 1) + 1:(y + 1) * (4 * width + 1)])
        for i in range(len(row)) if how else ():
            left, up, corner = row[i - 4] if i > 3 else 0, last[i], last[i - 4] if i > 3 else 0
            guess = left + up - corner
            row[i] = (row[i] + (0, left, up, (left + up) // 2, min((left, up, corner), key=lambda x: abs(guess - x)))[how]) & 255
        rows.append([tuple(row[i:i + 4]) for i in range(0, len(row), 4)])
        last = bytes(row)
    return width, height, rows


def on_black(pixel):
    return tuple(round(c * pixel[3] / 255) for c in pixel[:3])


def filled(rows):
    """The box around all that is not clear: left, top, right, bottom."""
    ys = [y for y, row in enumerate(rows) if any(p[3] for p in row)]
    xs = [x for row in rows for x, p in enumerate(row) if p[3]]
    return (min(xs), ys[0], max(xs) + 1, ys[-1] + 1) if ys else None


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    out = tmp_path_factory.mktemp("tgos")
    subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/boot.py", out], check=True)
    return out


def settings():
    """The theme's file as Plymouth reads it: [group] and key=value."""
    group, out = None, {}
    for line in (THEME / "tgos.plymouth").read_text().splitlines():
        if line.startswith("["):
            group = out.setdefault(line.strip("[]"), {})
        elif line and not line.startswith("#"):
            key, _, value = line.partition("=")
            group[key] = value
    return out


def hexed(name):
    return tuple(int(colors.DARK[name][i:i + 2], 16) for i in (0, 2, 4))


def light(color):
    parts = [c / 255 for c in color]
    parts = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in parts]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def contrast(one, two):
    a, b = sorted((light(one), light(two)), reverse=True)
    return (a + .05) / (b + .05)


def test_plymouth_finds_every_picture_that_it_can_not_do_without(drawn):
    names = {f.name for f in drawn.iterdir()} | {f.name for f in THEME.iterdir()}
    # without lock.png, entry.png or bullet.png the plug-in gives up and Plymouth shows plain text (tried in evidence/start-picture)
    assert {"tgos.plymouth", "watermark.png", "lock.png", "entry.png", "bullet.png", "capslock.png", "keyboard.png", "keymap-render.png"} <= names
    assert not {f.name for f in drawn.iterdir()} & {f.name for f in THEME.iterdir()}, "a picture that the build draws is kept as well: one of the two would be out of date some day"
    frames = sorted(n for n in names if n.startswith("throbber-"))
    assert frames == [f"throbber-{i:04}.png" for i in range(1, boot.FRAMES + 1)], "Plymouth plays them in the order of their names"


def test_the_build_draws_the_pictures_again_in_the_same_way(drawn, tmp_path):
    subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/boot.py", tmp_path], check=True)
    assert {f.name: f.read_bytes() for f in tmp_path.iterdir()} == {f.name: f.read_bytes() for f in drawn.iterdir()}, "the initramfs would be another one at every build"
    assert sum(f.stat().st_size for f in drawn.iterdir()) < 100_000, "these pictures are in the initramfs of every start"


def test_the_shield_and_the_line_stand_where_the_loading_picture_has_them(drawn):
    """Splash.qml comes after them: the same shield of 90 in the middle, the same line 99 below it."""
    qml = (LOOK / "files/usr/share/plasma/look-and-feel/org.tgos.dark.desktop/contents/splash/Splash.qml").read_text()
    unit = 18                                       # Kirigami's, with letters of 10 points
    size, gap, long = (int(re.search(pattern, qml)[1]) * unit for pattern in (r"size: Kirigami.Units.gridUnit \* (\d+)", r"topMargin: Kirigami.Units.gridUnit \* (\d+)", r"width: Kirigami.Units.gridUnit \* (\d+)"))
    assert (size, size // 2 + gap, long, int(re.search(r"\bheight: (\d+)\n", qml)[1])) == (boot.SHIELD, boot.BELOW, boot.LINE, boot.THICK)
    width, height, rows = png(drawn / "watermark.png")
    assert (width, height) == (boot.SHIELD, boot.SHIELD)
    left, top, right, bottom = filled(rows)
    assert abs(left - (width - right)) <= 1 and abs(top - (height - bottom)) <= 1, "it is not in the middle of its picture"
    width, height, rows = png(drawn / "throbber-0030.png")
    assert (width, height) == (boot.LINE, boot.ROOM) and height % 2 == 0
    assert filled(rows) == (0, height // 2 + boot.BELOW, width, height // 2 + boot.BELOW + boot.THICK)


def test_the_shield_is_bright_and_has_its_shape(drawn):
    """The lab's case finds the shield by comparing the screen with what boot.py draws, so a shield that nobody can see has to fail here. The map is the shield as it was agreed on, in tenths of each 9 by 9 points."""
    width, height, rows = png(drawn / "watermark.png")
    assert max((p for row in rows for p in row), key=lambda p: p[3]) == (*hexed("text"), 255) and contrast(hexed("text"), (0, 0, 0)) > 12
    assert {p[:3] for row in rows for p in row if p[3]} == {hexed("text")}
    tenths = [[round(sum(rows[y][x][3] for y in range(top, top + 9) for x in range(left, left + 9)) / 81 / 25.5) for left in range(0, 90, 9)] for top in range(0, 90, 9)]
    off = [(x, y, tenths[y][x], SHIELD[y][x]) for y in range(10) for x in range(10) if abs(tenths[y][x] - SHIELD[y][x]) > 1]
    assert not off, tenths


def test_a_picture_of_the_line_is_little_work(drawn):
    """Plymouth reads every picture of the line before it shows anything, and on a screen with a scale of 2 it works through every point that is not clear, thirty times a second. So the pictures are as low
    as they can be, and only the line itself is not clear (measured: evidence/start-picture)."""
    points = 0
    for f in sorted(drawn.glob("throbber-*.png")):
        width, height, rows = png(f)
        points += width * height
        assert {y for y, row in enumerate(rows) if any(p[3] for p in row)} == set(range(height // 2 + boot.BELOW, height // 2 + boot.BELOW + boot.THICK)), f.name
    assert points <= 2_000_000


def test_a_message_never_stands_on_the_question(drawn):
    """Plymouth sets a message 10 below the picture of a progress that it shows last: a clear one, which ends below the words, the field and the name of the layout."""
    width, height, rows = png(drawn / "progress-1.png")
    assert width == 1 and height == 2 * boot.MESSAGE and not any(p[3] for row in rows for p in row)
    keyboard = png(THEME / "keymap-render.png")[1]
    words = 22                                      # a line of 13 points in Adwaita Sans, as measured
    assert boot.MESSAGE + 10 >= boot.FIELD_BELOW + boot.HIGH + 16 + words + keyboard // 2 + keyboard + 4, "the field, 16 clear, one line of words, half a line, and the name of the layout"


def test_the_line_runs_evenly_and_starts_again_without_a_jump(drawn):
    """The bright piece only goes to the right, never further than a finger's width at once. What leaves at the right comes in at the left, so the line never looks empty or stopped, in no picture."""
    middle, whole, places = boot.ROOM // 2 + boot.BELOW + 1, light(hexed("text")), []
    for i in range(1, boot.FRAMES + 1):
        row = [on_black(p) for p in png(drawn / f"throbber-{i:04}.png")[2][middle]]
        lit = [x for x, c in enumerate(row) if light(c) > whole / 2]
        assert boot.RUN - 5 <= len(lit) <= boot.RUN + 1, (i, len(lit))
        breaks = [b for a, b in zip(lit, lit[1:]) if b != a + 1]
        assert len(breaks) <= 1 and (not breaks or (lit[0] <= 1 and lit[-1] >= boot.LINE - 2)), (i, lit)
        places.append(breaks[0] if breaks else lit[0])              # where the piece begins
    assert places[0] <= 2, "it starts at the left edge"
    steps = [(b - a) % boot.LINE for a, b in zip(places, places[1:] + places[:1])]
    assert max(steps) <= 6 and min(steps) >= 1 and sum(steps) == boot.LINE, steps


def test_the_field_for_the_password(drawn):
    """280 by 36 like the field of the sign-in page, its middle where the line was, and the letters typed into it are dots in its middle."""
    width, height, rows = png(drawn / "entry.png")
    # Plymouth sets lock.png directly left of it, and centers the two together: one field, with a lock that stands there also when Plymouth loses the words of the question
    lock, tall, locked = png(drawn / "lock.png")
    assert (lock, tall) == (boot.LOCK, height)
    rows, width = [a + b for a, b in zip(locked, rows)], lock + width
    left, top, right, bottom = filled(rows)
    assert (left, right) == (0, boot.FIELD) == (0, width) and bottom - top == boot.HIGH == 36
    assert [on_black(p) for p in rows[top + 1][lock - 3:lock + 3]] == [on_black(rows[top + 1][width // 2])] * 6, "no seam between the two"
    shape = {(x, y) for y in range(top + 4, bottom - 4) for x in range(4, lock) if light(on_black(rows[y][x])) > light(hexed("mute")) / 2}
    assert len(shape) > 25 and min(x for x, _ in shape) >= 12 and max(x for x, _ in shape) <= lock - 6 and contrast(hexed("mute"), on_black(rows[top + 5][width // 2])) >= 4.5
    middle = height / 2
    assert top - middle == boot.FIELD_BELOW and abs((top + bottom) / 2 - middle - boot.BELOW) <= 2
    assert height - bottom + 10 == 16, "Plymouth sets the words 10 below the picture"
    ring, inside = on_black(rows[(top + bottom) // 2][0]), on_black(rows[(top + bottom) // 2][width // 2])
    assert ring == hexed("focus") and contrast(ring, inside) >= 3
    step, high, dots = png(drawn / "bullet.png")
    assert high == height, "Plymouth sets the middle of a dot on the middle of the field's picture"
    l, t, r, b = filled(dots)
    assert abs((t + b) / 2 - (top + bottom) / 2) <= .5 and r - l == boot.DOT and r <= step
    assert l >= 3 and step - r >= 3, "the first dot never touches the lock"
    assert contrast(on_black(dots[(t + b) // 2][step // 2]), inside) >= 12


@pytest.mark.parametrize("name, color", [("keymap-render.png", "mute"), ("capslock.png", "warn")])
def test_the_pictures_with_letters_can_be_read(name, color):
    width, height, rows = png(THEME / name)
    assert height == 20 and width == {"keymap-render.png": NAMES, "capslock.png": 124}[name], "the places of the names are written into Plymouth: a narrower picture lacks the last ones"
    most = max((p for row in rows for p in row), key=lambda p: p[3])
    assert most == (*hexed(color), 255) and contrast(most[:3], (0, 0, 0)) >= 4.5


def test_the_colors_in_the_theme_are_the_ones_of_the_look():
    two = settings()["two-step"]
    assert two["ProgressBarForegroundColor"] == "0x" + colors.DARK["text"]
    assert two["ProgressBarBackgroundColor"] == "0x" + "".join(f"{round(c * boot.REST):02x}" for c in hexed("text"))
    assert {two["BackgroundStartColor"], two["BackgroundEndColor"]} == {"0x000000"}, "the pictures are drawn for black"
    assert "UseFirmwareBackground" not in "".join(k for g in settings().values() for k in g), "the logo of the mainboard's maker would stand behind the shield"


def test_the_theme_says_where_the_pictures_are_and_where_they_stand():
    """Every one of these gives another start with a wrong value, and Plymouth says nothing: the old picture, plain text, or a message on top of the question (tried in evidence/start-picture)."""
    groups = settings()
    two = groups["two-step"]
    assert groups["Plymouth Theme"]["ModuleName"] == "two-step" and two["ImageDir"] == "/usr/share/plymouth/themes/tgos"
    middle = [two[f"{what}{way}Alignment"] for what in ("Watermark", "", "Dialog") for way in ("Horizontal", "Vertical")] + [two["TitleHorizontalAlignment"], two["ProgressBarHorizontalAlignment"]]
    assert middle == [".5"] * 8, "the pictures are drawn for the middle of the screen"
    assert two["MessageBelowAnimation"] == "true" and two["Transition"] == "none"
    # Plymouth 26.134 loses words that are narrower than an eighth of the screen (KI-661): with 13 points "Please enter LUKS2 token PIN" stands on a screen of 1920, with 10 it does not (seen in evidence/start-picture)
    assert two["Font"] == "Adwaita Sans 13"


def test_every_way_of_starting_and_stopping_has_words_where_it_takes_long():
    groups = settings()
    long = "updates", "system-upgrade", "firmware-upgrade", "system-reset"
    assert set(groups) == {"Plymouth Theme", "two-step", "boot-up", "shutdown", "reboot", *long}
    # without this Plymouth takes the pictures of the line for an end that is played once, and the line is gone for the rest of the way
    assert {groups[name]["UseEndAnimation"] for name in ("boot-up", "shutdown", "reboot", *long)} == {"false"}
    # the base's own words, which Plymouth has in many languages
    assert [groups[name]["Title"] for name in long] == ["Installing Updates...", "Upgrading System...", "Upgrading Firmware...", "Resetting System..."]
    for name in long:
        assert groups[name]["SubTitle"] == "Do not turn off your computer" and groups[name]["UseProgressBar"] == groups[name]["ProgressBarShowPercentComplete"] == "true"


@pytest.mark.parametrize("high", [600, 768, 800, 1080, 1200, 1440, 1600, 2160])
def test_the_bar_of_an_update_never_touches_the_shield_or_the_words(high):
    """Plymouth places the bar and the title by a share of the screen's height only: the bar is where the line is on a screen of 1080, and elsewhere near it."""
    two = settings()["two-step"]
    bar = int(float(two["ProgressBarVerticalAlignment"]) * (high - int(two["ProgressBarHeight"])))
    title = int(float(two["TitleVerticalAlignment"]) * (high - 80)) + 10       # as measured at 600 and 1080 lines with .7 and .74: Plymouth places the title and the sentence as one block of 80
    assert int(two["ProgressBarWidth"]) == boot.LINE and int(two["ProgressBarHeight"]) == boot.THICK
    assert bar >= high / 2 + boot.SHIELD / 2 + 8 and title >= bar + boot.THICK + 31 + 6 and title + 70 < high, "the shield, the bar, the share in percent 10 below it, the title, the sentence"
    assert high != 1080 or bar == 540 + boot.BELOW


# --- what the build asks the base for ------------------------------------------------------------------------------------------------------------------------------

DEFAULTS = "[Daemon]\nTheme=tgos\nShowDelay=0\nDeviceTimeout=15\nUseSimpledrmNoLuks=1\n"


@pytest.fixture
def base(tmp_path):
    """What check.py reads, as in the base of 2026-12-24."""
    for name, text in {
        "usr/bin/plymouthd": "", "usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf": "", "usr/share/plymouth/plymouthd.defaults": DEFAULTS, "etc/plymouth/plymouthd.conf": "#[Daemon]\n#Theme=fade-in\n",
        "usr/lib64/plymouth/two-step.so": "\0".join([k for g in settings().values() for k in g] + list(settings()) + list(check.PICTURES["two-step"][1])),
        "usr/lib64/libply-splash-graphics.so.5": "\0".join(check.PICTURES["libply-splash-graphics"][1]),
        **{f"{check.THEME}/{name}": "" for name in ("throbber-0001.png", "progress-1.png", "watermark.png", "lock.png", "entry.png", "bullet.png", "capslock.png", "keyboard.png", "keymap-render.png")},
        **{name: "" for name in (*check.UNITS, "usr/lib/systemd/system/systemd-ask-password-console.path")}, "usr/libexec/plymouth/plymouth-populate-initrd": "ln -s x $INITRDDIR/usr/share/fonts/Plymouth.ttf",
        "usr/share/plymouth/themes/tgos/tgos.plymouth": (THEME / "tgos.plymouth").read_text(), "usr/share/plymouth/themes/spinner/keymap-render.png": "names",
    }.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    return tmp_path


def test_a_base_with_another_plymouth_stops_the_build(base, monkeypatch):
    monkeypatch.setattr(check, "LAYOUTS", __import__("hashlib").sha256(b"names").hexdigest())
    assert check.start(base) == []
    for name, old, new, said in (
        ("usr/share/plymouth/plymouthd.defaults", "Theme=tgos", "Theme=bgrt", "plymouthd.defaults"), ("usr/share/plymouth/plymouthd.defaults", "ShowDelay=0", "", "ShowDelay"),
        ("usr/share/plymouth/plymouthd.defaults", "DeviceTimeout=15", "", "DeviceTimeout"), ("usr/share/plymouth/plymouthd.defaults", "UseSimpledrmNoLuks=1", "", "UseSimpledrmNoLuks"),
        ("usr/share/plymouth/plymouthd.defaults", "ShowDelay=0", "ShowDelay=0\nUseSimpledrm=1", "graphics driver"),
        ("usr/lib64/plymouth/two-step.so", "throbber-", "x", "throbber-"), ("usr/lib64/plymouth/two-step.so", "firmware-upgrade", "x", "firmware-upgrade"),
        ("usr/lib64/libply-splash-graphics.so.5", "entry.png", "x", "entry.png"), ("usr/share/plymouth/themes/tgos/tgos.plymouth", "ModuleName=two-step", "ModuleName=twostep", "plug-in"),
        ("usr/share/plymouth/themes/tgos/tgos.plymouth", "ImageDir=/usr/share/plymouth/themes/tgos", "ImageDir=/usr/share/plymouth/themes/spinner", "plug-in"), ("etc/plymouth/plymouthd.conf", "#Theme", "Theme", "plymouthd.conf"),
        ("usr/lib64/plymouth/two-step.so", "MessageBelowAnimation", "x", "MessageBelowAnimation"), ("usr/share/plymouth/themes/spinner/keymap-render.png", "names", "more", "layouts"),
        ("usr/libexec/plymouth/plymouth-populate-initrd", "Plymouth.ttf", "Font.ttf", "font")):
        file, before = base / name, (base / name).read_text()
        file.write_text(before.replace(old, new))
        assert len(gone := check.start(base)) == 1 and said in gone[0], (name, gone)
        file.write_text(before)
    for name in f"{check.THEME}/lock.png", f"{check.THEME}/throbber-0001.png", *check.UNITS, "usr/lib/systemd/system/systemd-ask-password-console.path":
        (base / name).unlink()
        assert len(gone := check.start(base)) == 1 and Path(name).name[:9] in gone[0], (name, gone)
        (base / name).touch()
    (base / "usr/bin/plymouthd").unlink()
    assert "Plymouth" in check.start(base)[0]


def archive(files):
    """A cpio archive (newc) as dracut writes it: {name: bytes, or a string for a link}."""
    out = b""
    for n, (name, data) in enumerate([*files.items(), ("TRAILER!!!", b"")]):
        body, mode = (data.encode(), 0o120777) if isinstance(data, str) else (data, 0o100644)
        out += b"070701" + b"".join(b"%08x" % v for v in (n + 1, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(name) + 1, 0)) + name.encode() + b"\0"
        out += b"\0" * (-len(out) % 4) + body
        out += b"\0" * (-len(out) % 4)
    return out


def test_the_build_reads_the_picture_back_from_the_initramfs(base, tmp_path):
    """dracut ends with 0 also when one of its modules has failed, so what is missing in the archive has to stop the build here."""
    (base / "usr/lib/tgos").mkdir(parents=True)
    (base / "usr/lib/tgos/src").symlink_to(LOOK.parents[1] / "src")
    noto, mono = "usr/share/fonts/google-noto/NotoSans-Regular.ttf", "usr/share/fonts/google-noto/NotoSansMono-Regular.ttf"
    same = [str(f.relative_to(base)) for f in (base / check.THEME).iterdir()] + [check.DEFAULTS, check.LETTERS, *check.UNITS]
    good = {name: (base / name).read_bytes() for name in same} | {f"usr/lib/modules/7.3.9/kernel/drivers/gpu/drm/{name}": b"" for name in ("amd/amdgpu/amdgpu.ko.xz",)} | {
        name: b"" for name in ("usr/bin/bash", "usr/bin/rm", "usr/bin/sleep", "usr/bin/systemctl", "usr/lib64/plymouth/two-step.so", "usr/lib64/plymouth/label-freetype.so", "usr/lib64/plymouth/renderers/drm.so", "usr/bin/plymouthd", "usr/lib/systemd/system/systemd-ask-password-console.path", noto, mono)} | {
        check.LINK: "/" + check.LETTERS, "usr/share/fonts/Plymouth-monospace.ttf": "/" + mono}
    image = tmp_path / "initramfs.img"

    def missing(files):
        image.write_bytes(archive(files))
        said = subprocess.run([sys.executable, "-I", "-B", LOOK / "check.py", "initramfs", base, image], capture_output=True, text=True)
        assert (said.returncode == 0) == ("lacks" not in said.stderr) and "Traceback" not in said.stderr, said.stderr
        return said.stderr
    assert missing(good) == ""
    for name in good:
        if name != noto:                                # the base's font may stay or go; what one of Plymouth's links leads to may not
            assert ("driver" if "/drm/" in name else Path(name).name.partition(".")[0]) in missing({k: v for k, v in good.items() if k != name}) or name == mono and "monospace" in missing({k: v for k, v in good.items() if k != name}), name
    for name in same:
        assert Path(name).name in missing({**good, name: b"other"}), name
    assert "Plymouth.ttf as a link" in missing({**good, check.LINK: "/" + noto}) and "Plymouth.ttf as a link" in missing({**good, check.LINK: b"the font itself"})


def test_build_sh_asks_for_it_whenever_the_theme_is_there():
    text = (LOOK.parents[1] / "image/build/build.sh").read_text()
    assert re.search(r'if \[\[ -e /usr/share/plymouth/themes/tgos \]\] &&\n   ! python3 -I -B "\$CTX/packaging/look/check.py" initramfs / "\$\(tail -n 1 "\$REPORT_DIR/initramfs-tgos.txt"', text)
    assert text.index("build-initramfs.sh\" 2>") < text.index("check.py\" initramfs") < text.index("rm -rf /var/tmp/tgos-initramfs\n")


def test_a_question_comes_back_as_text_when_plymouth_has_failed():
    """Seen in a small VM (evidence/start-picture): without these two files the screen stays black after a fault of plymouthd and nobody asks for the disk's password."""
    units = LOOK / "files/usr/lib/systemd/system"
    assert "\n[Unit]\nOnFailure=tgos-text-question.service\n" in (units / "plymouth-start.service.d/50-tgos-question.conf").read_text()
    question, text = (units / "tgos-text-question.service").read_text(), (units / "tgos-text-screen.service").read_text()
    assert re.findall(r"(?m)^ExecStart=(.*)$", question) == ["/usr/libexec/tgos/text-question"]
    # a unit with a terminal of its own sets the screen back even when a condition of it is false, so the one that decides has none
    assert "TTY" not in question and "StandardInput" not in question and "\nTTYPath=/dev/tty1\nTTYReset=yes\nStandardInput=tty-force\n" in text
    assert all("\nDefaultDependencies=no\n" in t and "[Install]" not in t for t in (question, text))
    words, = re.findall(r"(?m)^ExecStart=(.*)$", text)
    assert words == r"""/usr/bin/bash -c 'echo >/dev/tty2; printf "\\033[12;2]" >/dev/tty1; sleep 0.5; printf "\\033[12;1]\\033[H\\033[2J" >/dev/tty1'"""


@pytest.mark.parametrize("initramfs, active, asks", [
    (True, {}, True), (True, {"sysinit.target": "active"}, True), (False, {}, True), (False, {"sysinit.target": "active"}, False), (True, {"emergency.service": "activating"}, False),
    (True, {"dracut-emergency.service": "active"}, False), (False, {"rescue.service": "active"}, False), (True, {"emergency.service": "failed"}, True),
])
def test_it_asks_only_while_somebody_has_to_answer(tmp_path, initramfs, active, asks):
    """Never in the place of an emergency shell, and never over the screen of a system whose disks are open. With stand-ins for systemctl and the files."""
    (tmp_path / "pid").touch()
    if initramfs:
        (tmp_path / "initrd-release").touch()
    (tmp_path / "systemctl").write_text(f"""#!/bin/bash
echo "$*" >>{tmp_path}/said
[[ $1 == show ]] || exit 0
declare -A active=({' '.join(f'[{unit}]={state}' for unit, state in active.items())})
for unit in "${{@:4}}"; do echo "${{active[$unit]:-inactive}}"; echo; done
""")
    (tmp_path / "systemctl").chmod(0o755)
    text = (LOOK / "files/usr/libexec/tgos/text-question").read_text()
    assert text.count("/etc/initrd-release") == text.count("rm -f /run/plymouth/pid") == 1
    program = tmp_path / "text-question"
    program.write_text(text.replace("/etc/initrd-release", f"{tmp_path}/initrd-release").replace("/run/plymouth/pid", f"{tmp_path}/pid"))
    subprocess.run(["bash", program], env={"PATH": f"{tmp_path}:/usr/bin:/bin"}, check=True)
    said = (tmp_path / "said").read_text().splitlines()
    assert said[1:] == (["start tgos-text-screen.service", "--no-block --job-mode=fail start systemd-ask-password-console.path"] if asks else []) and (tmp_path / "pid").exists() != asks


def test_install_makes_it_the_picture_of_the_start(tmp_path):
    defaults = tmp_path / "usr/share/plymouth/plymouthd.defaults"
    defaults.parent.mkdir(parents=True)
    defaults.write_text("# Distribution defaults\n" + DEFAULTS.replace("Theme=tgos", "Theme=bgrt"))
    subprocess.run([LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert defaults.read_text() == "# Distribution defaults\n" + DEFAULTS
    assert all((tmp_path / name).is_file() for name in check.UNITS)
    there = {f.name for f in (tmp_path / "usr/share/plymouth/themes/tgos").iterdir()}
    assert {"tgos.plymouth", "watermark.png", "entry.png", "keymap-render.png", "throbber-0060.png"} <= there


@pytest.mark.parametrize("old", ["/usr/share/fonts/google-noto/NotoSans-Regular.ttf", "/usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf", None])
def test_the_initramfs_gets_the_letters_of_the_look(tmp_path, old):
    """dracut's module, run by bash with stand-ins for dracut's own functions."""
    new, root, init = "/usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf", tmp_path / "root", tmp_path / "init"
    for place, name in ((root, new), *((root, "/" + unit) for unit in check.UNITS), *([(init, old)] if old else [])):
        (place / name[1:]).parent.mkdir(parents=True, exist_ok=True)
        (place / name[1:]).write_text("letters")
    link = init / "usr/share/fonts/Plymouth.ttf"
    link.parent.mkdir(parents=True, exist_ok=True)
    if old:
        link.symlink_to(old)
    said = subprocess.run(["bash", "-euc", f'''derror() {{ echo "$*"; }}; inst_simple() {{ [[ -f {root}$1 ]] && mkdir -p {init}${{1%/*}} && cp {root}$1 {init}$1; }}
        initdir={init}; . {MODULE}; [ "$(depends)" = plymouth ]; install'''], capture_output=True, text=True)
    there = {str(f.relative_to(init)) for f in init.rglob("*") if f.is_file() and not f.is_symlink()}
    if old:
        assert said.returncode == 0, said
        assert str(link.readlink()) == new and there == {new[1:], old[1:], *check.UNITS}, "the base's font stays: another of Plymouth's links can lead to it"
    else:
        assert said.returncode == 1 and "Plymouth" in said.stdout and there == set(check.UNITS), "the way back to a question as text does not need the font"


@pytest.mark.parametrize("there", [True, False])
def test_dracut_takes_the_module_in_when_the_theme_is_there(tmp_path, there):
    if there:
        (tmp_path / "usr/share/plymouth/themes/tgos").mkdir(parents=True)
        (tmp_path / "usr/share/plymouth/themes/tgos/tgos.plymouth").touch()
    assert (subprocess.run(["bash", "-uc", f". {MODULE}; check"], env={"dracutsysrootdir": str(tmp_path), "PATH": "/usr/bin:/bin"}).returncode == 0) == there


def test_every_line_of_the_boot_menu_can_be_told_from_the_others_on_a_plain_text_screen():
    """The menu stays GRUB's text (D-124, D-525). A screen of 80 by 25 has room for 74 letters of a line and cuts the rest off (seen with the base's GRUB, evidence/start-picture)."""
    from tgos import bootentries
    names = "TGOS (Bazzite-based)", "TGOS 0.9.0 pre-release (Bazzite-based)"
    lines = [f"{name} (ostree:{n}){more}" for name in names for n in range(3) for more in ("", bootentries.TITLE_SUFFIX)] + [bootentries.KEY_ENTRY_TITLE, "UEFI Firmware Settings"]
    seen = [line[:74] for line in lines]
    assert len(set(seen)) == len(lines)
    assert all(line == whole for line, whole in zip(seen, lines) if "pre-release" not in whole), "a tested version's lines are whole"
    assert all("- General (developer)" in line for line, whole in zip(seen, lines) if whole.endswith(bootentries.TITLE_SUFFIX))
