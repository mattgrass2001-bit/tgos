#!/usr/bin/bash
# The rest of the cases on cb3eb86, one after the other: (e) second try, E-265 cases 1 and 3 (cb3-audit.sh CASES="p1 p3"), and case 2's
# failing check (cb3-p2.sh).
L=/srv/tgos-lab/logs; R=/srv/tgos-lab/run
$R/cb3-e2.sh >$L/cb3-e2.log 2>&1; echo "cb3-e2 exit $?"
CASES="p1 p3" $R/cb3-audit.sh >$L/cb3-audit-p.log 2>&1; echo "cb3-audit p1 p3 exit $?"
$R/cb3-p2.sh >$L/cb3-p2.log 2>&1; echo "cb3-p2 exit $?"
echo "##### cb3-rest done $(date -u +%T)"
