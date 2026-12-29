# Does Plasma's shell stand still after the start menu was used five times, a full-screen window and a notice? Sourced by session.sh.
KP=$(pidof kwin_wayland)
click move 900 400; sleep 8
for i in 1 2 3 4 5; do click key 125 sleep .5 key 125 sleep .3; done; click move 900 400; sleep 2
python3 /run/kit/wlframes.py /tmp/static.csv --seconds 1000 --fullscreen --pace 5000 & sleep ${WAIT3:-8}; windows
timeout 8 notify-send --app-name=TGOS "Ordinary" "text" && echo "the shell answered" || echo "NO ANSWER"
sleep 1; for t in /proc/$SHELL_PID/task/*; do echo "$(cat $t/comm) $(cat $t/wchan)"; done | sort | uniq -c
