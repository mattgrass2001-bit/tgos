# Rebuild cosign's simple-signing payload for REPO and DIGEST, check it against the blob digest of the .sig manifest, and verify the signature with the key.
import base64, hashlib, json, sys
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
sigman, repo, digest, key = sys.argv[1:5]
m = json.load(open(sigman)); layer = m["layers"][0]
payload = json.dumps({"critical": {"identity": {"docker-reference": repo}, "image": {"docker-manifest-digest": digest}, "type": "cosign container image signature"}, "optional": None}, separators=(",", ":")).encode()
print("payload size", len(payload), "manifest says", layer["size"])
print("payload sha256 matches the blob digest:", "sha256:" + hashlib.sha256(payload).hexdigest() == layer["digest"])
pub = serialization.load_pem_public_key(open(key, "rb").read())
sig = base64.b64decode(layer["annotations"]["dev.cosignproject.cosign/signature"])
try:
    pub.verify(sig, payload, ec.ECDSA(hashes.SHA256())); print("signature: VALID for", repo, digest)
except Exception as e:
    print("signature: INVALID", type(e).__name__)
