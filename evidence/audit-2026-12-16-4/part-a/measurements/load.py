"""A4-1/A4-2 load measurement: 8 attack threads (the per-address connection limit) send the even-modulus EK with the
5 + 11 DSA chain to one in-process Verifier; meanwhile an honest SimTPM session request is timed. UNIT."""
import sys, time, threading, statistics, os
sys.path.insert(0, "/tmp/audit4/part-a/repo/tests"); sys.path.insert(0, "/tmp/audit4/part-a/repo/src")
sys.path.insert(0, "/tmp/audit4/part-a/proof-tests")  # imports test_a4_session_cost
import tempfile
from pathlib import Path
import test_ima_seal as S
import test_a4_session_cost as T
from cryptography.hazmat.primitives.asymmetric import dsa
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

tmp = Path(tempfile.mkdtemp())
k = dsa.generate_private_key(2048)
real = [T._ca(k.public_key(), k, 100 + i) for i in range(5)]
decoys = [T.with_spki(T._ca(k.public_key(), k, 200 + i), T.big_dsa_spki(i)) for i in range(11)]
area, pub = T.even_l1_area()
(tmp / "sim").mkdir(); sim = S.SimTPM(tmp / "sim")
trust = ekcert.TrustStore(); trust.add_file(sim.ca_path, "virtual", label="anchor")
v = Verifier(trust, S.WK, tmp / "state")
attack = T._request(area, sim.ak_public, T._leaf(pub, k), real + decoys)
honest = {"ek_public": S._b64(sim.ek_public), "ak_public": S._b64(sim.ak_public), "ek_certificate": S._b64(sim.ek_cert_der),
          "challenge": S._b64(b"12345678")}

def honest_latency(n=20):
    out = []
    for _ in range(n):
        t = time.perf_counter(); v.create_session(honest, client="192.0.2.1"); out.append(time.perf_counter() - t)
        v.sessions.clear()
    return out

base = honest_latency()
stop = threading.Event(); done = [0]
def attacker():
    while not stop.is_set():
        try: v.create_session(attack, client="203.0.113.9")
        except ValueError: done[0] += 1
ths = [threading.Thread(target=attacker) for _ in range(8)]
c0 = time.process_time(); w0 = time.perf_counter()
for t in ths: t.start()
time.sleep(1.0)
loaded = honest_latency()
time.sleep(3.0)
stop.set()
for t in ths: t.join()
wall, cpu = time.perf_counter() - w0, time.process_time() - c0
print(f"cpus available: {os.cpu_count()}")
print(f"honest create_session alone: median {statistics.median(base)*1000:.1f} ms, max {max(base)*1000:.1f} ms")
print(f"honest create_session during attack: median {statistics.median(loaded)*1000:.1f} ms, max {max(loaded)*1000:.1f} ms")
print(f"attack: {done[0]} refused requests (400, no session) in {wall:.1f} s wall; process CPU {cpu:.1f} s "
      f"({cpu/wall:.1f} cores busy); open sessions {len(v.sessions)}")
