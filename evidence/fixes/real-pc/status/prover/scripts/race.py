"""warnings.catch_warnings() in measured._load_certificate under threads (the verifier serves requests in threads).
Counts warnings that get through, filters that leak, and (with a global 'error' filter) authorities that end unparsed."""
import sys, threading, warnings, time
sys.path.insert(0, sys.argv[1] + "/src")
sys.dont_write_bytecode = True
from tgos.policy import measured
mode = sys.argv[2]; sys.setswitchinterval(float(sys.argv[3]) if len(sys.argv) > 3 else 0.005)
cert = open("certs/serial0.der", "rb").read()
payload = b"\x11" * 16 + cert   # EFI_SIGNATURE_DATA: owner GUID + certificate
if mode == "error":
    warnings.simplefilter("error")
else:
    warnings.simplefilter("default")
shown = []
warnings.showwarning = lambda *a, **k: shown.append(str(a[0])[:30])
before = list(warnings.filters)
unparsed = [0]; done = [0]
def work():
    for _ in range(3000):
        a = measured._cert_authority("db", payload)
        if a.kind != "x509":
            unparsed[0] += 1
        done[0] += 1
ts = [threading.Thread(target=work) for _ in range(8)]
t = time.monotonic()
for x in ts: x.start()
for x in ts: x.join()
after = list(warnings.filters)
print(f"mode={mode} loads={done[0]} warnings shown={len(shown)} unparsed={unparsed[0]} "
      f"filters before={len(before)} after={len(after)} leaked={[f[1].pattern if f[1] else None for f in after if f not in before]} "
      f"took {time.monotonic()-t:.1f}s")
# the same loads in one thread: the control
shown.clear(); unparsed[0] = 0
for _ in range(3000):
    if measured._cert_authority("db", payload).kind != "x509": unparsed[0] += 1
print(f"  control, one thread: warnings shown={len(shown)} unparsed={unparsed[0]}")
