. /run/kit/n-lib.sh
mkdir -p ~/Pictures/sub; echo hello > ~/Pictures/run.exe; echo a > ~/Pictures/a.txt
dolphin ~ >/dev/null 2>&1 & sleep 4; pkill -x dolphin; sleep .5
WAIT=4; PIC2=1; PIC=1
job() { python3 /run/kit/job.py $1 & sleep 2; }
for j in $JOBS; do try $j job $j; done
