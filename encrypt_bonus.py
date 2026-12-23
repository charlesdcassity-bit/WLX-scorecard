"""Encrypt per-driver bonus files for the public site.

Usage: python3 encrypt_bonus.py PLAINTEXT_DIR PRIVATE_KEYS_CSV [OUT_DIR=b]

PLAINTEXT_DIR holds one JSON file per driver (each with a "name").
PRIVATE_KEYS_CSV (name,key,link) must be kept OUTSIDE this repository.
Existing keys are reused, so driver links stay the same; new drivers get new ones.
"""
import csv, glob, hashlib, json, os, secrets, sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SITE = "https://charlesdcassity-bit.github.io/WLX-scorecard/bonus.html#k="
src, keyfile = sys.argv[1], os.path.abspath(sys.argv[2])
out = sys.argv[3] if len(sys.argv) > 3 else "b"
repo = os.path.dirname(os.path.abspath(__file__))
if keyfile.startswith(repo + os.sep):
    sys.exit("Refusing: the key list must not be inside the repository.")

keys = {}
if os.path.exists(keyfile):
    with open(keyfile, newline="", encoding="utf-8") as f:
        keys = {r["name"]: r["key"] for r in csv.DictReader(f)}

drivers = []
for path in glob.glob(os.path.join(src, "*.json")):
    with open(path, encoding="utf-8") as f:
        drivers.append(json.load(f))
names = [d["name"] for d in drivers]
if not drivers or len(set(names)) != len(names):
    sys.exit("No driver files, or two drivers share a name.")

os.makedirs(out, exist_ok=True)
for old in glob.glob(os.path.join(out, "*.json")):
    os.remove(old)
for d in drivers:
    k = keys.setdefault(d["name"], secrets.token_hex(16))
    plain = json.dumps(d, separators=(",", ":")).encode()
    plain += b" " * (-len(plain) % 8192)  # same size for everyone
    iv = os.urandom(12)
    ct = AESGCM(hashlib.sha256(("enc:" + k).encode()).digest()).encrypt(iv, plain, None)
    fid = hashlib.sha256(("id:" + k).encode()).hexdigest()[:32]
    with open(os.path.join(out, fid + ".json"), "w") as f:
        json.dump({"iv": iv.hex(), "ct": ct.hex()}, f)

with open(keyfile, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["name", "key", "link"])
    for n in sorted(keys):
        w.writerow([n, keys[n], SITE + keys[n]])
print(len(drivers), "drivers encrypted")
