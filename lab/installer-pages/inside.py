"""Loaded by every Python program inside the container of lab/installer-pages/run.py (as sitecustomize.py). It does something in two of them: in the installer's window program it runs the
code that run.py sends, between two of its own steps as if it were its own; in the installer's program for disks it adds the made-up disks of $DISKS."""
import os
import sys

WORDS = getattr(sys, "orig_argv", [])


def disks():
    """Disks that exist only in the installer's own list. Each is a file without content but its real partition table, so the installer reads and counts as on a PC."""
    import parted
    from blivet.devices import DiskDevice, PartitionDevice
    from blivet.devicetree import DeviceTree
    from blivet.formats import get_format
    from blivet.size import Size
    from blivet.tasks.availability import ExternalResource
    populate = DeviceTree.populate
    ExternalResource.availability_errors = property(lambda self: [])            # this machine's kernel lacks btrfs, and nothing here formats a disk

    class Whole(DiskDevice):                                        # the size of a real disk stands in /sys
        removable = property(lambda self: self.bus == "usb")

        def read_current_size(self):
            return Size(os.path.getsize(self.path))

    class Part(PartitionDevice):
        def read_current_size(self):
            return Size(self.parted_partition.geometry.length * 512) if self.parted_partition else Size(0)

    def table(path, parts):
        device = parted.getDevice(path)
        new, at = parted.freshDisk(device, "gpt"), 2048
        for kind, size, _label in parts:
            end = device.length - 2049 if size == "rest" else at + int(Size(size)) // 512 - 1
            new.addPartition(parted.Partition(new, parted.PARTITION_NORMAL, geometry=parted.Geometry(device, start=at, end=end)), constraint=device.optimalAlignedConstraint)
            at = (end // 2048 + 1) * 2048
        new.commitToDevice()

    def with_ours(self, *args, **kw):
        populate(self, *args, **kw)
        for n, disk in enumerate(filter(None, os.environ["DISKS"].split(";"))):
            name, size, model, *parts = disk.split(",")             # nvme0n1,1000GB,Samsung SSD 980 1TB,vfat:100MiB:SYSTEM,ntfs:400GiB:Windows
            path, parts, new = "/dev/" + name, [p.split(":") for p in parts], not os.path.exists("/dev/" + name)
            if new:
                with open(path, "wb") as f:
                    f.truncate(int(Size(size)))
                if parts:
                    table(path, parts)
            whole = Whole(name, size=Size(os.path.getsize(path)), exists=True, model=model, vendor="", serial=f"MADEUP{n:04}", bus="usb" if name == "sdu" else "nvme")
            self._add_device(whole)
            if parts:
                whole.format = whole.original_format = get_format("disklabel", device=path, labelType="gpt", exists=True)
            for i, (kind, _size, label) in enumerate(parts, 1):
                one = f"{name}p{i}" if name[-1].isdigit() else f"{name}{i}"
                open("/dev/" + one, "a").close()
                part = Part(one, parents=[whole], exists=True)
                self._add_device(part)
                part.format = part.original_format = get_format(kind, device=part.path, exists=True, label=label)
    DeviceTree.populate = with_ours


def listen():
    import threading
    import time
    space = {}

    def loop():
        while not hasattr(sys.modules.get("pyanaconda.ui.gui"), "GraphicalExceptionHandlingIface"):      # two threads that load GTK at once break it
            time.sleep(.05)
        while True:
            time.sleep(.05)
            try:
                with open("/share/do.py") as f:
                    code = f.read()
                os.unlink("/share/do.py")
            except OSError:
                continue
            from gi.repository import GLib
            GLib.idle_add(run, code)

    def run(code):
        import contextlib
        import io
        import traceback
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                exec(compile(code, "sent by run.py", "exec"), space)
            except BaseException:
                traceback.print_exc(file=out)
        with open("/share/said.tmp", "w") as f:
            f.write(out.getvalue())
        os.rename("/share/said.tmp", "/share/said-" + code.partition("\n")[0].strip("# "))
        return False
    threading.Thread(target=loop, daemon=True).start()


class BeforeTheDisks:
    """Asked for each module that Python is about to load. The made-up disks go in just before the installer's own code for disks, because blivet can't be loaded as early as this file."""
    @staticmethod
    def find_spec(name, *_):
        if name == "pyanaconda.modules.storage.storage":
            sys.meta_path.remove(BeforeTheDisks)
            disks()


if any(w.endswith("/anaconda") for w in WORDS):
    listen()
elif "pyanaconda.modules.storage" in WORDS and os.environ.get("DISKS"):
    sys.meta_path.insert(0, BeforeTheDisks)
