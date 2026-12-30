# For packages.sh and install.sh: which versions of Xwayland have the repairs of X.Org's advisory of 2026-11-10, the last one when this was written on 2026-12-29
# (https://www.openwall.com/lists/oss-security/2026/11/10/13): 24.1.15 and later in the old series, 26.0.99.904, a test version, and later in the new one. After the next advisory
# the new numbers come here and into tests/test_xwayland.py.
# shellcheck shell=bash
repaired() {  # repaired VERSION
  [[ $1 =~ ^[0-9]+\.[0-9A-Za-z.~^+_]+$ ]] || return 1
  local least=24.1.15
  (( 10#${1%%.*} < 25 )) || least=26.0.99.904
  [[ $(printf '%s\n' "$least" "$1" | LC_ALL=C sort -V | head -n 1) == "$least" ]]
}
