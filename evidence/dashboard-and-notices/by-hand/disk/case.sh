A=11111111-1111-4111-8111-111111111111; B=22222222-2222-4222-8222-222222222222; C=33333333-3333-4333-8333-333333333333
start $A
[ -n "${HOUR:-}" ] || sleep ${BEFORE:-1}
break_var
sleep ${AFTER:-1}
case ${END:-off} in off) off;; cut) power_cut;; esac
grep -a "Traceback\|Error\|tgos" $W/out.$A | tail -5
echo "after the end of the first start:"; repair_var; reports
start $B; said | grep -v "^ *$" | tail -${LINES_SAID:-12}; off; echo "after the second start:"; reports
for f in "${OUT:-$W/o}"/*.txt; do echo "== $f"; cat "$f"; done
