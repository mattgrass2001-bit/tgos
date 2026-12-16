#!/bin/bash
# usage: mut.sh name 'python-sub-old' 'new'
rm -rf /tmp/ki150-review/m_$1; cp -r /tmp/ki150-review/new /tmp/ki150-review/m_$1
python3 -I - "$1" "$2" "$3" <<'PY'
import sys
n,old,new=sys.argv[1:4]
p=f"/tmp/ki150-review/m_{n}/src/tgos/policy/bootfiles.py"
s=open(p).read()
assert old in s, "pattern missing"
open(p,"w").write(s.replace(old,new,1))
PY
cd /tmp/ki150-review/m_$1 && PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests/test_k10_root_without_initrd.py 2>&1 | tail -1
