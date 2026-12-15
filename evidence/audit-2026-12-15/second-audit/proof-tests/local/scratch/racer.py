# Runs as nobody: keeps creating short-lived processes that enter a new user namespace (full caps there) and exit.
import os, sys, time
end = time.time() + float(sys.argv[1])
while time.time() < end:
    pid = os.fork()
    if pid == 0:
        try:
            os.unshare(os.CLONE_NEWUSER)
            # set comm so the scan can name it
            with open("/proc/self/comm", "w") as f:
                f.write("userns-racer")
            # a few threads to widen the window
            import threading
            ts = [threading.Thread(target=time.sleep, args=(0.002,)) for _ in range(4)]
            [t.start() for t in ts]; [t.join() for t in ts]
        except Exception as e:
            print("child error", e, file=sys.stderr, flush=True)
        os._exit(0)
    os.waitpid(pid, 0)
