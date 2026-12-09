import importlib.util, sys
from pathlib import Path
REPO = Path("/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569")
spec = importlib.util.spec_from_file_location("rv", REPO / "tools" / "refvalues.py")
rv = importlib.util.module_from_spec(spec); spec.loader.exec_module(rv)
for f in sys.argv[1:]:
    data = Path(f).read_bytes()
    info = rv.describe_grub(data)
    print(f"== {f}\n   authenticode {info['authenticode_sha256']}  file {info['file_sha256'][:16]}")
    print(f"   is_grub={rv.is_grub(data)}  objects={info['objects']}  refused={info['refused_objects']}")
    print(f"   verified shim-vendor signatures: {rv.vendor_signed(info)}  sbat: {info['sbat'].splitlines()[-1]}")
