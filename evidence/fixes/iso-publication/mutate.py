# Planted faults in .github/scripts/iso-check.sh; run from anywhere: python3 mutate.py <repository root>
import subprocess, sys, shutil, pathlib, os
root = pathlib.Path(sys.argv[1]); p = root / ".github/scripts/iso-check.sh"; orig = p.read_text()
M = [
 ("record not compared", '[[ $rec == "$want" ]] ||', 'true ||'),
 ("final compare skipped", '[[ $got == "$want" ]] ||', 'true ||'),
 ("missing part not checked", '(( found )) || fail', 'true || fail'),
 ("download error ignored", '--output - || exit 1; done', '--output - || true; done'),
 ("no-parts allowed", '(( n > 0 )) ||', 'true ||'),
 ("two checksum files allowed", '(( ${#sums[@]} == 1 )) ||', 'true ||'),
 ("checksum file name not checked", '&& $name == "$(basename "${sums[0]}" .sha256)"', ''),
 ("tag check loose", '^v([0-9]+\\.[0-9]+\\.[0-9]+)$', 'v([0-9]+\\.[0-9]+\\.[0-9]+)'),
 ("unattended entry accepted", '$1 == "iso-interactive"', '$1 ~ /^iso-/'),
 ("parts lexically ordered", 'for ((i = 1; i <= n; i++)); do', 'for i in $(seq 1 $n | sort); do'),
 ("record entry ignores name", 'f = (substr($2, length($2) - length(n) + 1) == n)', 'f = 1'),
 ("wrong jq filter for the assets", "--jq '.assets[].name'", "--jq '.assetz[].name'"),
 ("wrong jq filter for the record", "--jq .content", "--jq .contentz"),
]
caught = 0
for name, a, b in M:
    assert orig.count(a) == 1, name
    p.write_text(orig.replace(a, b))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_iso_check.py"], cwd=root, capture_output=True, text=True, env=dict(os.environ, PYTHONPATH="src"))
    ok = r.returncode != 0
    caught += ok
    print(("CAUGHT   " if ok else "SURVIVED ") + name)
p.write_text(orig)
print(f"{caught} of {len(M)} caught")
