cd $LAB/b; rm -rf up/var/log/journal up/var/lib/tgos
run() { cp "$2" up/lab/which; (BOOT=$1 LIMIT=300 bash go.sh); cat up/lab/out.txt | cut -c1-300; echo "-----"; }
sed "s/range(N)/range($N)/; s/range(M)/range($M)/; s#^HEATLINE#$HEAT#" $LAB/A.sh > $LAB/A1.sh
run 11111111-1111-4111-8111-111111111111 $LAB/A1.sh
run 22222222-2222-4222-8222-222222222222 $LAB/B.sh
