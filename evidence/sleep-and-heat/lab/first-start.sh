rm -rf /var/lib/tgos/crash/* /var/lib/tgos/problems
systemctl start lab-collect.service; echo "collect: $?"; cat /var/lib/tgos/crash/session.json; echo
python3 - <<'Y'
import time, socket
f = open("/dev/lab-in", "wb", buffering=65536); t = time.time()
for i in range(N):
    f.write(b"6 usb 1-%d: new full-speed USB device number %d using xhci_hcd\n" % (i % 9, i))
f.flush()
s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); s.connect("/run/systemd/journal/socket")
for i in range(M): s.send(b"PRIORITY=6\nSYSLOG_IDENTIFIER=game\nMESSAGE=line %d of a program that talks a lot, and says about as much in each line as a game's log\n" % i)
print(f"written in {time.time() - t:.0f} s")
Y
sleep 2
HEATLINE
sleep 1; $P stop; echo "stop: $?"; ls /var/lib/tgos/crash
journalctl --sync; du -sh /var/log/journal; journalctl --no-pager -n 3 -o short-iso
