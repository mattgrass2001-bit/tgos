import json, socket, sys
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); f = s.makefile('rw')
def cmd(c, **a):
    f.write(json.dumps({"execute": c, **({"arguments": a} if a else {})}) + "\n"); f.flush()
    while True:
        r = json.loads(f.readline())
        if 'return' in r or 'error' in r: return r
json.loads(f.readline()); cmd("qmp_capabilities")
if sys.argv[2] == "list":
    for b in cmd("query-block")["return"]:
        print(b.get("device"), b.get("qdev"), b.get("removable"), (b.get("inserted") or {}).get("file"))
elif sys.argv[2] == "eject":
    print(cmd("eject", device=sys.argv[3], force=True))
