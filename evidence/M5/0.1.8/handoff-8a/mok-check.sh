set +e
echo "--- /proc/cmdline mode: $(grep -o 'tgos.mode=[a-z]*' /proc/cmdline)"
echo "--- mokutil --sb-state: $(mokutil --sb-state | tr '\n' ' ')"
echo "--- tgos bootentries status"; tgos bootentries status; echo "exit=$?"
echo "--- tgos status --json"; tgos status --json > /run/st.json; echo "exit=$?"
python3 -c 'import json; d=json.load(open("/run/st.json")); v=d["verdict"]; print("verdict:", v["state"], "failing:", v["failing"]); [print(" ", c["id"], c["status"], c["detail"][:300]) for c in d["checks"] if c["status"] not in ("pass",)]'
echo "--- failed units: $(systemctl --failed --no-legend --plain | cut -d' ' -f1 | tr '\n' ' ')"
