import subprocess, sys, pathlib, os
p = pathlib.Path(".github/scripts/stable-in-container.sh"); orig = p.read_text()
M = [
 ("equal dates warn", "(( ${new%% *} >= ${old%% *} ))", "(( ${new%% *} > ${old%% *} ))"),
 ("new and old swapped", "(( ${new%% *} >= ${old%% *} ))", "(( ${old%% *} >= ${new%% *} ))"),
 ("a warning that stops the move", "    older \"$ref\" \"$now\"\n", "    older \"$ref\" \"$now\" || return 1\n",
  "(( ${new%% *} >= ${old%% *} )) || echo", "(( ${new%% *} >= ${old%% *} )) || ! echo"),
 ("the check not called", "    older \"$ref\" \"$now\"\n", ""),
 ("stable's date read without a login", "--authfile \"$AUTH\" --no-tags --format \"$DATE\"", "--no-creds --no-tags --format \"$DATE\""),
 ("the new date read from stable", "\"docker://$1:$VERSION\") && old", "\"docker://$1:stable\") && old"),
 ("unreadable dates pass silently", "echo \"::warning::The image dates", "true || echo \"::warning::The image dates"),
 ("a bare number accepted", "^[0-9]+\\ [0-9TZ:-]+$ && \"$old\"", "^[0-9]+ ?[0-9TZ:-]*$ && \"$old\""),
 ("one date for both images", "\"docker://$1:stable\") || true", "\"docker://$REGISTRY/$OWNER/tgos:stable\") || true"),
 ("warning on stderr", "(KI-09). To take them back too, build the version with IMAGE_DATE_FLOOR in lab/bases.sh (D-088).\"", "(KI-09). To take them back too, build the version with IMAGE_DATE_FLOOR in lab/bases.sh (D-088).\" >&2"),
 ("no date line", "  echo \"$1: image date of", "  : \"$1: image date of"),
]
caught = 0
for name, *pairs in M:
    text = orig
    for a, b in zip(pairs[0::2], pairs[1::2]):
        assert text.count(a) == 1, name
        text = text.replace(a, b)
    p.write_text(text)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_update_source.py", "-k",
                        "stable_warns or first_stable or forwards_and_back or stable_does_not_move or its_own_date"], capture_output=True, text=True, env=os.environ | {"PYTHONPATH": "src"})
    last = r.stdout.strip().splitlines()[-1]
    ok = r.returncode != 0; caught += ok
    print(f"{'caught' if ok else 'MISSED'}: {name}: {last}")
p.write_text(orig)
print(f"{caught} of {len(M)} planted faults caught")
print("Not planted: a comparison of the date texts instead of the numbers, which gives the same answer (both are UTC in one fixed format).")
