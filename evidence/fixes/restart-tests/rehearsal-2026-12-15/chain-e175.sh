#!/usr/bin/bash
# After the first rehearsal (0.1.7): E-170's greenboot journal, then E-175's extras on 0.1.7, the rehearsal on 0.1.8 and its extras.
cd /work/tgos; R=/srv/tgos-lab/run; G=/srv/tgos-lab/logs
bash $R/greenboot-journal.sh > $G/greenboot-journal.log 2>&1
bash $R/rehearsal-extra.sh m6-protected-0.1.7 > $G/rehearsal-extra-017.log 2>&1
bash $R/rehearsal.sh m6-protected-0.1.8 > $G/rehearsal-018.log 2>&1; echo "##### rehearsal-018 exit $?" >> $G/rehearsal-018.log
bash $R/rehearsal-extra.sh m6-protected-0.1.8 > $G/rehearsal-extra-018.log 2>&1
echo "##### chain-e175 done $(date -u +%T)" >> $G/rehearsal-extra-018.log
