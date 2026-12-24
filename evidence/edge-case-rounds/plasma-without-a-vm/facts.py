# Stand-ins for the files that root writes, then the programs of TGOS that send the notices: facts.py login, update or crash
import sys, json, time
from pathlib import Path
from tgos.dashboard import notice, sources
B="11111111-2222-3333-4444-555555555555"
sources.local_boot_id=lambda *a: B
st={"schema":"x","meta":{"boot_id":B},"verdict":{"state":"not_met","failing":["SB-1"],"unverified":[],"not_evaluated":[]},"checks":[]}
up={"format":notice.UPDATE_FORMAT,"boot_id":B,"kind":"updated","left":"0.9.0","now":"0.9.1"}
def read(p):
    return (st if p==sources.STATUS_SNAPSHOT else up, None, None)
notice.wait_for_status.__defaults__=(read,sources.local_boot_id)+notice.wait_for_status.__defaults__[2:]
notice.wait_for_update_note.__defaults__=(read,sources.local_boot_id)+notice.wait_for_update_note.__defaults__[2:]
crash=[{"id":"system-crash-20261224T090000Z","when":time.time()-3600,"version":"0.9.1","reason":"panic","notice":True,"panic":True,"last_restart":True}]
w=sys.argv[1]
if w=="login": notice.main()
if w=="update": notice.update_main()
if w=="crash": notice.crash_main(found=lambda: crash, version=lambda:"0.9.1", stopped=lambda: False)
