#!/usr/bin/python3 -I
"""Planted faults for counting-source.py (E-177, review F4): each one changes one saved source in a copy, and the script must then end
with 1 and "every value as expected: NO" ("caught"; a crash is not a catch). Those named M are the reviewer's (M1 to M11 of the review; M3, M4, M6, M10 and M11 passed the first version of the script).
Two controls change only a test module or a comment, which the script leaves out on purpose: there it must still end with 0.

Usage: python3 -I evidence/fixes/boot-counting/mutants.py > evidence/fixes/boot-counting/mutants.txt"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "counting-source.py"
CITED = "M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected/eventlog.yaml"
TRIGGER = "set_next_deployment_id(&deployment_id)?;\n                set_fallback()"

# (name, file in sources/, old text, new text); file None: a change of the lab records instead (see run()).
FAULTS = [
    ("M1 greenboot sets the counter at the update", "v0.16.6-main.rs", TRIGGER,
     "set_next_deployment_id(&deployment_id)?;\n                set_boot_counter(3)?;\n                set_fallback()"),
    ("M2 greenboot sets the counter on a pass too", "v0.16.6-main.rs", "with_boot_rw(|| set_boot_status(true))?;",
     "with_boot_rw(|| set_boot_status(true))?;\n                with_boot_rw(|| set_boot_counter(3))?;"),
    ("M3 08_greenboot.cfg of v0.16.6 loses its final newline", "v0.16.6-08_greenboot.cfg", "save_env boot_success\n", "save_env boot_success"),
    ("M3b 08_greenboot.cfg of v0.16.4 gets a final newline", "v0.16.4-08_greenboot.cfg", "save_env boot_success", "save_env boot_success\n"),
    ("M4 a second block counts without boot_counter", "v0.16.6-08_greenboot.cfg", 'if [ -n "${boot_counter}" -a "${boot_success}" = "0" ]; then',
     'if [ "${boot_success}" = "0" ]; then\n  decrement boot_tries\nfi\nif [ -n "${boot_counter}" -a "${boot_success}" = "0" ]; then'),
    ("M6 the health check is also wanted by emergency.target", "v0.16.6-greenboot-healthcheck.service", "WantedBy=multi-user.target",
     "WantedBy=multi-user.target emergency.target"),
    ("M7 the trigger writes boot_counter through set_grub_var", "v0.16.6-main.rs", TRIGGER,
     'set_next_deployment_id(&deployment_id)?;\n                greenboot::set_grub_var("boot_counter", 3, "/boot/grub2/grubenv")?;\n                set_fallback()'),
    ("M10 set_fallback_at also writes boot_counter", "v0.16.6-grub.rs", 'set_grub_var("fallback", 1, grub_path)',
     'set_grub_var("boot_counter", 3, grub_path)?;\n    set_grub_var("fallback", 1, grub_path)'),
    ("M11 health_check writes boot_counter at its start", "v0.16.7-main.rs", "let config = GreenbootConfig::get_config();",
     'let config = GreenbootConfig::get_config();\n    set_grub_var("boot_counter", 3, "/boot/grub2/grubenv")?;'),
    ("M5 the fallback variable is renamed", "v0.16.6-grub.rs", 'set_grub_var("fallback", 1, grub_path)',
     'set_grub_var("fallbackx", 1, grub_path)\n// set_grub_var("fallback", 1, grub_path)'),
    ("M8 the GRUB fallback branch rolls back nothing", "v0.16.6-main.rs", "match handle_rollback(RollbackMode::Forced) {",
     "match Ok::<(), anyhow::Error>(()) {"),
    ("N1 handler.rs writes boot_counter with grub2-editenv", "v0.16.4-handler.rs", "pub fn handle_rollback(mode: RollbackMode) -> Result<()> {",
     'pub fn handle_rollback(mode: RollbackMode) -> Result<()> {\n    Command::new("grub2-editenv").arg("/boot/grub2/grubenv").arg("set").arg("boot_counter=3").status()?;'),
    ("N2 greenboot.rs writes boot_counter through set_grub_str_var", "v0.16.7-greenboot.rs", "use anyhow::",
     'fn arm() -> anyhow::Result<()> { crate::grub::set_grub_str_var("boot_counter", "3", "/boot/grub2/grubenv") }\nuse anyhow::'),
    ("N3 main.rs writes through a key in a variable", "v0.16.6-main.rs", "let config = GreenbootConfig::get_config();",
     'let config = GreenbootConfig::get_config();\n    let k = "boot_counter";\n    set_grub_var(k, 3, "/boot/grub2/grubenv")?;'),
    ("N4 mount.rs calls set_boot_counter_at", "v0.16.6-mount.rs", "use log::",
     'fn arm() { let _ = crate::grub::set_boot_counter_at(3, "/boot/grub2/grubenv"); }\nuse log::'),
    ("N5 set_grub_var itself writes boot_counter", "v0.16.6-grub.rs", '.arg("set")\n        .arg(format!("{key}={val}"))',
     '.arg("set")\n        .arg(format!("{key}={val}"))\n        .arg("boot_counter=3")'),
    ("N6 a failed check no longer writes boot_success=0", "v0.16.6-grub.rs", 'set_grub_var("boot_success", 0, grub_path)\n}', "Ok(())\n}"),
    ("N7 a pass no longer clears the counter", "v0.16.7-grub.rs", 'set_grub_var("boot_success", 1, grub_path)?;\n        unset_boot_counter_at(grub_path)?;',
     'set_grub_var("boot_success", 1, grub_path)?;'),
    ("N8 the trigger looks at bootc's downloadOnly", "v0.16.6-handler.rs", 'Some("bootc") => get_bootc_deployment_id("staged"),',
     'Some("bootc") => get_bootc_deployment_id("staged").filter(|_| !download_only()),'),
    ("N9 the trigger also sets a third variable", "v0.16.4-main.rs", TRIGGER,
     "set_next_deployment_id(&deployment_id)?;\n                set_boot_status(false)?;\n                set_fallback()"),
    ("N10 the trigger unit no longer stops before finalization", "v0.16.7-greenboot-set-rollback-trigger.service",
     "After=ostree-finalize-staged.service", "After=multi-user.target"),
    ("N11 the fallback test also asks whether the booted deployment is the default", "v0.16.6-main.rs", "if booted_id != expected_id {",
     "if booted_id != expected_id && !booted_is_default() {"),
    ("N12 a normal start keeps fallback armed", "v0.16.6-main.rs", "with_boot_rw(unset_fallback)", "with_boot_rw(|| Ok(()))"),
    ("N13 greenboot-success.target gets an [Install] section", "v0.16.6-greenboot-success.target", "Requires=boot-complete.target",
     "Requires=boot-complete.target\n\n[Install]\nWantedBy=rescue.target"),
    ("N14 the counter is set when one exists already", "v0.16.6-main.rs", "Some(counter) if counter > 0 => {",
     "Some(counter) if counter > 0 => {\n                        with_boot_rw(|| set_boot_counter(config.max_reboot))?;"),
    ("N15 bootupd puts a newline before its END line", "bootupd-main-grubconfigs.rs", 'writeln!(config, "### END {name} ###")',
     'writeln!(config, "\\n### END {name} ###")'),
    ("N16 GRUB's save_env keeps a variable that is not set", "grub2-fedora-45-loadenv.c", "grub_envblk_delete (envblk, args[0]);", ";"),
    ("N17 greenboot main loses UnfinalizedUpdate", "main-2026-12-15-main.rs", "BootState::UnfinalizedUpdate =>", "BootState::Other =>"),
    ("N18 a test module before the code hides a write", "v0.16.6-mount.rs", "use log::",
     '#[cfg(test)]\nmod tests {}\nfn arm() { crate::grub::set_grub_var("boot_counter", 3, "/x").ok(); }\nuse log::'),
    ("N19 a lab event log has a plain `save_env boot_success`", None, "", "grub_cmd: save_env boot_success\0"),
]
CONTROLS = [
    ("C1 a test module writes boot_counter (tests are left out)", "v0.16.6-grub.rs", "fn test_boot_counter_set() {",
     'fn test_boot_counter_set() {\n        set_grub_var("boot_counter", 3, "/x").ok();'),
    ("C2 a comment names set_boot_counter(", "v0.16.6-main.rs", "fn health_check() -> Result<()> {",
     "fn health_check() -> Result<()> {\n    // set_boot_counter(3) is not called here"),
]


def run(name: str, f: str | None, old: str, new: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        sources, evidence = Path(tmp) / "sources", Path(tmp) / "evidence"
        shutil.copytree(HERE / "sources", sources)
        (evidence / CITED).parent.mkdir(parents=True)
        shutil.copy(HERE.parents[1] / CITED, evidence / CITED)
        if f is None:
            (evidence / "eventlog.bin").write_text(new)
        else:
            p = sources / f
            text = p.read_text()
            if old not in text:
                raise SystemExit(f"{name}: the text to change is not in {f}")
            p.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), str(sources), str(evidence)], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.rstrip().endswith("every value as expected: yes"):
            return "passes"
        if r.returncode == 1 and r.stdout.rstrip().endswith("every value as expected: NO"):
            return "caught by: " + "; ".join(line.split(" | ")[0][:70] for line in r.stdout.splitlines() if "NOT AS EXPECTED" in line)
        return f"ERROR (exit {r.returncode}): " + (r.stderr.strip().splitlines() or ["no output"])[-1]


def main() -> int:
    ok = True
    base = run("base", "v0.16.6-main.rs", "fn health_check", "fn health_check")
    print(f"unchanged copy (one lab event log): {base}")
    ok &= base == "passes"
    for name, f, old, new in FAULTS:
        result = run(name, f, old, new)
        ok &= result.startswith("caught")
        print(f"{name}: {result if result.startswith('caught') else 'NOT CAUGHT, ' + result}")
    for name, f, old, new in CONTROLS:
        result = run(name, f, old, new)
        ok &= result == "passes"
        print(f"{name}: {result if result == 'passes' else 'FAILS, ' + result}")
    print(f"{len(FAULTS)} planted faults, {len(CONTROLS)} controls: " + ("all as expected" if ok else "NOT all as expected"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
