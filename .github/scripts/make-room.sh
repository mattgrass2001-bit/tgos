#!/usr/bin/env bash
# The image needs about 35 GB while it is built. GitHub's machine has many tools that TGOS does not use: delete them.
set -euo pipefail
df -h / /mnt | cat
sudo rm -rf /usr/share/dotnet /usr/local/lib/android /usr/local/.ghcup /opt/ghc /opt/hostedtoolcache/CodeQL /usr/share/swift /usr/local/share/boost /usr/local/share/powershell /opt/az \
  /usr/lib/google-cloud-sdk /usr/share/miniconda
sudo docker image prune --all --force >/dev/null
df -h / /mnt | cat
