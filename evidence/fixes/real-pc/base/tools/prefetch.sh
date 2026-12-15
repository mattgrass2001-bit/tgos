#!/usr/bin/env bash
# Reads the directory entries of the layers under the container that podman is committing, four at a time, so that the slow walk of "podman build" finds them in memory.
set -u
O=/var/lib/containers/storage/overlay
top=$(ls -td $O/*/lower | head -1)
echo "$(date -u +%T) layers of ${top#"$O"/}: $(tr ':' '\n' <"$top" | wc -l)"
tr ':' '\n' <"$top" | sed "s#^#$O/#" | xargs -P 4 -I{} find {}/ -xdev -size +999G >/dev/null 2>&1
echo "$(date -u +%T) done"
