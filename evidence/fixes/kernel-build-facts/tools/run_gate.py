import hashlib, sys, glob, datetime
sys.path.insert(0, "src")
from pathlib import Path
from tgos.policy.bootfiles import kernel_config_file_problems as k
rows = [("/tmp/ki150/img7", "0.1.7 ghcr.io/mattgrass2001-bit/tgos@sha256:2f3b51216dadbe918aed5335729beeba2026ec08b0cd77e66478d166a19b3822"),
        ("/tmp/ki150/img", "0.1.8 ghcr.io/mattgrass2001-bit/tgos@sha256:f02beaea5abbe18fb79657f3aa23b8f1a8ecaf6edfc7a9f42f4219ee3829ae73"),
        ("/tmp/kcfg/desk", "next build's desktop base ghcr.io/ublue-os/bazzite@sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f"),
        ("/tmp/kcfg/nv", "next build's NVIDIA base ghcr.io/ublue-os/bazzite-nvidia-open@sha256:42a5f8ab10f43f40998ee7ebaca9dc445e347a59439ec11b5f475bf1eb6e8d07")]
print(f"# bootfiles.kernel_config_file_problems() on the full kernel configs (E-254 and E-255, D-126), {datetime.datetime.now(datetime.UTC):%Y-%m-%dT%H:%MZ}. [] = no problem.")
print("# Each config was streamed from the image's kernel-core layer, layer digest checked (evidence/fixes/ki150/tools/fetch_config.py).")
for d, label in rows:
    for f in sorted(glob.glob(d + "/*__config")):
        p = Path(f)
        print(label)
        print("  ", p.name.split("__")[3], "config sha256", hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size, "bytes ->", k(p))
