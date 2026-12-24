# DB-02: pop-ups are off for the dashboard in KDE's notification settings (popups-off.pre), then every notice of TGOS is sent. LOUD=1 is the control.
for w in login update crash; do python3 /run/kit/facts.py $w & done
(/usr/libexec/tgos/tgos-show-notice --urgency=critical --icon=drive-harddisk "The disk X is failing" "Copy your files to another disk now"; echo "tgos-show-notice, urgent: exit $?") &
python3 - <<'P'
import importlib.machinery, importlib.util, os, types
from pathlib import Path
l = importlib.machinery.SourceFileLoader("dh", "/usr/libexec/tgos/tgos-disk-health"); s = importlib.util.spec_from_loader("dh", l); dh = importlib.util.module_from_spec(s); l.exec_module(dh)
os.statvfs = lambda p: types.SimpleNamespace(f_flag=os.ST_RDONLY)
dh.tell_read_only(Path.home(), Path(os.environ["XDG_RUNTIME_DIR"]) / "tgos")
P
sleep 12
echo "== notices on the screen:"; windows | grep NOTICE
echo "== noted as told:"; find $XDG_RUNTIME_DIR/tgos ~/.local/state/tgos -type f
echo "== held back: $(held_back)"
