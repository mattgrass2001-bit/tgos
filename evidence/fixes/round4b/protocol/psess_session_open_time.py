"""Round 4b protocol engineer, P-SESS honest margin: how long does an honest attestation keep its session open?

Reads (only reads) the audit logs the lab verifiers wrote during the genuine runs of rounds 1-4 (real agents, swtpm vTPMs =
VIRTUAL): per session the seconds between session_created (POST /v1/sessions answered) and appraised (evidence accepted).
The audit clock has a resolution of 1 s. Sessions without an appraisal are counted separately (abandoned or refused).
usage (tgos-lab): python3 -B psess_session_open_time.py [AUDIT.jsonl ...]
"""
import collections
import glob
import json
import sys

files = sys.argv[1:] or sorted(glob.glob("/srv/tgos-lab/verifier*/audit.jsonl"))
every = []
for path in files:
    created, spans, refused = {}, [], collections.Counter()
    peak, open_now = 0, set()
    for line in open(path, encoding="utf-8"):
        e = json.loads(line)
        if e["event"] == "session_created":
            created[e["session"]] = e["time"]
            open_now = {s for s in open_now if e["time"] - created[s] <= 120} | {e["session"]}
            peak = max(peak, len(open_now))
        elif e["event"] == "appraised" and e.get("session") in created:
            spans.append(e["time"] - created[e["session"]])
            open_now.discard(e["session"])
    every += spans
    print(f"{path}: {len(created)} sessions, {len(spans)} appraised; open for (s): {dict(sorted(collections.Counter(spans).items()))}; "
          f"never appraised: {len(created) - len(spans)}; most open at once: {peak}")
every.sort()
if every:
    print(f"all: {len(every)} appraised sessions, open time median {every[len(every) // 2]} s, 95 % {every[int(len(every) * .95)]} s, "
          f"max {every[-1]} s (resolution 1 s)")
