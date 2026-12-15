# The two Bazzite images that TGOS is built on, pinned by digest, and the check that Universal Blue made them. The digests stand only here: lab/image-build.sh, lab/release-build.sh and
# the scripts of the workflow on GitHub source this file, and image/Containerfile has no base of its own. (Bazzite 45.20261207, kernel 7.3.6-ogc4.1: evidence/M4/0.1.8/base.)
DESKTOP_BASE=ghcr.io/ublue-os/bazzite@sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f
NVIDIA_BASE="${NVIDIA_BASE:-ghcr.io/ublue-os/bazzite-nvidia-open@sha256:42a5f8ab10f43f40998ee7ebaca9dc445e347a59439ec11b5f475bf1eb6e8d07}"

# The earliest date that an image may carry (KI-09, D-088). Empty: an image's date is its base's creation time, as it always was. rpm-ostree refuses an image whose date is
# older than the one it runs ("chronologically older"), and a PC with local rpm-ostree changes is updated by rpm-ostree. So a version that is to take such PCs back from a
# bad version on a newer base must not carry an older date than the bad version. Both images get this one floor, and the two images of a version have dates of their own
# (0.1.8: desktop 2026-12-07T04:43:55Z, NVIDIA 2026-12-07T04:44:02Z), so put the LATER of the bad version's two dates here, as
# `skopeo inspect docker://ghcr.io/OWNER/tgos:VERSION | jq -r .Created` and the same for tgos-nvidia name them (`rpm-ostree status` shows the same date on a PC).
# lab/image-build.sh uses it where it is later than the base's date. Leave it here until a base newer than it comes: a later version on the older base would otherwise be
# refused in the same way. Only here, never from the environment: the lab and GitHub must build the same image.
IMAGE_DATE_FLOOR="2026-12-15T00:00:00Z"

# Universal Blue's public key, with which every Bazzite is signed: https://github.com/ublue-os/bazzite/blob/main/cosign.pub (read on 2026-12-11), the same file as
# /etc/pki/containers/ublue-os.pub in the bases of 0.1.7 and 0.1.8. The hash is here so that another key needs two changes that a person sees, not one.
UBLUE_KEY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/ublue-os.pub"
UBLUE_KEY_SHA256=af78ecfda6eb21c35195af3739341715e9cfc3f2f5911dd9c10b0670547bf6e8

# base_rule DIR: write the rule into DIR (policy.json and registries.d/): refuse every image, except one of ghcr.io/ublue-os with a signature of that key for its own repository.
# One key in the form "keyData": the podman 4.9 and skopeo 1.13 of GitHub's machine do not know the newer "keyDatas".
base_rule() {
  [[ "$(sha256sum <"$UBLUE_KEY" | cut -d' ' -f1)" == "$UBLUE_KEY_SHA256" ]] || { echo "$UBLUE_KEY is not the key whose hash stands in lab/bases.sh" >&2; return 1; }
  mkdir -p "$1/registries.d" || return 1
  printf '{"default":[{"type":"reject"}],"transports":{"docker":{"ghcr.io/ublue-os":[{"type":"sigstoreSigned","keyData":"%s","signedIdentity":{"type":"matchRepository"}}]}}}\n' \
    "$(base64 -w0 "$UBLUE_KEY")" >"$1/policy.json" || return 1
  printf 'docker:\n  ghcr.io/ublue-os:\n    use-sigstore-attachments: true\n' >"$1/registries.d/ublue-os.yaml"
}

# checked_base REF: bring REF into podman's storage, only with Universal Blue's signature. skopeo asks the rule before it copies anything, so a refused image never gets there. An image
# that is there already is checked in the same way, because a plain `podman pull` checks no signature in the lab; then only the signature and the config are loaded. Without a
# network there is no check, and so no base. --remove-signatures: the storage holds the same as after a plain pull, so the image id of TGOS does not depend on the way the base came.
# --retry-times 3: as podman does by itself when the network fails for a moment (11 GB); a refusal is final at once.
checked_base() {
  local dir rc=1
  [[ "$1" =~ @sha256:[0-9a-f]{64}$ ]] || { echo "a base must be pinned by its digest (REF@sha256:...), not '$1'" >&2; return 1; }
  dir=$(mktemp -d) || return 1
  base_rule "$dir" && skopeo --policy "$dir/policy.json" --registries.d "$dir/registries.d" copy --quiet --retry-times 3 --preserve-digests --remove-signatures \
    "docker://$1" "containers-storage:$1" && rc=0
  rm -rf -- "$dir"
  (( rc == 0 )) || echo "no base without Universal Blue's signature (lab/ublue-os.pub): $1" >&2
  return "$rc"
}
