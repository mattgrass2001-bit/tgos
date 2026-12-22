#!/bin/sh
# Usage: run-suites.sh <output> <description> <kunitconfig> <build dir>
# Boots one user-mode kernel per KUnit suite, because a crash in one suite
# otherwise ends the run for all later ones. The suite names come from the
# sources: "kunit.py --list_tests" loses names at random in this container.
W=<work>
cd $W/linux || exit 1
D=drivers/gpu/drm/amd/display/amdgpu_dm/tests
K="nice -n 10 ./tools/testing/kunit/kunit.py"
O="--kunitconfig=$3 --jobs=4 --build_dir=$4"
{
echo "# $2"
echo "# commit: $(git rev-parse HEAD)"
echo "# changes on top of it: $(git diff --stat HEAD | tail -1)"
echo "# started: $(date -u +%FT%TZ)"
S=$(date +%s)
echo "# command: $K build $O"
$K build $O 2>&1
echo "# build seconds: $(( $(date +%s) - S ))"
S=$(date +%s)
for s in $(sed -n 's/^\t\.name = "\(amdgpu_dm[a-z0-9_]*\)",$/\1/p' $D/*_test.c | sort -u); do
	echo "# command: $K exec --build_dir=$4 $s"
	$K exec --build_dir=$4 $s 2>&1
done
echo "# run seconds: $(( $(date +%s) - S ))"
} > $W/$1
grep -a "Testing complete" $W/$1 | awk '{for(i=1;i<=NF;i++){v=$(i+1)+0; if($i=="Ran")r+=v; if($i=="passed:")p+=v; if($i=="failed:")f+=v; if($i=="crashed:")c+=v}; n++}
END{printf "# total: %d suites, %d tests: passed %d, failed %d, crashed %d\n",n,r,p,f,c}' >> $W/$1
