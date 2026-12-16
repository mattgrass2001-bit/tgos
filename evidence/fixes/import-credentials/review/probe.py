import sys
sys.path.insert(0,"src"); sys.path.insert(0,"tests")
from tgos.policy import cmdline as k
base="ro tgos.mode=protected"
for w in ['systemd.import_credentials="yes"','"systemd.import_credentials=yes"','systemd.import_credentials=\'1\'','systemd.import_credentials=no\\ yes',
          'systemd.import_credentials=yes\\','systemd.import_credentials=" no"','systemd.import_credentials= yes','systemd.import_credentials=no systemd.import_credentials',
          'systemd.import_credentials=NO','systemd.import_credentials=no\tsystemd.import_credentials=yes','Systemd.Import_Credentials=yes','systemd.import-credentials','systemd.import_credentials=0x1','systemd.import_credentials=2',
          'rd.systemd.import_credentials=yes','systemd.import_credentials=no -- systemd.import_credentials=yes', 'systemd.import_credentials=\\no','systemd.import_credentials=n"o"', 'systemd.import_credentials=yes#','systemd.import.credentials=yes','systemd.import_credentials.=yes','systemd..import_credentials=yes','systemd.import_credentials ']:
    c=k.parse(base+" systemd.import_credentials=no "+w)
    print(repr(w), "->", [x for x in k.unit_control_params(c) if "import" in x][:1] or "NOT COUNTED", [(a,b) for a,b,_,r in c.userspace_tokens if "import" in a])
