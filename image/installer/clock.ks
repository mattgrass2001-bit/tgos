# TGOS installer fragment (both ISO variants): the PC's clock chip.
#
# Windows keeps the chip on local time. Anaconda (45.30) respects that: if it finds a Windows, it tells the new system so (/etc/adjtime: LOCAL). But it leaves UTC in the chip:
#   * its own system has no time zone, so its last step for the clock, `hwclock --systohc --local`, writes UTC;
#   * chronyd's `rtcsync` puts the kernel into the mode in which it writes the time into the chip by itself, in UTC, right after the first answer from the network and then every
#     11 minutes. Stopping chronyd does not end that.
# Windows and the first start of TGOS were six hours ahead (a real PC, 2026-12-10, DEVELOPMENT.md E-064). Because of the second point it was enough to start the installer and to quit.

# Until the installation runs, nobody writes the chip. This section runs before Anaconda starts chronyd.
%pre
# "makestep 1.0 -1": Anaconda sets the clock from the chip when it has searched the disks, often just after chronyd has corrected it. chronyd must be able to correct it again (Fedora's
# file allows that only for the first three answers). Without this section the kernel had written the chip by then, and setting the clock from it did no harm.
sed -i -E 's/^[[:space:]]*rtcsync/#&/; s/^[[:space:]]*makestep.*/makestep 1.0 -1/' /etc/chrony.conf
# When this kernel started, as the clock says now. The clock has read the chip at that moment and nothing has changed it yet.
echo $(( $(date +%s) - $(cut -d. -f1 /proc/uptime) )) >/run/tgos-clock-at-start
exit 0
%end

# The chip gets what the new system will read there. TGOS's other sections come later, so one of them that stops the installation does not leave UTC in the chip of a PC with Windows.
# Never fatal: a wrong clock is no reason to throw an installation away. The installer's system is small (it has no `timeout`, for example); every program here gives up by itself.
%post --nochroot --log=/mnt/sysroot/root/tgos-ks-clock.log
export LC_ALL=C
CHIP=/sys/class/rtc/rtc0; ZONE=:/mnt/sysroot/etc/localtime; MODE=$(sed -n 3p /mnt/sysroot/etc/adjtime)
[[ "$MODE" == LOCAL ]] || { MODE=UTC; ZONE=UTC0; }
chip() { echo "$(cat $CHIP/date) $(cat $CHIP/time)"; }
seconds() { date -u -d "$1" +%s; }
up() { cut -d. -f1 /proc/uptime; }
echo "TGOS: the new system takes the clock chip for $MODE, its time zone is $(readlink /mnt/sysroot/etc/localtime | sed 's|.*zoneinfo/||')"
echo "TGOS: now the installer's clock says $(date -u '+%F %T') UTC and the chip says $(chip)"

# Is the installer's clock right? Not if it only runs on from what it has read in the chip: with Windows on the PC that was local time, which Anaconda takes for UTC. And not if Anaconda
# has put it forward to the time when this medium was made, which it does with a clock that is older (then the PC seems to have started just before that time).
boot=$(( $(date +%s) - $(up) )); start=$(cat /run/tgos-clock-at-start || echo "$boot"); made=$(date -r /.buildstamp +%s || echo 0)
by=""
if (( boot < start - 60 || boot > start + 60 )) && (( boot < made - 900 || boot > made )); then by="somebody has set it"; fi
chronyc -n tracking | grep -E '^Leap status +: (Normal|Insert|Delete)' && by="it comes from the network"
echo "TGOS: is the installer's clock right? ${by:-nobody knows: there was no network time, and nobody has set it}"

# To set the clock once ends the kernel's own writing: the clock counts as "not synchronised" from then on. chronyd must not start it again.
systemctl stop chronyd
if [[ "$MODE" == LOCAL && -z "$by" ]]; then
  echo "TGOS: so the chip goes on from what it said when the installer started: that was Windows' time"
  ZONE=UTC0; date -s "@$(( start + $(up) ))" >/dev/null
else
  date -s "@$(date +%s.%N)" >/dev/null
fi
for _ in 1 2 3; do
  TZ=$ZONE hwclock --noadjfile --localtime --systohc
  want=$(TZ=$ZONE date '+%F %T'); have=$(chip); off=$(( $(seconds "$have") - $(seconds "$want") ))
  if (( off >= -2 && off <= 2 )); then echo "TGOS: the chip says $have now, as the new system expects it"; exit 0; fi
  echo "TGOS: the chip says $have instead of $want"
done
echo "TGOS: WARNING: the clock chip could not be set. Windows or the first start of TGOS may show a wrong time"
exit 0
%end

# KI-51: an installation that stops between Anaconda's own step for the clock and the section above (users, add-ons, initramfs, the realm, bootc-image-builder's
# `%post --erroronfail`) leaves UTC in the chip of a PC with Windows. After a fatal error, and when somebody quits the installer, Anaconda runs the %onerror sections outside
# the new system (45.30: pyanaconda/exception.py, _run_kickstart_scripts; pyanaconda/core/util.py, ipmi_abort). Anaconda writes LOCAL into the new system's /etc/adjtime
# right after its own step for the chip (pyanaconda/modules/timezone: ConfigureHardwareClockTask, then ConfigureTimezoneTask). Only then does the chip need the section above,
# and this section runs the same code, line for line. Before that nobody has written the chip (the %pre above), and when Anaconda chose UTC (it found no Windows),
# UTC is right: it writes nothing. (This takes the image to bring no /etc/adjtime of its own; TGOS's files have none.)
# It also writes nothing once the section above or this one has run: a second run, without chronyd, could take a clock that came from the network for one nobody knows,
# and write UTC over the right time. The section above has run when Anaconda has opened its log. Never fatal.
%onerror --log=/tmp/tgos-ks-clock-onerror.log
[[ "$(sed -n 3p /mnt/sysroot/etc/adjtime 2>/dev/null)" == LOCAL ]] || { echo "TGOS: the new system does not take the clock chip for local time: the chip is left as it is"; exit 0; }
[[ ! -e /mnt/sysroot/root/tgos-ks-clock.log && ! -e /run/tgos-clock-onerror-ran ]] || { echo "TGOS: the clock section has run already: the chip is left as it is"; exit 0; }
echo >/run/tgos-clock-onerror-ran
export LC_ALL=C
CHIP=/sys/class/rtc/rtc0; ZONE=:/mnt/sysroot/etc/localtime; MODE=$(sed -n 3p /mnt/sysroot/etc/adjtime)
[[ "$MODE" == LOCAL ]] || { MODE=UTC; ZONE=UTC0; }
chip() { echo "$(cat $CHIP/date) $(cat $CHIP/time)"; }
seconds() { date -u -d "$1" +%s; }
up() { cut -d. -f1 /proc/uptime; }
echo "TGOS: the new system takes the clock chip for $MODE, its time zone is $(readlink /mnt/sysroot/etc/localtime | sed 's|.*zoneinfo/||')"
echo "TGOS: now the installer's clock says $(date -u '+%F %T') UTC and the chip says $(chip)"

# Is the installer's clock right? Not if it only runs on from what it has read in the chip: with Windows on the PC that was local time, which Anaconda takes for UTC. And not if Anaconda
# has put it forward to the time when this medium was made, which it does with a clock that is older (then the PC seems to have started just before that time).
boot=$(( $(date +%s) - $(up) )); start=$(cat /run/tgos-clock-at-start || echo "$boot"); made=$(date -r /.buildstamp +%s || echo 0)
by=""
if (( boot < start - 60 || boot > start + 60 )) && (( boot < made - 900 || boot > made )); then by="somebody has set it"; fi
chronyc -n tracking | grep -E '^Leap status +: (Normal|Insert|Delete)' && by="it comes from the network"
echo "TGOS: is the installer's clock right? ${by:-nobody knows: there was no network time, and nobody has set it}"

# To set the clock once ends the kernel's own writing: the clock counts as "not synchronised" from then on. chronyd must not start it again.
systemctl stop chronyd
if [[ "$MODE" == LOCAL && -z "$by" ]]; then
  echo "TGOS: so the chip goes on from what it said when the installer started: that was Windows' time"
  ZONE=UTC0; date -s "@$(( start + $(up) ))" >/dev/null
else
  date -s "@$(date +%s.%N)" >/dev/null
fi
for _ in 1 2 3; do
  TZ=$ZONE hwclock --noadjfile --localtime --systohc
  want=$(TZ=$ZONE date '+%F %T'); have=$(chip); off=$(( $(seconds "$have") - $(seconds "$want") ))
  if (( off >= -2 && off <= 2 )); then echo "TGOS: the chip says $have now, as the new system expects it"; exit 0; fi
  echo "TGOS: the chip says $have instead of $want"
done
echo "TGOS: WARNING: the clock chip could not be set. Windows or the first start of TGOS may show a wrong time"
exit 0
%end
