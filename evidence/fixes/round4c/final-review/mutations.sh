#!/bin/bash
# Final review: one mutation of the lead patch at a time, in a scratch copy; the suites that claim to guard it must fail.
set -u; export PYTHONDONTWRITEBYTECODE=1
W=$(mktemp -d /tmp/fr-mut.XXXX); trap 'rm -rf "$W"' EXIT
cp -r /srv/tgos-lab/repo/{src,tests,data,image,tools,docs} "$W/"; mkdir "$W/evidence"
m() { # label file old new
  cp "$W/$2" "$W/keep"
  python3 - "$W/$2" "$3" "$4" <<'P' || { echo "NOT APPLIED $1"; cp "$W/keep" "$W/$2"; return; }
import sys; p, a, b = sys.argv[1:]; s = open(p, encoding="utf-8").read(); sys.exit(1) if s.count(a) != 1 else open(p, "w", encoding="utf-8").write(s.replace(a, b))
P
  r=$(cd "$W" && PYTHONPATH=src timeout 300 python3 -m pytest -q -p no:cacheprovider tests/test_param_effects.py tests/test_games_profile.py tests/test_round4c.py tests/test_cmdline_semantics.py tests/test_bootpath_r4b.py tests/test_verdict_r4.py 2>&1 | grep ^FAILED | cut -d" " -f2 | grep -vxF "$BASE" | cut -d: -f3- | head -4 | tr "
" " ")
  echo "$1 => ${r:-NO TEST FAILS}"; cp "$W/keep" "$W/$2"; }
C=src/tgos/policy/cmdline.py
BASE=$(cd "$W" && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_param_effects.py tests/test_games_profile.py tests/test_round4c.py tests/test_cmdline_semantics.py tests/test_bootpath_r4b.py tests/test_verdict_r4.py 2>&1 | grep ^FAILED | cut -d" " -f2); echo "unmutated scratch copy fails (no evidence/ there): $BASE"
m "measured.py command unquoted" src/tgos/policy/measured.py '`{kcmd.kargs_delete_command(t)}`' '`sudo rpm-ostree kargs --delete={t}`'
m "checks.py command unquoted" src/tgos/policy/checks.py 'kcmd.kargs_delete_command(t) for' 'f"sudo rpm-ostree kargs --delete={t}" for'
m "verifier shim list" src/tgos/verifier/service.py ', shims=self.wk.shims)' ')'
m "nolapic" $C 'elif k == "nolapic":' 'elif k == "nolapicX":'
m "pciserial always counts" $C '("pciserial" in v and "force" in v)' '("pciserial" in v)'
m "pciserial never counts" $C ' or ("pciserial" in v and "force" in v)' ''
m "video only first element" $C 'any(e.startswith("base:") for e in v[6:].split(","))' 'v[6:].startswith("base:")'
m "video any efifb" $C ' and any(e.startswith("base:") for e in v[6:].split(","))' ''
m "trace only first instance" $C 're.search("@[0-9]", v)' 're.match("[^\t]*@[0-9]", v)'
m "_utc without except" src/tgos/verifier/service.py 'except (OverflowError, ValueError, OSError):
        return str(int(ts))' 'except KeyError:
        return str(int(ts))'
