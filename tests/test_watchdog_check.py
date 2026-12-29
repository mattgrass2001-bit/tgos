"""KI-715: greenboot's check of the watchdog (the base's 02_watchdog.sh) called a start without an answer of rpm-ostree a failed one. With a damaged update store (KI-609) each start is one, so a PC with a
watchdog restarted until greenboot's count ended and then left its good version. image/build/build.sh changes the one line; these are the base's lines around it (greenboot-default-health-checks)."""
import subprocess
from pathlib import Path

import pytest

BUILD = (Path(__file__).resolve().parents[1] / "image/build/build.sh").read_text()
ASKS = "  LAST_DEPLOYMENT_TIMESTAMP=$(rpm-ostree status --json | jq .deployments[0].timestamp)"
CHECK = f"""#!/usr/bin/bash
set -eo pipefail
if [ "${{1}}" != "--source-only" ]; then
  SECONDS_IN_AN_HOUR=$((60 * 60))
{ASKS}

  HOURS_SINCE_LAST_UPDATE=$((($(date +%s) - "$LAST_DEPLOYMENT_TIMESTAMP") / SECONDS_IN_AN_HOUR))
  if [ "$HOURS_SINCE_LAST_UPDATE" -lt 1 ]; then
      echo "Watchdog triggered after recent update"
      exit 1
  else
      exit 0
  fi
fi
"""


def changed(at, text=CHECK):
    """The step of the build, on a file with TEXT."""
    step = BUILD[BUILD.index("w=/usr/lib/greenboot/check/required.d/02_watchdog.sh\n"):]
    step = step[:step.index("(KI-715)\" >&2; exit 1; }\n") + len("(KI-715)\" >&2; exit 1; }\n")]
    script = at / "02_watchdog.sh"
    script.write_text(text)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", step.replace("/usr/lib/greenboot/check/required.d/02_watchdog.sh", str(script))], capture_output=True, text=True), script


def check(at, script, rpm_ostree):
    for name, body in {"rpm-ostree": rpm_ostree, "jq": 'read -r all; [[ -z $all ]] || echo "$all"'}.items():
        (at / name).write_text(f"#!/bin/bash\n{body}\n")
        (at / name).chmod(0o755)
    return subprocess.run(["bash", script], capture_output=True, text=True, env={"PATH": f"{at}:/usr/bin:/bin"})


@pytest.mark.parametrize("answer", ["exit 1", "echo 'error: No such metadata object' >&2; exit 1"])
def test_a_start_without_an_answer_of_rpm_ostree_is_a_good_one(tmp_path, answer):
    as_in_the_base = tmp_path / "base.sh"
    as_in_the_base.write_text(CHECK)
    assert check(tmp_path, as_in_the_base, answer).returncode == 1                  # what it did
    done, script = changed(tmp_path)
    assert done.returncode == 0, done.stderr
    r = check(tmp_path, script, answer)
    assert r.returncode == 0 and "rpm-ostree gives no answer" in r.stdout


@pytest.mark.parametrize("age, code", [(60, 1), (7200, 0)])
def test_with_an_answer_it_judges_as_before(tmp_path, age, code):
    _, script = changed(tmp_path)
    assert check(tmp_path, script, f"echo $(($(date +%s) - {age}))").returncode == code


def test_a_second_run_over_the_same_file_changes_nothing(tmp_path):
    """lab/github/this-checkout.sh runs the step over an image that has the change already."""
    _, script = changed(tmp_path)
    once = script.read_text()
    assert changed(tmp_path, once)[0].returncode == 0 and script.read_text() == once


@pytest.mark.parametrize("line", ["  LAST=$(rpm-ostree status --json | jq .deployments[1].timestamp)", f"{ASKS}\n  rpm-ostree status >/dev/null", "  LAST_DEPLOYMENT_TIMESTAMP=$(stat -c %Y /sysroot)"])
def test_a_base_that_asks_in_another_way_stops_the_build(tmp_path, line):
    done, _ = changed(tmp_path, CHECK.replace(ASKS, line))
    assert done.returncode == 1 and "read it again (KI-715)" in done.stderr
