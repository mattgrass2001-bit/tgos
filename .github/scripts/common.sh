# Shared by the scripts of the workflow "TGOS image". The tools (podman, skopeo, Python) come from the Bazzite image that TGOS is built on: it is pinned by digest, it is needed here
# anyway, and its versions are those of the lab, so that the build and its digest are reproducible. (The tags of podman's own images move, and the old digests disappear.)
set -euo pipefail
REGISTRY=ghcr.io
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
source "$REPO/lab/bases.sh"
TOOLS="$DESKTOP_BASE"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
[[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "no version in src/tgos/__init__.py" >&2; exit 1; }
# the bigger one of the machine's two disks
WORK=/mnt/tgos; [[ $(df --output=avail / | tail -1) -gt $(df --output=avail /mnt | tail -1) ]] && WORK=/var/tgos
sudo mkdir -p "$WORK/host" "$WORK/storage" "$WORK/work" "$WORK/tmp" "$WORK/oci"         # real folders: podman cannot put its overlays on the overlay of a container
list() { python3 -I "$REPO/tools/tested-images.py" "$@"; }
tested() { list show "$VER" "$1"; }      # tested NAME: the digest that passed the release test, or nothing
# signatures VERSION FILE: the signatures that were made by hand for VERSION, into FILE, which is empty if there are none. From this commit, or else from today's dev or main: a run that came too early
# only has to be started again.
signatures() {
  local from="release/signatures/$1.json" branch
  if [[ -f "$REPO/$from" ]]; then cp "$REPO/$from" "$2"; echo "the signatures come from this commit"; return; fi
  for branch in dev main; do
    git -C "$REPO" fetch --quiet --depth 1 "https://github.com/${GITHUB_REPOSITORY:-$OWNER/tgos}" "refs/heads/$branch" && git -C "$REPO" show "FETCH_HEAD:$from" >"$2" 2>/dev/null &&
      { echo "the signatures come from the branch $branch"; return; }
    : >"$2"
  done
}
# box PODMAN-OPTIONS "$TOOLS" COMMAND: run a command in the tool container, with the machine's own podman (docker refuses images with more than 127 layers, Bazzite has 256).
# sudo drops the environment, so the variables that "-e NAME" passes on are named here; that way no secret is on a command line.
box() { sudo --preserve-env=NAME,VARIANT,OWNER,RUN,TOKEN,SIGNING_KEY,DEV_SIGNING_KEY podman --root "$WORK/host" run --rm --quiet -v "$WORK/oci:/oci" "$@"; }
