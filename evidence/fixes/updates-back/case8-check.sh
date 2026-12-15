#!/usr/bin/env bash
# Old check (updates-back-test.sh:107-109, 401) vs proposed check, on menu strings from the run's log.
C='0.1.10#72f7e5386bc2'; A='0.1.8#281381ca53df'; B='0.1.9#fe1bff60fdd5'
old() { local s=$1 p="+$C | *$A"; [[ "$s" == "$p" || "$s" == "$p | "* ]]; }
new() { local s=$1; [[ ( "$s" == "+$C" || "$s" == "+$C | "* ) && " $s " == *" *$A "* ]]; }
for s in \
  "+$C | $B | *$A" \
  "+$C | *$A | $B" \
  "*$A | $B" \
  "$B | *$A" \
  "+$B | *$A | $B" \
  "+$C | *$B | $A" \
  "*$C | $A" ; do
  printf '%-60s old=%s new=%s\n' "$s" "$(old "$s" && echo ok || echo FAIL)" "$(new "$s" && echo ok || echo FAIL)"
done
