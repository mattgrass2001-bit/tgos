"""Names of the packages in an rpmdb.sqlite (rpm's header blobs: index count, data length, 16-byte entries, data; tag 1000 = NAME)."""
import sqlite3
import struct
import sys

db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
names = []
for (blob,) in db.execute("SELECT blob FROM Packages"):
    il, dl = struct.unpack(">II", blob[:8])
    data = blob[8 + 16 * il:]
    for k in range(il):
        tag, typ, off, cnt = struct.unpack(">IIiI", blob[8 + 16 * k:24 + 16 * k])
        if tag == 1000:
            names.append(data[off:data.index(b"\0", off)].decode())
            break
print("\n".join(sorted(names)))
