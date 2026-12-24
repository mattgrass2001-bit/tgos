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
boot, colors, check = program(LOOK / "draw/boot.py"), program(LOOK / "draw/colors.py"), program(LOOK / "check.py")


def png(path):
    """Width, height and the rows of a picture with 8 bits for red, green, blue and alpha."""
    data = path.read_bytes()
    width, height, depth, kind, _, _, interlace = struct.unpack(">IIBBBBB", data[16:29])
    assert (depth, kind, interlace) == (8, 6, 0), f"{path.name}: another kind of PNG than Plymouth was tried with"
    at, packed = 8, b""
    while at < len(data):
        size = struct.unpack(">I", data[at:at + 4])[0]
        packed += data[at + 8:at + 8 + size] if data[at + 4:at + 8] == b"IDAT" else b""
        at += size + 12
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
    lit = [[(*on_black(p), 1.) if any(on_black(p)) else (0, 0, 0, 0.) for p in row] for row in rows]
    assert filled(lit) == (0, height // 2 + boot.BELOW, width, height // 2 + boot.BELOW + boot.THICK)


def test_the_first_picture_does_not_wait_long_for_the_others(drawn):
    """Plymouth reads every picture of the line before it shows anything, and a clear point costs it many times what a full one does. Only the shield's place may be clear: the line is drawn over the shield.
    Measured in a small VM without a processor of its own (evidence/start-picture): 3.4 s of its processor with high and clear pictures, 1.7 s with these, 1.1 s with the base's."""
    points = clear = 0
    for f in sorted(drawn.glob("throbber-*.png")):
        width, height, rows = png(f)
        points += width * height
        for y, row in enumerate(rows):
            for x, p in enumerate(row):
                place = abs(x + .5 - width / 2) < boot.SHIELD / 2 and abs(y + .5 - height / 2) < boot.SHIELD / 2
                assert (p[3] == 0) if place else (p[3] == 255), (f.name, x, y)
                clear += place
    assert points <= 2_000_000 and clear <= 500_000, (points, clear)


def test_a_message_never_stands_on_the_question(drawn):
    """Plymouth sets a message 10 below the picture of a progress that it shows last: a clear one, which ends below the words, the field and the name of the layout."""
    width, height, rows = png(drawn / "progress-1.png")
    assert width == 1 and height == 2 * boot.MESSAGE and not any(p[3] for row in rows for p in row)
    keyboard = png(THEME / "keymap-render.png")[1]
    assert boot.MESSAGE + 10 >= boot.FIELD_BELOW + boot.HIGH + 16 + 20 + keyboard, "the field, 16 clear, one line of words, and the name of the layout"


def test_the_line_runs_evenly_and_starts_again_without_a_jump(drawn):
    """The bright piece only goes to the right, never further than a finger's width at once, and it is gone when the pictures start again."""
    middle, shown = boot.ROOM // 2 + boot.BELOW + 1, []
    dim = tuple(round(c * boot.REST) for c in hexed("text"))
    for i in range(1, boot.FRAMES + 1):
        row = [on_black(p) for p in png(drawn / f"throbber-{i:04}.png")[2][middle]]
        lit = [x for x, c in enumerate(row) if max(abs(a - b) for a, b in zip(c, dim)) > 60]
        shown.append((min(lit), max(lit)) if lit else None)
    there = [s for s in shown if s]
    assert shown[0] is None or shown[0][1] < 4, "it starts at the left edge"
    assert shown[-1] is None or shown[-1][0] > boot.LINE - 4, "it has left at the right edge"
    steps = [b[1] - a[1] if b[1] < boot.LINE - 1 else b[0] - a[0] for a, b in zip(there, there[1:])]
    assert min(steps) >= 0 and max(steps) <= 7, steps


def test_the_field_for_the_password(drawn):
    """280 by 36 like the field of the sign-in page, its middle where the line was, and the letters typed into it are dots in its middle."""
    width, height, rows = png(drawn / "entry.png")
    left, top, right, bottom = filled(rows)
    assert (left, right) == (0, boot.FIELD) == (0, width) and bottom - top == boot.HIGH == 36
    middle = height / 2
    assert top - middle == boot.FIELD_BELOW and abs((top + bottom) / 2 - middle - boot.BELOW) <= 2
    assert height - bottom + 10 == 16, "Plymouth sets the words 10 below the picture"
    ring, inside = on_black(rows[(top + bottom) // 2][0]), on_black(rows[(top + bottom) // 2][width // 2])
    assert ring == hexed("focus") and contrast(ring, inside) >= 3
    step, high, dots = png(drawn / "bullet.png")
    assert high == height, "Plymouth sets the middle of a dot on the middle of the field's picture"
    l, t, r, b = filled(dots)
    assert abs((t + b) / 2 - (top + bottom) / 2) <= .5 and r - l == boot.DOT and r <= step
    assert l + step // 2 == boot.FIRST == 12, "Plymouth sets the first dot's picture half its width from the field's edge"
    assert contrast(on_black(dots[(t + b) // 2][step // 2]), inside) >= 12


@pytest.mark.parametrize("name, color", [("keymap-render.png", "mute"), ("capslock.png", "warn")])
def test_the_pictures_with_letters_can_be_read(name, color):
    width, height, rows = png(THEME / name)
    assert height == 20
    most = max((p for row in rows for p in row), key=lambda p: p[3])
    assert most == (*hexed(color), 255) and contrast(most[:3], (0, 0, 0)) >= 4.5


def test_the_colors_in_the_theme_are_the_ones_of_the_look():
    two = settings()["two-step"]
    assert two["ProgressBarForegroundColor"] == "0x" + colors.DARK["text"]
    assert two["ProgressBarBackgroundColor"] == "0x" + "".join(f"{round(c * boot.REST):02x}" for c in hexed("text"))
    assert {two["BackgroundStartColor"], two["BackgroundEndColor"]} == {"0x000000"}, "the pictures are drawn for black"
    assert "UseFirmwareBackground" not in "".join(k for g in settings().values() for k in g), "the logo of the mainboard's maker would stand behind the shield"


def test_every_way_of_starting_and_stopping_has_words_where_it_takes_long():
    groups = settings()
    assert set(groups) == {"Plymouth Theme", "two-step", "boot-up", "shutdown", "reboot", "updates", "system-upgrade", "firmware-upgrade", "system-reset"}
    for name in "updates", "system-upgrade", "firmware-upgrade", "system-reset":
        assert groups[name]["Title"] and groups[name]["SubTitle"] == "Keep your PC on" and groups[name]["UseProgressBar"] == "true"
    # the middle of the bar is where the line is, on a screen of 1080
    two = groups["two-step"]
    high = float(two["ProgressBarVerticalAlignment"]) * (1080 - int(two["ProgressBarHeight"]))
    assert abs(high - (540 + boot.BELOW)) <= 1.5 and int(two["ProgressBarWidth"]) == boot.LINE and int(two["ProgressBarHeight"]) == boot.THICK


# --- what the build asks the base for ------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def base(tmp_path):
    """What check.py reads, as in the base of 2026-12-24."""
    for name, text in {
        "usr/bin/plymouthd": "", "usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf": "", "usr/share/plymouth/plymouthd.defaults": "[Daemon]\nTheme=tgos\nShowDelay=0\n", "etc/plymouth/plymouthd.conf": "#[Daemon]\n#Theme=fade-in\n",
        "usr/lib64/plymouth/two-step.so": "\0".join(k for g in settings().values() for k in g), "usr/libexec/plymouth/plymouth-populate-initrd": "ln -s x $INITRDDIR/usr/share/fonts/Plymouth.ttf",
        "usr/share/plymouth/themes/tgos/tgos.plymouth": (THEME / "tgos.plymouth").read_text(), "usr/share/plymouth/themes/spinner/keymap-render.png": "names",
    }.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    return tmp_path


def test_a_base_with_another_plymouth_stops_the_build(base, monkeypatch):
    monkeypatch.setattr(check, "LAYOUTS", __import__("hashlib").sha256(b"names").hexdigest())
    assert check.start(base) == []
    for name, old, new, said in (
        ("usr/share/plymouth/plymouthd.defaults", "Theme=tgos", "Theme=bgrt", "plymouthd.defaults"), ("etc/plymouth/plymouthd.conf", "#Theme", "Theme", "plymouthd.conf"),
        ("usr/lib64/plymouth/two-step.so", "MessageBelowAnimation", "x", "MessageBelowAnimation"), ("usr/share/plymouth/themes/spinner/keymap-render.png", "names", "more", "layouts"),
        ("usr/libexec/plymouth/plymouth-populate-initrd", "Plymouth.ttf", "Font.ttf", "font")):
        file, before = base / name, (base / name).read_text()
        file.write_text(before.replace(old, new))
        assert len(gone := check.start(base)) == 1 and said in gone[0], (name, gone)
        file.write_text(before)
    (base / "usr/bin/plymouthd").unlink()
    assert "Plymouth" in check.start(base)[0]


def test_install_makes_it_the_picture_of_the_start(tmp_path):
    defaults = tmp_path / "usr/share/plymouth/plymouthd.defaults"
    defaults.parent.mkdir(parents=True)
    defaults.write_text("# Distribution defaults\n[Daemon]\nTheme=bgrt\nShowDelay=0\n")
    subprocess.run([LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert defaults.read_text() == "# Distribution defaults\n[Daemon]\nTheme=tgos\nShowDelay=0\n"
    there = {f.name for f in (tmp_path / "usr/share/plymouth/themes/tgos").iterdir()}
    assert {"tgos.plymouth", "watermark.png", "entry.png", "keymap-render.png", "throbber-0060.png"} <= there


@pytest.mark.parametrize("old", ["/usr/share/fonts/google-noto/NotoSans-Regular.ttf", "/usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf", None])
def test_the_initramfs_gets_the_letters_of_the_look(tmp_path, old):
    """dracut's module, run by bash with stand-ins for dracut's own functions."""
    new, root, init = "/usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf", tmp_path / "root", tmp_path / "init"
    for place, name in ((root, new), *([(init, old)] if old else [])):
        (place / name[1:]).parent.mkdir(parents=True, exist_ok=True)
        (place / name[1:]).write_text("letters")
    link = init / "usr/share/fonts/Plymouth.ttf"
    link.parent.mkdir(parents=True, exist_ok=True)
    if old:
        link.symlink_to(old)
    said = subprocess.run(["bash", "-euc", f'''derror() {{ echo "$*"; }}; inst_simple() {{ [[ -f {root}$1 ]] && mkdir -p {init}${{1%/*}} && cp {root}$1 {init}$1; }}
        initdir={init}; . {MODULE}; [ "$(depends)" = plymouth ]; install'''], capture_output=True, text=True)
    fonts = {str(f.relative_to(init)) for f in init.rglob("*") if f.is_file() and not f.is_symlink()}
    if old:
        assert said.returncode == 0, said
        assert str(link.readlink()) == new and fonts == {new[1:]}, "one font, and Plymouth's name leads to it"
    else:
        assert said.returncode == 1 and "Plymouth" in said.stdout


def test_every_line_of_the_boot_menu_can_be_told_from_the_others_on_a_plain_text_screen():
    """The menu stays GRUB's text (D-124, D-525). A screen of 80 by 25 has room for 74 letters of a line and cuts the rest off (seen with the base's GRUB, evidence/start-picture)."""
    from tgos import bootentries
    names = "TGOS (Bazzite-based)", "TGOS 0.9.0 pre-release (Bazzite-based)"
    lines = [f"{name} (ostree:{n}){more}" for name in names for n in range(3) for more in ("", bootentries.TITLE_SUFFIX)] + [bootentries.KEY_ENTRY_TITLE, "UEFI Firmware Settings"]
    seen = [line[:74] for line in lines]
    assert len(set(seen)) == len(lines)
    assert all(line == whole for line, whole in zip(seen, lines) if "pre-release" not in whole), "a tested version's lines are whole"
    assert all("- General (developer)" in line for line, whole in zip(seen, lines) if whole.endswith(bootentries.TITLE_SUFFIX))
