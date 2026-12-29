#!/bin/bash
# What run-e955.txt was made with (its lines ran two at a time and were joined in this order); about half an hour. run.txt is from the version before (tried/before-e955.py), without the last five parts.
cd "$(dirname "$0")" || exit 1
image=../../../../image/files/usr/libexec/tgos/tgos-game-memory
echo "== the programs (sha256sum)"
sha256sum ../tried/{files-by-process,before-the-last-check,repairs-of-the-last-check,as-measured-last,before-e955,left-out-e955,no-limit-for-steam-e955,room-beside-files-e955}.py $image; echo
echo "== a change of level (levels.py): the game gives back memory and files / maps other files instead / the same while it reads 300 MiB of new files each second"
python3 -B levels.py 100 ../tried/files-by-process.py ../tried/before-the-last-check.py ../tried/before-e955.py $image
echo; echo "== a program runs away, is ended, and is started again some seconds later (again.py)"
python3 -B again.py 80 ../tried/before-the-last-check.py ../tried/before-e955.py $image
echo; echo "== a launcher is open beside the game, the kernel has taken its files, and a browser needs a part of what is left (launcher.py)"
python3 -B launcher.py 300 ../tried/before-the-last-check.py ../tried/repairs-of-the-last-check.py ../tried/before-e955.py $image
echo; echo "== a helper maps the files of the game and does not read them again; later the game gives files back, and a browser needs a part of what is left (helper.py)"
python3 -B helper.py 300 ../tried/before-the-last-check.py ../tried/repairs-of-the-last-check.py ../tried/as-measured-last.py ../tried/before-e955.py $image
echo; echo "== made-up PCs and shortages (search.py)"
for from in 5000 7000 8000; do python3 -B search.py $image $from $((from + 400)) 600 10; done
echo; echo "== the last two versions, for a game with one process (same.py)"
python3 -B same.py ../tried/as-measured-last.py ../tried/before-e955.py 20000 21000
python3 -B same.py ../tried/before-e955.py $image 20000 21000
echo; echo "== a game near the bound or above it (bound.py)"
python3 -B bound.py 100 ../tried/before-e955.py $image
echo; echo "== made-up PCs and shortages with a game above the bound (search.py)"
for program in ../tried/before-e955.py $image; do python3 -B search.py $program 5000 5400 600 6 large; done
echo; echo "== two of Steam's apps at once (second.py); left-out-e955.py leaves out the one that has grown most"
python3 -B second.py 100 ../tried/before-e955.py ../tried/left-out-e955.py $image
echo; echo "== Steam's own group fills the memory (steam.py); no-limit-for-steam-e955.py gives it no limit at which its client would end"
python3 -B steam.py 60 ../tried/before-e955.py ../tried/no-limit-for-steam-e955.py $image
echo; echo "== made-up PCs and shortages of the review of step 14 (review.py)"
python3 -B review.py 100 ../tried/before-e955.py $image
