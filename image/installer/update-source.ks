# TGOS installer fragment (both ISO variants): where the installed system gets its updates from.
#
# bootc-image-builder's own %post has just pointed the system at the name that the image has on the build PC (localhost/tgos:VERSION), which no other PC can reach. The address
# of the published images, the key and the rule that requires its signature are in the image (image/build/update-source.py). --enforce-container-sigpolicy also writes into the
# system's own origin that its images must be signed, so that updates stop if somebody ever removes the rule.
%post --erroronfail --log=/root/tgos-ks-update-source.log
set -eu
SRC=$(python3 -I -c 'import json; print(json.load(open("/usr/share/tgos/image-info.json"))["update_source"])')
echo "TGOS: updates come from $SRC, signed"
bootc switch --mutate-in-place --transport registry --enforce-container-sigpolicy "$SRC"
%end
