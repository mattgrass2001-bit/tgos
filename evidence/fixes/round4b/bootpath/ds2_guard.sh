#!/usr/bin/env bash
# DS-2: the bytecode-guard test of tests/test_image_runtime.py no longer depends on what other processes left next to the
# script. Everything runs on private copies (TGOS_TEST_IMAGE_FILES); the shared image/files tree is only read.
# usage (tgos-lab): bash ds2_guard.sh > ds2_guard.txt 2>&1
set -u
REPO=/srv/tgos-lab/repo; SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
GUARD=test_image_runtime.py::test_loading_the_script_leaves_no_bytecode_in_image_files
W=$(mktemp -d /tmp/ds2.XXXXXX); trap 'rm -rf "$W"' EXIT
mkdir "$W/files"; cp -a "$REPO/image/files/." "$W/files/"
export TGOS_TEST_IMAGE_FILES=$W/files
run() { local tree=$1 test=$2; shift 2; (cd "$tree" && env PYTHONPATH="$tree/src" "$@" python3 -m pytest -q -p no:cacheprovider "$test" 2>&1 | tail -n 1); }
stray() { ls "$W/files/usr/libexec/tgos/__pycache__" 2>/dev/null | tr '\n' ' '; }
echo "# $(date -u +%FT%TZ) $(python3 -V)"
echo "1. clean copy:            pre-r4b guard: $(run $SNAP tests/$GUARD)"
echo "                          new guard:     $(run $REPO tests/$GUARD)"
echo "2. another process loads the script from the copy with bytecode on (as evidence/fixes/round4/review/diff-verdict/r01 did on the shared tree):"
PYTHONPATH=$REPO/src python3 - "$W/files/usr/libexec/tgos/tgos-protected-sysctl" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("x", sys.argv[1])
loader.exec_module(importlib.util.module_from_spec(importlib.util.spec_from_loader("x", loader)))
PY
echo "   stray file in the copy: $(stray)"
echo "                          pre-r4b guard: $(run $SNAP tests/$GUARD)"
echo "                          new guard:     $(run $REPO tests/$GUARD)"
echo "   new guard, whole file:                $(run $REPO tests/test_image_runtime.py)"
echo "   stray file afterwards (not the test's to delete): $(stray)"
echo "3. new guard whatever the interpreter's bytecode settings are:"
echo "   PYTHONDONTWRITEBYTECODE=1:            $(run $REPO tests/$GUARD PYTHONDONTWRITEBYTECODE=1)"
echo "   PYTHONPYCACHEPREFIX=$W/cache:  $(run $REPO tests/$GUARD PYTHONPYCACHEPREFIX=$W/cache)"
echo "4. the guard still guards: the suite's loader without 'sys.dont_write_bytecode = True' (mutated copy of the test file):"
mkdir -p "$W/tree/tests"; cp -r "$REPO/src" "$REPO/data" "$W/tree/"; cp -r "$REPO/tests/vectors" "$W/tree/tests/"
sed 's/^    sys.dont_write_bytecode = True$/    pass/' "$REPO/tests/test_image_runtime.py" > "$W/tree/tests/test_image_runtime.py"
echo "   mutated lines: $(diff "$REPO/tests/test_image_runtime.py" "$W/tree/tests/test_image_runtime.py" | grep -c '^>')"
echo "                          new guard:     $(run $W/tree tests/$GUARD)"
echo "5. shared tree: $(find $REPO/image/files -name '__pycache__' -o -name '*.pyc' | wc -l) bytecode file(s) under image/files"
