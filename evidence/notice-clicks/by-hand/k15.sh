. /run/kit/k-lib.sh
# a press on "USB Device Detected" while the drive can't be read yet
python3 -W ignore /run/kit/usbnote.py & ( sleep 2.5; pkill -USR1 -f udisks.py ) & sleep 1; click 1730 45; sleep 5; state "5 s after the press"; told; mounts; picture /run/out/k15
