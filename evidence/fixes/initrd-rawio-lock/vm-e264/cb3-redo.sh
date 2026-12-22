#!/usr/bin/bash
# The cases on cb3eb86 that need another try: (e) with the fixed wait, E-265's case 3 (and the shared objects for case 1), case 2 with
# the whole trigger taken away.
L=/srv/tgos-lab/logs; R=/srv/tgos-lab/run
$R/cb3-e2.sh >$L/cb3-e2b.log 2>&1; echo "cb3-e2 exit $?"
$R/cb3-p3.sh >$L/cb3-p3.log 2>&1; echo "cb3-p3 exit $?"
$R/cb3-p2.sh >$L/cb3-p2b.log 2>&1; echo "cb3-p2 exit $?"
echo "##### cb3-redo done $(date -u +%T)"
