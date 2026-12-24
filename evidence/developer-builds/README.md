# Developer builds, looked at before the development PC gets them

A developer build is a pre-release of the next version ([D-425](../../docs/decisions.md#d-425)). The first one with a new number goes the whole way in lab VMs with `lab/github-dev-test.sh`, against GitHub's real registry and with the real keys: from the last tested version to the build, a start that
passes its checks, and back. That is not a release test. Level: **VIRTUAL**.

Each build has a file named after its commit, and a second one, with the package's name, for a PC on which a package was added. The last line of a file is its result.

| Build | From | Without added packages | With one |
|---|---|---|---|
| the first with the number 0.9.0 | 0.1.10 | not run yet | not run yet |
