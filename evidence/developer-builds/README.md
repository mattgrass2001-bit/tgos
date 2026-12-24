# Developer builds, looked at before the development PC gets them

A developer build is a pre-release of the next version ([D-425](../../docs/decisions.md#d-425)). The first one with a new number goes the whole way in lab VMs with `lab/github-dev-test.sh`, against GitHub's real registry and with the real keys: from the last tested version to the build, a start that
passes its checks, and back. That is not a release test. Level: **VIRTUAL**.

Each build has a file named after its commit, and a second one, with the package's name, for a PC on which a package was added. The last line of a file is its result.

| Build | From | Without added packages | With one |
|---|---|---|---|
| `dev-gae80e48`, the first with the number 0.9.0 (digest `sha256:83df3a891873...`) | 0.1.10 | [PASS, 23 checks](dev-gae80e48.txt) | [PASS, 47 checks](dev-gae80e48-cowsay.txt), in the third run |

What the run with a package shows, step by step: a copy of 0.1.10 waits for the restart, as on the development PC. The load program is stopped 10 seconds after rpm-ostree began to load, and takes the build back. Then it loads the build with the package
and the two new kernel parameters; the build starts, passes the check of the start, and has every protected parameter. 0.1.10, chosen in the boot menu, runs, and `ujust tgos-updates hold` makes it the next start. The build is loaded and started once more, and
`load-dev-build.py --back` brings 0.1.10 back. The package is there in every start.

The two runs before it ended in FAIL, and neither because of the build:

- [Run 1](dev-gae80e48-cowsay-run-1.txt): the load program stopped with "it is not locked" and took a good build back. rpm-ostree 2026.3 does not name the lock that its own `--lock-finalization` sets; ostree does. A review had found this in the sources of both while the run was going on. The unit
  tests had not, because their played PC named the lock as well. The program asks ostree since then, and so does the played PC.
- [Run 2](dev-gae80e48-cowsay-run-2.txt): a mirror of Fedora sent package lists that did not fit together, so the package was never added. The rest of the run went as it should, without a package. The test now tries that step up to five times and ends there if it fails.

On the development PC the same program loaded `dev-gae80e48` on 2026-12-24, 21:18:05 to 21:20:29 UTC (PHYSICAL; its output stays private, because it can name what is on that PC). The next start has the added packages and kernel parameters of before and the
two new ones; 0.1.10 runs on, unchanged and pinned. At 21:53:12 UTC `load-dev-build.py --back` took the build off again, before any restart, because that PC gets 0.9 only when its new look and its console mode are complete. It took 5 seconds. Afterward 0.1.10 is the next start, with the added
packages and the 25 kernel parameters of before; no entry and no line of the boot menu names the build, and the daily update follows `tgos:0.1.10`. A switch to `tgos:stable` that had waited for the restart before the load is gone: the load replaces what is loaded, and `--back` does not bring
that again, but names the command for it.

**Not shown:** a start of the build on the development PC, a start with an added package from a file, a build that does not start, and the NVIDIA edition.
