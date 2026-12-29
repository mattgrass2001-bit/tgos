. /run/kit/k-lib.sh
all > /tmp/shell0
echo "== plugged in"; plug; for i in 1 2 3 4 5; do sleep .25; picture /run/out/k1-$i; done; sleep .6; told; all; picture /run/out/k1-6
echo "== pressed"; press 5; state "after the press"; told; mounts; picture /run/out/k1-7
echo "== pulled out"; gone; pull; sleep 2; told; all
