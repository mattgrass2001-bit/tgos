#!/bin/bash
# What run.txt was made with; about a quarter of an hour.
cd "$(dirname "$0")" || exit 1
image=../../../../image/files/usr/libexec/tgos/tgos-game-memory
echo "== a change of level (levels.py): the game gives back memory and files / maps other files instead / the same while it reads 300 MiB of new files each second"
python3 -B levels.py 100 ../tried/files-by-process.py ../tried/before-the-last-check.py $image
echo; echo "== a program runs away, is ended, and is started again some seconds later (again.py)"
python3 -B again.py 80 ../tried/before-the-last-check.py $image
echo; echo "== a launcher is open beside the game, the kernel has taken its files, and a browser needs a part of what is left (launcher.py)"
python3 -B launcher.py 300 ../tried/before-the-last-check.py ../tried/repairs-of-the-last-check.py $image
echo; echo "== a helper maps the files of the game and does not read them again; later the game gives files back, and a browser needs a part of what is left (helper.py)"
python3 -B helper.py 300 ../tried/before-the-last-check.py ../tried/repairs-of-the-last-check.py ../tried/as-measured-last.py $image
echo; echo "== made-up PCs and shortages (search.py)"
for from in 5000 7000 8000; do python3 -B search.py $image $from $((from + 400)) 600 10; done
echo; echo "== the last two versions, for a game with one process (same.py)"
python3 -B same.py ../tried/as-measured-last.py $image 20000 21000
