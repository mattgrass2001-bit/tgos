"""tools/kernel-words.py: does a new base's kernel still write the lines that TGOS reads? (E-815)"""
from __future__ import annotations

import gzip
import importlib.util
import lzma
import re
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest
from kernel_image import bzimage

from tgos import graphics, whygame

REPO = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path, loader=SourceFileLoader(name, str(path)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


K = load("kernel_words", REPO / "tools/kernel-words.py")
CRASH = load("crash_report", REPO / "image/files/usr/libexec/tgos/tgos-crash-report")


def base(tmp_path, *changed) -> Path:
    """An unpacked base whose kernel has every text but these."""
    folder = tmp_path / "root/usr/lib/modules/7.4.1-ogc1.fc45.x86_64"
    for name, texts in K.WORDS.items():
        data = b"\0".join(x.encode() for x in texts if x not in changed)
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(bzimage(None, extra=data) if name == "vmlinuz" else b"\x7fELF\0" + data)
    return tmp_path / "root"


def test_a_kernel_with_all_the_words(tmp_path, capsys):
    assert K.main([str(base(tmp_path))]) == 0
    many = sum(map(len, K.WORDS.values()))
    assert capsys.readouterr().out == f"kernel 7.4.1-ogc1.fc45.x86_64: {many} of the {many} texts on the list are there\n"


@pytest.mark.parametrize("name", list(K.WORDS))
def test_a_kernel_that_says_it_in_other_words(tmp_path, capsys, name):
    text = K.WORDS[name][0]
    assert K.main([str(base(tmp_path, text))]) == 1
    said = capsys.readouterr().out
    assert f"missing in {name.rpartition('/')[2]}: {text}" in said and "beside the old ones" in said


def test_what_cannot_be_read_is_no_good_news(tmp_path, capsys):
    assert K.main([]) == 2 and K.main([str(tmp_path)]) == 2
    root = base(tmp_path)
    (kernel,) = root.glob("usr/lib/modules/*/vmlinuz")
    kernel.write_bytes(b"MZ" + bytes(2000))
    assert K.main([str(root)]) == 2
    next(root.rglob("xe.ko")).unlink()
    assert K.main([str(root)]) == 2 and "kernels, not one" in capsys.readouterr().err


def test_packed_drivers_are_unpacked(tmp_path):
    root = base(tmp_path)
    for x, pack in zip([*root.rglob("*.ko")], (gzip.compress, lzma.compress, gzip.compress), strict=True):
        x.with_name(x.name + (".xz" if pack is lzma.compress else ".gz")).write_bytes(pack(x.read_bytes()))
        x.unlink()
    assert K.main([str(root)]) == 0


def written(text: str) -> str:
    """The line that the kernel makes of it."""
    return re.sub(r"%-?0?\d*(?:ll|l)?([usdxe])", lambda m: ("reset" if "GPU %s" in text else "gfx_0.0.0") if m[1] == "s" else "7", text.replace("%pe", "-ETIME"))


# These are read by tgos-crash-report.
SLEEP_AND_HEAT = {"evicting device resources failed": [p for p, why in CRASH.REFUSED if why == "card"], **{f"ERROR: System is going to shutdown due to GPU {x}W CTF!": [*CRASH.HEAT.values()] for x in "SH"}}
# What stands around some of these texts in a whole line, and which ones say something else than that a card stopped.
WHOLE = {"cancelling all in-flight rendering.": "GT0: 7 timed out, cancelling all in-flight rendering."}
READ_ELSEWHERE = {"Not enough memory for command submission!": (graphics.FULL,), "Failed to pin framebuffer: %pe": (graphics.FULL,), "page fault (src_id:%u ring:%u vmid:%u pasid:%u)": (graphics.FAULT,), "DMCUB error - collecting diagnostic data": (graphics.DMCUB,),
                  ", in %s [%d]": graphics.NAMED, " in %s [%d]": graphics.NAMED}


@pytest.mark.parametrize("name,text", [(n, x) for n, texts in K.WORDS.items() if n != "vmlinuz" for x in texts])
def test_every_text_in_the_list_is_one_that_tgos_reads(name, text):
    driver = name.split("/")[-1][:-3]
    if elsewhere := {**READ_ELSEWHERE, **SLEEP_AND_HEAT}.get(text):
        line = text.replace("%pe", "-ENOMEM").replace("[%d]", "[7]").replace("%s", "game.exe").replace("%u", "7")
        assert any(p.search(x) for p in elsewhere for x in (line, f"{driver} 0000:03:00.0: {line}"))
        return
    line = WHOLE.get(text, written(text))
    found = graphics.meaning(f"{driver} 0000:03:00.0: {'[drm] ' if driver != 'amdgpu' else ''}{line}")
    assert found and found[0] == driver, line


def test_the_kernels_own_words_are_the_ones_that_tgos_reads():
    texts = K.WORDS["vmlinuz"]
    assert set(CRASH.WENT_OFF) <= set(texts) and whygame.WOKE in texts
    # The lines about a sleep that failed and about heat, put together from the texts of the list as the kernel does it (KI-564)
    assert {"PM: suspend entry (%s)", "PM: suspend exit"} <= set(texts)
    for what, how, why in (("user space processes", "failed", "program"), ("user space processes", "aborted", "woken"), ("remaining freezable tasks", "aborted", "woken")):
        text = "Freezing %s %s after %d.%03d seconds"
        assert {what, text} <= set(texts) and CRASH.cause([f"{text % (what, how, 20, 3)} (1 tasks refusing to freeze, wq_busy=0):"]) == (why, "")
    for text, values in (("PM: failed to %s%s: error %d", ("suspend", " async noirq", -5)), ("PM: not prepared for power transition: code %d", -5)):
        assert text in texts and CRASH.cause([f"nvme 0000:01:00.0: {text % values}"]) == ("device", "nvme")
    assert {"reboot: HARDWARE PROTECTION %s (%s)", "Temperature too high"} <= set(texts) and any(p.fullmatch("reboot: HARDWARE PROTECTION %s (%s)" % ("shutdown", "Temperature too high")) for p in CRASH.HEAT.values())
    killed = next(x for x in texts if "Killed process" in x).replace("%s:", "Out of memory:", 1).replace("(%s)", "(a game.exe)").replace("%lu", "7").replace("%d", "7").replace("%u", "7")
    assert whygame.FULL.match(killed)["uid"] == "7" and whygame.KILLED.search(killed)
    begins, group, whose = (next(x for x in texts if x.startswith(start)).replace("%s", "a").replace("%d", "7") for start in ("oom-kill:constraint=", ",task_memcg=", ",task="))
    assert whygame.FULL_GROUP.match(f"{begins},nodemask=(null),cpuset=/,mems_allowed=0,global_oom{group}/x.scope{whose}")[2] == "7"
