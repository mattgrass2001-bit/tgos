"""Property: if initrd_bypass_problems(cmd)==[] then the kernel (ref port of next_arg + obsolete_checksetup + early_param)
has a root= that starts with UUID=/LABEL=, no initrd/initrdmem early param, and rootfstype names only block fs."""
import random, sys
sys.path.insert(0, "/tmp/ki150-review")
from fuzz_next_arg_lib import ref_parse
from tgos.policy import bootfiles, cmdline as kcmd

def kernel_view(line):
    toks, _ = ref_parse(("BOOT_IMAGE=/v " + line).encode("utf-8").decode("latin-1"))
    root = None; fst = None; early = []
    for name, val in toks:
        if val is not None and name == "root": root = val[:63]
        if val is not None and name == "rootfstype": fst = val
        if name.replace("-", "_") in ("initrd", "initrdmem"): early.append((name, val))
    return root, fst, early

VOC = ["root=UUID=a", "root=LABEL=b", "root=/dev/sda1", "root=PARTUUID=1", "rootfstype=btrfs", "rootfstype=tmpfs", "rootfstype=",
       "initrd=1,2", "initrdmem=1,2", "initrd", "--", '"root=/dev/sda"', 'root="/dev/sda"', 'root="UUID=a"', 'ro"ot=/dev/x"',
       "rw", "quiet", '"', "=", "root=UUID=a\"", '"--"', "root-=x", "rootfstype=ext4", "\xa0root=/dev/sda", "ini-trd=1,2", "initrd=\"1,2\""]
random.seed(7)
def test_prop():
    viol = 0
    for _ in range(60000):
        line = random.choice([" ", "  ", "\t", "\xa0"]).join(random.choice(VOC) for _ in range(random.randint(1, 5)))
        cmd = kcmd.parse(line, strip_image=False)
        probs = bootfiles.initrd_bypass_problems(cmd)
        root, fst, early = kernel_view(line)
        if probs == [] and root is not None or probs == []:
            ok = root is not None and root.startswith(("UUID=", "LABEL=")) and not early
            ok = ok and (fst is None or all(n in ("btrfs", "xfs", "ext4") for n in fst.split(",")))
            if not ok:
                viol += 1
                print("VIOLATION", repr(line), root, fst, early)
    assert viol == 0
