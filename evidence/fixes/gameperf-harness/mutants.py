#!/usr/bin/env python3
"""Planted faults: change the harness in one place at a time and run its unit tests. A change that the tests do not
notice (a surviving mutant) means a test is missing.

usage: mutants.py [--only ID,ID] [--shard K/N] > mutants.txt   (about 20 minutes in one go; copies bench/ to a temporary
folder, never edits it. --shard 0/3, 1/3, 2/3 split the list so that three runs can go side by side.)
Each line: ID, killed or SURVIVED, the change. A change that could not be applied (the text is not there exactly once) is
reported as NOT APPLIED and counts as a failure of this script, not as a kill.
"""
from __future__ import annotations

import argparse
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
T = "bench/tgosbench/"
M = [
    # id, file, old, new, what it breaks
    ("F01", T + "frames.py", "COVERAGE_TOLERANCE = 0.03", "COVERAGE_TOLERANCE = 0.99", "a sampled log passes as per-frame"),
    ("F02", T + "frames.py", '"avg_fps": 1000.0 * n / total_ms,', '"avg_fps": sum(1000.0 / x for x in ft) / n,', "average fps as the mean of rates (MangoHud's own mistake)"),
    ("F03", T + "frames.py", "return sum(desc[:k]) / k", "return sum(desc[-k:]) / k", "mean of the FASTEST 1 % instead of the slowest"),
    ("F04", T + "frames.py", "DEFAULT_HITCH_FLOOR_MS = 20.0", "DEFAULT_HITCH_FLOOR_MS = 0.0", "no floor under the hitch rule"),
    ("F05", T + "frames.py", "DEFAULT_HITCH_FACTOR = 3.0", "DEFAULT_HITCH_FACTOR = 1.0", "every frame above the median is a hitch"),
    ("F06", T + "frames.py", "<= gap_s * 1000.0:", "<= 0:", "hitch frames in a row are not merged into one event"),
    ("F07", T + "frames.py", 'ev["lost_ms"] += x - median', 'ev["lost_ms"] += x', "time lost counts the whole frame, not the excess"),
    ("F08", T + "frames.py", "            last_end = t + x\n", "            last_end = t\n", "the gap between hitch frames is measured from the wrong end"),
    ("F09", T + "frames.py", "if acc >= trim_start_s * 1000.0:", "if acc > trim_start_s * 1000.0:", "off by one when trimming the start"),
    ("F10", T + "frames.py", "        if t <= 0:\n", "        if t < 0:\n", "a frame time of zero is kept"),
    ("F11", T + "frames.py", 'm["time_lost_pct"] = 100.0 * lost / total_ms', 'm["time_lost_pct"] = 100.0 * lost / n', "time lost divided by the wrong thing"),
    ("F12", T + "frames.py", 'm["hitch_events_per_min"] = len(events) / minutes if minutes else 0.0', 'm["hitch_events_per_min"] = float(len(events))', "events per minute not per minute"),
    ("F13", T + "frames.py", "if n < MIN_FRAMES:", "if n < 0:", "no warning for a log with few frames"),
    ("F14", T + "frames.py", "el.append(e / 1e6)         # ns -> ms", "el.append(e / 1e3)         # ns -> ms", "elapsed read in the wrong unit"),
    ("F15", T + "frames.py", "cov = (total_ms - ft[0]) / span if span > 0 else None", "cov = total_ms / span if span > 0 else None", "coverage counts the frame before the log started"),
    ("F16", T + "frames.py", 'if "frametime" in cols and "fps" in cols:', 'if "frametime" in cols:', "any header with frametime is accepted"),
    ("F17", T + "frames.py", "        if t is None or (have_el and e is None):\n            bad[\"not_a_number\"] += 1\n            continue\n", "", "rows that are not numbers are not dropped"),
    ("A01", T + "abtest.py", "if d >= obs - eps:", "if d > obs:", "the observed split is not counted in the permutation p"),
    ("A02", T + "abtest.py", "if n < 2 or m < 2:", "if n < 1 or m < 1:", "a p-value from one run"),
    ("A03", T + "abtest.py", "alpha = 0.05 / len(headline)", "alpha = 0.05", "no correction for four metrics"),
    ("A04", T + "abtest.py", "if sa[\"n\"] < min_runs or sb[\"n\"] < min_runs:", "if sa[\"n\"] < min_runs and sb[\"n\"] < min_runs:", "a verdict when only one group is large enough"),
    ("A05", T + "abtest.py", "noise = max(sa[\"cv_pct\"] or 0.0, sb[\"cv_pct\"] or 0.0, min_effect_pct)", "noise = max(sa[\"cv_pct\"] or 0.0, sb[\"cv_pct\"] or 0.0)", "no minimum effect"),
    ("A06", T + "abtest.py", "better = (delta > 0) == bool(higher_is_better)", "better = (delta > 0) != bool(higher_is_better)", "better and worse swapped"),
    ("A07", T + "abtest.py", 'out["overall"] = "mixed"', 'out["overall"] = "better"', "a mixed result is called better"),
    ("A08", T + "abtest.py", 'if any(x.startswith("too few") for x in v):', 'if False:', "too few runs gives a verdict"),
    ("A09", T + "abtest.py", "stray = [k for k in diff if not declared(k)]", "stray = []", "differences that nobody declared are accepted"),
    ("A10", T + "abtest.py", '"design:invocation", ', "", "the invocation id counts as a difference"),
    ("A11", T + "abtest.py", '    for k, v in (group.get("inherited_env") or {}).items():\n        flat[f"inherited_env:{k}"] = v\n', "", "the caller's own variables are not compared"),
    ("A12", T + "abtest.py", "if delta == 0 or d[\"p\"] is None or d[\"p\"] > alpha:", "if delta == 0 or d[\"p\"] is None:", "p is not looked at"),
    ("C01", T + "capture.py", '1024 ** ("kmgt".index(m.group(2)) + 1)', '1024 ** ("kmgt".index(m.group(2)))', "8G is 8M"),
    ("C02", T + "capture.py", "for lab in (labels if r % 2 else labels[::-1]):", "for lab in labels:", "variants are not reversed every second round"),
    ("C03", T + "capture.py", "autostart_log={max(1, warmup)}", "autostart_log={warmup}", "a warm-up of 0 means never log"),
    ("C04", T + "capture.py", "        env.pop(k)\n", "        pass\n", "the frame limiter variable stays in the game's environment"),
    ("C05", T + "capture.py", "    env.update(cache)\n    env.update(extra)\n", "    env.update(extra)\n    env.update(cache)\n", "the cold cache overrides what the person set"),
    ("C06", T + "capture.py", "if (root / MARKER).is_file() and root in base.parents:", "if root in base.parents:", "a cache folder is removed without the marker"),
    ("C07", T + "capture.py", "if (root / MARKER).is_file() and root in base.parents:", "if (root / MARKER).is_file():", "a folder outside the cache root is removed"),
    ("C08", T + "capture.py", "if ambient is not None and ambient <= requested:", "if ambient is not None and ambient >= requested:", "a loose ambient limit counts as the cap"),
    ("C09", T + "capture.py", '"-p", "MemorySwapMax=0", ', "", "swap is not capped"),
    ("C10", T + "capture.py", "    if not ok:\n        raise CapError", "    if False:\n        raise CapError", "a cap that failed its trial is used anyway"),
    ("C11", T + "capture.py", "os.killpg(pgid, signal.SIGTERM)", "os.kill(pgid, signal.SIGTERM)", "only the game is stopped, not what it started"),
    ("C12", T + "capture.py", "os.killpg(pgid, signal.SIGKILL)", "os.kill(pgid, signal.SIGKILL)", "the group is not killed when SIGTERM is ignored"),
    ("C13", T + "capture.py", "key=lambda p: -p.stat().st_size", "key=lambda p: p.stat().st_size", "the smallest log is used"),
    ("C14", T + "capture.py", 'if info.get("exit_code") in (-9, 137):', 'if info.get("exit_code") in (-15,):', "a kill is not reported"),
    ("C15", T + "capture.py", 'ok = [r for r in runs if r["ok"]]', "ok = runs", "a run without a log counts as a good run"),
    ("C16", T + "capture.py", "                remove_cache(base, cache_root)\n                live_caches.discard(base)\n", "                live_caches.discard(base)\n", "the cache directories are left behind"),
    ("C17", T + "capture.py", "extra={**spec[\"env\"], **vmap[lab]}, cache=cache_env)", "extra={**spec[\"env\"], **vmap[lab]}, cache={})", "the cold run does not get its fresh cache"),
    ("C18", T + "capture.py", 'or any(k.endswith(suffix) for suffix in _PATHLIKE):', "or False:", "paths of the caller's variables are recorded"),
    ("C19", T + "capture.py", "if any(mh_dir.glob(\"*_summary.csv\")):", "if False:", "the end of the log is not noticed"),
    ("S01", T + "setup_info.py", "if _KEEP_WORD.match(w) and not _UUID.search(w)]", "if not _UUID.search(w)]", "kernel words that nobody listed are written out"),
    ("S02", T + "setup_info.py", 'text = _MAC.sub("<mac>", _UUID.sub("<uuid>", text))', 'text = _MAC.sub("<mac>", text)', "UUIDs are not scrubbed"),
    ("S03", T + "setup_info.py", 'lvl = "PHYSICAL" if virt == "none" else ("VIRTUAL" if virt else "UNKNOWN")', 'lvl = "PHYSICAL" if virt else "UNKNOWN"', "a virtual machine is called PHYSICAL"),
    ("S04", T + "setup_info.py", "return min(limits) if limits else None", "return max(limits) if limits else None", "the loosest limit counts, not the tightest"),
    ("S05", T + "setup_info.py", 'if not setup.get("gpus"):\n        why.append', 'if False:\n        why.append', "no graphics card is not noticed"),
    ("S06", T + "setup_info.py", 'alts = [re.escape(h) + r"(?:[\\w.-]*[\\w-])?" for h in exact] + [_HOME.pattern]', "alts = [_HOME.pattern]",
     "the home folder itself is not removed"),
    # E-128 (the first PC run, and its two reviews): HOME is /home/NAME on TGOS, a resolved path is /var/home/NAME
    ("S06b", T + "setup_info.py", "for h in (home, os.path.realpath(home))", "for h in (home,)", "a home reached through a link is recorded"),
    ("S06c", T + "setup_info.py", 'alts = [re.escape(h) + r"(?:[\\w.-]*[\\w-])?" for h in exact] + [_HOME.pattern]',
     'alts = [_HOME.pattern] + [re.escape(h) + r"(?:[\\w.-]*[\\w-])?" for h in exact]',
     "the general pattern before HOME: a HOME below /home/GROUP keeps its name"),
    ("S06d", T + "setup_info.py", 'alts = [re.escape(h) + r"(?:[\\w.-]*[\\w-])?" for h in exact]', "alts = [re.escape(h) for h in exact]",
     "HOME /home/al cuts /home/alice to ~ice, and HOME-games keeps its tail"),
    ("S06e", T + "setup_info.py", '_NAME = r"[^/\\s:]*[^/\\s:\'\\",;()\\[\\]<>.]"', '_NAME = r"[^/\\s:]+"',
     "the punctuation after a home path is eaten"),
    ("S06f", T + "setup_info.py", '    text = _home_pattern().sub("~", text)\n', '    text = _HOME.sub("~", text)\n',
     "only the general pattern: a home outside /home is recorded"),
    ("S06g", T + "setup_info.py", "key=lambda h: (-len(h), h))", "key=lambda h: (len(h), h))",
     "the shorter form of HOME first: a HOME that resolves to its own parent keeps its name"),
    ("S06h", T + "setup_info.py", 'if h and len(h.rstrip("/")) > 1}', 'if h}', "HOME=/ cuts every path"),
    ("S06i", T + "setup_info.py", '_NAME = r"[^/\\s:]*[^/\\s:\'\\",;()\\[\\]<>.]"', '_NAME = r"[^/\\s:\'\\",;()\\[\\]<>]+"',
     "a home name with a quote or a bracket inside is cut there and its tail is recorded"),
    ("R05", T + "gpreport.py", "if setup_info.scrub(str(p)) != str(p) and setup_info.scrub(str(cwd)) == str(cwd):", "if False:",
     "run from / or /home, a relative path names the person"),
    ("R06", T + "gpreport.py", "if setup_info.scrub(str(p)) != str(p) and setup_info.scrub(str(cwd)) == str(cwd):",
     "if setup_info.scrub(str(p)) != str(p):", "run from the home, a path below it is written whole, not short"),
    ("B01", T + "boottime.py", '"min": 60.0', '"min": 1.0', "a minute counts as a second"),
    ("B02", T + "boottime.py", 'd["kernel_initrd_s"] = round(d["kernel_s"] + d.get("initrd_s", 0.0), 6)', 'd["kernel_initrd_s"] = d["kernel_s"]', "the initrd is left out"),
    ("B03", T + "boottime.py", "and not force:\n                raise ValueError(f\"boot", "and False:\n                raise ValueError(f\"boot", "a boot is recorded twice"),
    ("B04", T + "boottime.py", "        if diff and not force:", "        if False:", "boots of different setups share a group"),
    ("R01", T + "gpreport.py", "    if not comp[\"ok\"]:\n        res[\"overall\"] = \"not comparable\"", "    if False:\n        res[\"overall\"] = \"not comparable\"", "groups that differ are judged"),
    ("R02", T + "gpreport.py", 'res["cold_proven"] = bool(cold_files) and all((x or 0) > 0 for x in cold_files)', 'res["cold_proven"] = bool(cold_files) and any((x or 0) > 0 for x in cold_files)', "one filled cache makes all cold runs cold"),
    ("R03", T + "gpreport.py", '    except ValueError:\n        return setup_info.scrub(str(p))', '    except ValueError:\n        return str(p)', "an absolute home path in a report"),
    ("R04", T + "gpreport.py", 'vary = list(vary) + ["design:cache_mode"]', "vary = list(vary)", "cold and warm cannot be compared"),
    ("G01", "bench/gameperf.py", '    return 3 if res["overall"] in ("not comparable", "too few runs", "cold not proven", "no data") else 0', "    return 0", "an unjudged comparison exits with 0"),
    ("G02", "bench/gameperf.py", 'r.add_argument("--memory-max", default="8G"', 'r.add_argument("--memory-max", default="none"', "the 8 GB cap is not the default"),
    ("G03", "bench/gameperf.py", "    if not argv:\n        die(", "    if False:\n        die(", "run without a command goes on"),
    # ---- faults for the findings of the independent review (evidence/fixes/gameperf-harness/review.md)
    ("B-1a", T + "setup_info.py", 'virt = run(["systemd-detect-virt"], any_rc=True)', 'virt = run(["systemd-detect-virt"])', "bare metal is UNKNOWN: systemd-detect-virt exits 1 there"),
    ("B-1b", T + "setup_info.py", "return out if (p.returncode == 0 or any_rc) and out else None", "return out if p.returncode == 0 and out else None", "a program that answers with a non-zero exit status is ignored"),
    ("B-1c", T + "boottime.py", 'rec["system_state"] = run(["systemctl", "is-system-running"], any_rc=True)', 'rec["system_state"] = run(["systemctl", "is-system-running"])', "a degraded system has no recorded state"),
    ("SA1", "bench/gameperf.py", "signal.signal(signal.SIGTERM, _terminate)", "pass", "SIGTERM leaves the game running"),
    ("SA2", T + "capture.py", "            finally:\n                shutil.rmtree(mh, ignore_errors=True)\n", "            finally:\n                pass\n", "an interrupted run leaves its temporary folder"),
    ("SA3", T + "capture.py", "        if not spec.get(\"keep_cache\"):\n            for b in sorted(live_caches):", "        if False:\n            for b in sorted(live_caches):", "an interrupted run leaves its cold caches"),
    ("SA4", T + "capture.py", "    if proc.poll() is not None and not group_members(pgid):\n        return \"exited\"", "    if proc.poll() is not None:\n        return \"exited\"", "a launcher that ended leaves its game running"),
    ("SA5", T + "capture.py", 'if int(rest[2]) == pgid and rest[0] != "Z":', "if int(rest[2]) == pgid:", "zombies count as live processes"),
    ("SA6", T + "capture.py", "    except OSError as ex:\n        out.close()", "    except ZeroDivisionError as ex:\n        out.close()", "a command that does not exist ends in a traceback"),
    ("SA7", T + "capture.py", "        if proc.poll() is not None:\n            left_behind = len(group_members(proc.pid))", "        if False:\n            left_behind = len(group_members(proc.pid))", "children left by a launcher are not reported"),
    ("SA8", T + "capture.py", "            if proc.poll() is not None and not group_members(proc.pid):\n                stopped", "            if proc.poll() is not None:\n                stopped", "a command that ended counts as finished while its children run"),
    ("D1", T + "capture.py", "        if old.exists():\n            raise ValueError", "        if False:\n            raise ValueError", "runs of two sessions are mixed in one group"),
    ("D2", "bench/gameperf.py", "        if diff:\n            die(f\"{gdir} holds logs analysed", "        if False:\n            die(f\"{gdir} holds logs analysed", "logs of another setup are added to a group"),
    ("D3", T + "gpreport.py", 'if not ca.startswith("cold") or not cb.startswith("warm"):', "if False:", "stalls accepts a warm group as A"),
    ("U1", T + "capture.py", 'if m.get("per_frame_log") is False:', "if False:", "a sampled log counts as a run"),
    ("U2", T + "capture.py", "if m[\"n\"] < frames.MIN_FRAMES:", "if False:", "a run of a few frames counts"),
    ("U3", T + "capture.py", "if m.get(\"duration_s\", 0) < 0.9 * want:", "if False:", "a log of a crashed game counts as a full run"),
    ("U4", T + "capture.py", 'if not m.get("n"):\n        return "the log holds no frames"', 'if False:\n        return "the log holds no frames"', "a log with no frames counts"),
    ("U5", T + "capture.py", 'if r.get("finished") is False:', "if False:", "a boot that had not finished counts"),
    ("U6", T + "gpreport.py", '"excluded_a": A["excluded"], "excluded_b": B["excluded"],', '"excluded_a": [], "excluded_b": [],', "left-out runs are not shown in the comparison"),
    ("U7", T + "gpreport.py", 'parts = ([f"**left out: {r[\'excluded_because\']}**"] if not r.get("ok", True) else []) + list(r.get("warnings") or [])', 'parts = list(r.get("warnings") or [])', "the report does not say that a run was left out"),
    ("CM1", T + "abtest.py", '    flat["command"] = list(group.get("command") or [])\n', "", "two different commands are comparable"),
    ("CM2", T + "abtest.py", '    for k, v in (group.get("mangohud") or {}).items():          # what MangoHud\'s own system line says (driver, GPU, version)\n        flat[f"mangohud:{k}"] = v\n', "", "another driver or MangoHud version is comparable"),
    ("CM3", T + "abtest.py", '    flat["removed_env"] = list(group.get("removed_env") or [])\n', "", "a removed frame limiter is not compared"),
    ("CM5", T + "abtest.py", 'diff = sorted(set(diff) | {"setup:unrecorded"})', "diff = diff", "an unknown machine is comparable"),
    ("CM6", T + "abtest.py", 'd["p_method"] = "exact" if math.comb(len(a) + len(b), len(a)) <= MAX_EXACT else "sampled"', 'd["p_method"] = "exact"', "a sampled p-value is shown as exact"),
    ("CM7", T + "capture.py", 'if "gpu" not in system and system.get("raw_line"):', "if False:", "a GPU name with a comma is not compared"),
    ("L1", T + "setup_info.py", 'for k in ("gpu", "driver", "raw_line"))', 'for k in ("gpu", "driver"))', "software rendering is missed when the GPU name has a comma"),
    ("L2", T + "gpreport.py", 'soft = bool(level.get("software_rendered")) and kind != "boot"', 'soft = bool(level.get("software_rendered"))', "a boot report talks about software rendering"),
    ("P1", T + "capture.py", '"scene": setup_info.scrub(scene)', '"scene": scene', "a path typed as the scene reaches the record"),
    ("P2", T + "capture.py", '"settings": scrub_obj(settings), "env": scrub_obj(env)', '"settings": settings, "env": env', "a path typed as a setting or variable reaches the record"),
    ("P3", T + "capture.py", '"notes": setup_info.scrub(notes)', '"notes": notes', "a path typed in a note reaches the record"),
    ("P4", T + "setup_info.py", 'text = _MEDIA.sub(r"\\1/<user>", text)', "pass", "the name of a person in /run/media is recorded"),
    ("P5", T + "setup_info.py", 'text = re.sub(r"\\b(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2}\\b", "<mac>", text)', "pass", "a MAC address with dashes is recorded"),
    ("P6", T + "setup_info.py", "if name and len(name) >= 3 and name.lower() not in _GENERIC_NAMES:", "if False:", "the user name and host name are recorded"),
    ("P7", T + "setup_info.py", '_HOME = re.compile(r"(/var/home|/home|/Users)', '_HOME = re.compile(r"(/var/home|/home)', "a macOS-style home folder is recorded"),
    ("P8", T + "boottime.py", 'if suffix in ("mount", "automount", "device", "swap"):', "if False:", "a mount or device unit names the person's storage"),
    ("P9", T + "boottime.py", '    if "@" in base:', "    if False:", "a service instance names a disk or a user"),
    ("V1", T + "capture.py", '("seconds", 1), ("launch_timeout", 1)', '("seconds", 0), ("launch_timeout", 1)', "--seconds 0 (never stop) is accepted"),
    ("V2", T + "capture.py", '(("runs", 1), ', '(("runs", 0), ', "--runs 0 is accepted"),
    ("V3", T + "capture.py", 'spec["warmup"] < 0:', 'spec["warmup"] < -100:', "a negative warm-up is accepted"),
    ("V4", T + "capture.py", '    check_name(spec["name"], "the name")\n', "", "a name that leaves the results folder is accepted"),
    ("V5", T + "capture.py", 'NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")', 'NAME_RE = re.compile(r"[A-Za-z0-9_.-]+")', "a name that starts with a dot is accepted"),
    ("V6", T + "capture.py", 'if not m:\n        raise ValueError(f"cannot read a size', 'if False:\n        raise ValueError(f"cannot read a size', "a size that is no size is accepted"),
    ("V7", T + "capture.py", r'm = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmgt])(?:i?b)?", t)', r'm = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmgt]?)(?:i?b)?", t)', "8 means 8 bytes"),
    ("V8", "bench/gameperf.py", 'if not (Path(a.dir) / "group.json").is_file():', "if False:", "report on a wrong folder ends in a traceback"),
    ("V9", "bench/gameperf.py", "{shlex.quote(cfg)}", "{cfg}", "a Steam line with a space in the folder breaks"),
    ("K1", T + "capture.py", "    ok = r.returncode == 0 and got == str(requested)", "    ok = r.returncode == 0", "a cap is believed without reading the limit back"),
    ("K2", T + "capture.py", 'argv = cap["prefix"] + wrapper + argv_user', "argv = wrapper + argv_user", "the memory cap is planned but not applied"),
    ("K3", T + "capture.py", 'extra={**spec["env"], **vmap[lab]}, cache=cache_env)', 'extra={**vmap[lab], **spec["env"]}, cache=cache_env)', "a variable for every run overrides a variant's"),
    ("K4", T + "capture.py", 'env={**spec["env"], **vmap[lab]}, inh=inh', 'env={**vmap[lab], **spec["env"]}, inh=inh', "the record names the wrong variable value"),
    ("K5", T + "capture.py", "base, root = base.resolve(), root.resolve()", "base, root = base, root", "a link inside the cache root is followed"),
    ("K6", T + "capture.py", 'wrapper = ["mangohud"] if (spec.get("use_wrapper") and shutil.which("mangohud")) else []', "wrapper = []", "the mangohud wrapper is never used"),
    ("K7", T + "capture.py", 'wrapper = ["mangohud"] if (spec.get("use_wrapper") and shutil.which("mangohud")) else []', 'wrapper = ["mangohud"] if shutil.which("mangohud") else []', "--no-wrapper is ignored"),
    ("K8", T + "capture.py", "usage = cache_usage(base) if base is not None else None", 'usage = cache_usage(base) if ph == "cold" else None', "a warm run does not record its cache"),
    ("K9", T + "capture.py", "end = time.monotonic() + grace", "end = time.monotonic()", "a command is not given time to end by itself"),
    ("K10", T + "frames.py", "p99, p999 = percentile(asc, 99), percentile(asc, 99.9)", "p99, p999 = percentile(asc, 99), percentile(asc, 99)", "the 0.1 % low is the 1 % low"),
    ("Z1", T + "setup_info.py", 'k.replace(".", "/")', "k", "sysctls are read from the wrong place"),
    ("Z2", T + "setup_info.py", 's["sysctl"] = {k: v for k, v in s["sysctl"].items() if v is not None}', 'pass', "sysctls that do not exist are recorded as missing values"),
    ("Z3", T + "setup_info.py", 's["zram_devices"] = len(list((sys_root / "block").glob("zram[0-9]*"))) if (sys_root / "block").is_dir() else None', 's["zram_devices"] = None', "zram is not recorded"),
    ("Z4", T + "setup_info.py", 's["transparent_hugepage"] = _read(sys_root / "kernel/mm/transparent_hugepage/enabled")', 's["transparent_hugepage"] = None', "hugepages are not recorded"),
    ("C18b", T + "capture.py", 'or k in ("MANGOHUD", "MANGOHUD_CONFIG") ', "", "the harness's own MangoHud variables are recorded as the caller's"),
    ("K11", T + "capture.py", 'for lab, _ in spec.get("variants") or []:\n        check_name(lab, "a variant label")', 'for lab, _ in spec.get("variants") or []:\n        pass', "a variant label that leaves the folder is accepted"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--shard", default="")
    a = ap.parse_args()
    only = set(filter(None, a.only.split(",")))
    if a.shard:
        k, n = (int(x) for x in a.shard.split("/"))
        only = {m[0] for i, m in enumerate(M) if i % n == k} & (only or {m[0] for m in M})
    work = Path(tempfile.mkdtemp(prefix="gameperf-mutants-"))
    cmd = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "bench/tests/test_gameperf.py"]

    def default_signals():
        # a job started with `&` in a shell ignores SIGINT, and the tests that interrupt the harness need it to work
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)

    def run(copy: Path) -> int:
        return subprocess.run(cmd, cwd=copy, env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(copy / "bench"), "HOME": str(work)},
                              capture_output=True, text=True, timeout=300, preexec_fn=default_signals).returncode

    base = work / "base"
    shutil.copytree(REPO / "bench", base / "bench", ignore=shutil.ignore_patterns("__pycache__"))
    rc0 = run(base)
    print(f"# unchanged copy: pytest exit {rc0} (0 = the tests pass, which they must)", flush=True)
    if rc0 != 0:
        print("# the tests fail on the unchanged code: every change would count as killed. Stopping.", flush=True)
        return 2
    killed = survived = failed = 0
    for mid, fn, old, new, what in M:
        if only and mid not in only:
            continue
        copy = work / mid
        shutil.copytree(base, copy)
        f = copy / fn
        src = f.read_text()
        if src.count(old) != 1:
            print(f"{mid}\tNOT APPLIED ({src.count(old)} matches)\t{what}")
            failed += 1
            continue
        f.write_text(src.replace(old, new))
        try:
            rc = run(copy)
        except subprocess.TimeoutExpired:
            rc = 124
        if rc == 0:
            print(f"{mid}\tSURVIVED\t{what}", flush=True)
            survived += 1
        else:
            print(f"{mid}\tkilled\t{what}", flush=True)
            killed += 1
        shutil.rmtree(copy, ignore_errors=True)
    print(f"# {killed} killed, {survived} survived, {failed} not applied, of {killed + survived + failed}")
    shutil.rmtree(work, ignore_errors=True)
    return 0 if survived == 0 and failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
