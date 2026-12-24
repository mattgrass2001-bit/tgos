import fcntl, os, sys
r, w = os.pipe2(os.O_DIRECT)
fcntl.fcntl(w, fcntl.F_SETPIPE_SZ, 1 << 20)
os.symlink(f"/proc/{os.getpid()}/fd/{r}", "/dev/kmsg")
os.mkfifo("/dev/lab-in"); keep = os.open("/dev/lab-in", os.O_RDWR)
print("relay", os.getpid(), flush=True)
seq = 0
for line in os.fdopen(keep, "rb", 65536):
    seq += 1
    pri, _, text = line.rstrip(b"\n").partition(b" ")
    os.write(w, b"%s,%d,%d,-;%s\n" % (pri, seq, seq, text))
