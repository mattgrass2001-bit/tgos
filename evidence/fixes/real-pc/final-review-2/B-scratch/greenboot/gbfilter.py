# greenboot-rs v0.16.4..v0.16.7 src/lib/greenboot.rs run_scripts(): the filter that decides which green.d entries run, ported 1:1
import glob, os, stat, sys
for entry in sorted(glob.glob(sys.argv[1] + "*")):
    st = os.stat(entry); mode = st.st_mode
    runs = stat.S_ISREG(mode) and (os.path.splitext(entry)[1] == ".sh" or bool(mode & 0o001 or mode & 0o010 or mode & 0o100))
    print(("RUNS   " if runs else "SKIPPED"), oct(mode & 0o777), entry)
