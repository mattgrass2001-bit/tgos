. /run/kit/r-lib.sh
python3 -W ignore /run/kit/port.py default 14 & P=$!
sleep 1.5; cards before; press 1.5; cards "after a press"; press .5; sleep 3; state "a running program without a window: it is started after 3 s"
wait $P; pkill -x kwrite; sleep 1
python3 -W ignore /run/kit/port.py default 1; sleep .5; cards; press 1; state "ended program, after 1 s"; sleep 3.5; state "after 4.5 s"; cards
python3 -W ignore /run/kit/port.py default 8 & P=$!; sleep 1.5; mini org.kde.kwrite; press 5; state "with a window of the program there"; picture /run/out/r4-w; cards; wait $P
pkill -x kwrite; python3 -W ignore /run/kit/port.py "" 5 Answer & sleep 1.5; picture /run/out/r4; python3 -W ignore /run/kit/reader.py | grep Answer; python3 -W ignore /run/kit/reader.py Answer; sleep 1; cards "after its button"
