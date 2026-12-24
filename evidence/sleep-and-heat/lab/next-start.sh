python3 - <<'Y'
import os, glob
for f in glob.glob("/var/log/journal/*/*"):
    d = os.open(f, os.O_RDONLY); os.fsync(d); os.posix_fadvise(d, 0, 0, os.POSIX_FADV_DONTNEED); os.close(d)
Y
time systemctl start lab-collect.service; journalctl --no-pager -b -o cat -u tgos-crash-report.service | grep -v pids.max; cat /run/tgos-crash/allow; ls /var/lib/tgos/problems; cat /var/lib/tgos/problems/*.txt
W=$(date -d "$(ls -l --time-style=full-iso /var/log/journal/*/* >/dev/null; date)" +%s); time journalctl --quiet --no-pager --output=json --output-fields=MESSAGE --boot=11111111111141118111111111111111 --since=@$((W-300)) --until=@$((W+2)) --lines=2000 _TRANSPORT=kernel SYSLOG_IDENTIFIER=kernel | wc -l; journalctl --list-boots --no-pager
