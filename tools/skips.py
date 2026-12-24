"""Which unit tests skipped themselves, and whether each of them may.

usage: python3 -I tools/skips.py LOG      LOG is what pytest printed, called with -rs (or -rfEs), which names every skipped test at the end

A test that needs a program skips itself where the program is missing, and pytest calls the run a success. In the release run of 0.1.10 25 tests were left out that way, 6 of them
about who may change the system (D-487). tests/allowed-skips.txt has the reasons that are all right. Exit status: 0 when every test that skipped itself has one of them, 1
when one has not, when tests were left out in another way (xfail, -k, -m), or when the log does not name as many tests as it counts, 2 for a wrong call.
"""
import pathlib
import re
import sys

LIST = pathlib.Path(__file__).resolve().parents[1] / "tests" / "allowed-skips.txt"
END = re.compile(r"^(?:=+ )?(?:\d+ \w+, )*\d+ \w+ in \d+(?:\.\d+)?s\b.*$", re.M)        # "11334 passed, 33 skipped in 1248.24s (0:20:48)"


def reasons() -> list[str]:
    return [ln.strip() for ln in LIST.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def problems(log: str) -> list[str]:
    ends = END.findall(log)
    if not ends or not re.search(r"\b\d+ passed\b", ends[-1]):
        return ["the log has no line at its end that counts the tests"]
    named = re.findall(r"^SKIPPED \[(\d+)\] (.*)$", log, re.M)
    out = [f"{n} skipped: {what}" for n, what in named if not any(r in what for r in reasons())]
    counted = sum(int(n) for n in re.findall(r"\b(\d+) skipped\b", ends[-1]))
    out += [f"{n} {word}: this project has no test that may be left out this way" for n, word in re.findall(r"\b(\d+) (xfailed|xpassed|deselected)\b", ends[-1])]
    if counted != sum(int(n) for n, _ in named):
        out.append(f"{counted} tests skipped themselves, and the log names {sum(int(n) for n, _ in named)}: call pytest with -rs")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    found = problems(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace"))
    if found:
        print(*found, sep="\n")
        sys.exit("Tests were left out, and nobody has said that they may be. Install the program that they need, or add their reason to tests/allowed-skips.txt.")
    print("every test that was left out has a reason that is on the list (tests/allowed-skips.txt)")
