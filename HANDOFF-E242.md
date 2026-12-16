# Hand-off: E-242 (KI-146, credentials on the protected and the General entry), stopped on 2026-12-16 at 14:40 UTC

The owner restarted the PC. The script ([e242.sh](evidence/fixes/import-credentials/vm-e242/e242.sh), reviewed before its first run:
5 points changed) was running and was stopped; its partial log is
[e242-run1-stopped-by-restart.log](evidence/fixes/import-credentials/vm-e242/e242-run1-stopped-by-restart.log). Run it again from the
start (it reverts tgos-dev to m6-protected-0.1.8 itself), then write the record. localhost/tgos:dev is dev 750f390 (c999b500...).
Then E-231 A (/srv/tgos-lab/run/e231-a.sh, ready), B, E-252, then E-270/E-272.
