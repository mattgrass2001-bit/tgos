#!/usr/bin/env bash
# Skeptic (diff-system) DS-2: where does image/files/usr/libexec/tgos/__pycache__ come from, and does the delivered
# suite ever produce it? Runs the task's exact suite command on the shared tree (read-only apart from the usual
# tests/ and src/ __pycache__), then demonstrates the mechanism ONLY on a private copy of image/files (never the shared
# tree): TGOS_TEST_IMAGE_FILES points tests/test_image_runtime.py at that copy.
# usage (tgos-lab): bash ds2_bytecode.sh
set -u
REPO=/srv/tgos-lab/repo
LIBEXEC=$REPO/image/files/usr/libexec/tgos
PRIV=/srv/tgos-lab/skeptic-ds2-files
GUARD=tests/test_image_runtime.py::test_loading_the_script_leaves_no_bytecode_in_image_files
cd "$REPO" || exit 1
echo "# $(date -u +%FT%TZ) $(python3 -V); tests/test_image_runtime.py sha256 $(sha256sum tests/test_image_runtime.py | cut -c1-16)"

echo
echo "## 1. shared tree before the suite: $LIBEXEC/__pycache__ $( [ -e "$LIBEXEC/__pycache__" ] && echo EXISTS || echo absent)"
echo "## 2. the task's exact command: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/"
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ 2>&1 | tail -n 3
echo "   after the suite: $LIBEXEC/__pycache__ $( [ -e "$LIBEXEC/__pycache__" ] && { echo EXISTS:; ls -la --time-style=full-iso "$LIBEXEC/__pycache__"; } || echo absent)"

echo
echo "## 3. who can write it? loaders of the script anywhere in the delivered tree (src tests image lab tools packaging bench)"
grep -rn "SourceFileLoader\|spec_from_file_location\|run_path\|load_module" src tests image lab tools packaging bench \
  --include=*.py --include=*.sh 2>/dev/null | grep -v "/__pycache__/" | sed 's/^/   /'
echo "   only tests/test_image_runtime.py loads tgos-protected-sysctl, and its helper sets sys.dont_write_bytecode = True:"
sed -n '/^def load_sysctl_script/,/^$/p' tests/test_image_runtime.py | grep -n "dont_write_bytecode\|SourceFileLoader" | sed 's/^/   /'
echo "   evidence scripts of OTHER round-4 agents that load it from the SHARED tree:"
for f in $(grep -rl "SourceFileLoader" evidence/fixes/round4 --include=*.py 2>/dev/null); do
  w=$(grep -c "dont_write_bytecode\|PYTHONDONTWRITEBYTECODE" "$f")
  echo "   $f (mtime $(date -u -r "$f" +%FT%TZ)): bytecode suppressed: $([ "$w" -gt 0 ] && echo yes || echo NO)"
done
echo "   diff-verdict r01 output written $(date -u -r evidence/fixes/round4/review/diff-verdict/r01_measured_sysctl_downgrade.txt +%FT%T.%3NZ); its loader (repo = /srv/tgos-lab/repo):"
sed -n '104,108p' evidence/fixes/round4/review/diff-verdict/r01_measured_sysctl_downgrade.py | sed 's/^/     /'

echo
echo "## 4. mechanism, on a PRIVATE copy of image/files ($PRIV)"
rm -rf "$PRIV"; mkdir -p "$PRIV"; cp -a "$REPO/image/files/." "$PRIV/"
export TGOS_TEST_IMAGE_FILES=$PRIV
echo "   4a. the suite's own loader (test_image_runtime.py, whole file) against the clean copy:"
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_image_runtime.py 2>&1 | tail -n 1 | sed 's/^/       /'
echo "       copy's __pycache__ afterwards: $( [ -e "$PRIV/usr/libexec/tgos/__pycache__" ] && echo EXISTS || echo absent)"
echo "   4b. r01's loader verbatim (SourceFileLoader + exec_module, bytecode NOT suppressed) against the copy:"
PYTHONPATH=src python3 - "$PRIV/usr/libexec/tgos/tgos-protected-sysctl" <<'PY'
import importlib.machinery, importlib.util, sys
script = sys.argv[1]
loader = importlib.machinery.SourceFileLoader("tgos_protected_sysctl", str(script))
spec = importlib.util.spec_from_loader("tgos_protected_sysctl", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
print(f"       loaded; sys.dont_write_bytecode={sys.dont_write_bytecode}; importlib cache path: {loader.path and importlib.util.cache_from_source(script)}")
PY
echo "       copy's __pycache__ now: $(ls "$PRIV/usr/libexec/tgos/__pycache__" 2>/dev/null || echo absent)"
echo "   4c. the guard test against the copy that now holds that bytecode:"
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider "$GUARD" 2>&1 | tail -n 1 | sed 's/^/       /'
echo "   4d. what image/build/build.sh (lines 44/46) would install from the copy: any .pyc / __pycache__?"
(cd "$PRIV" && find . -type d -name __pycache__ -prune -o -type f ! -name '*.pyc' -print) | grep -c -e '\.pyc$' -e '__pycache__' | sed 's/^/       matching paths: /'
sed -n '44p;46p' "$REPO/image/build/build.sh" | sed 's/^/       /'
unset TGOS_TEST_IMAGE_FILES
rm -rf "$PRIV"
echo
echo "## 5. shared tree at the end: $LIBEXEC/__pycache__ $( [ -e "$LIBEXEC/__pycache__" ] && echo EXISTS || echo absent)"
