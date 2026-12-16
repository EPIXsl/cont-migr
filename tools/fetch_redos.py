"""Export the pinned RED OS image into an OCI archive using a request-scoped CA."""

import argparse
import hashlib
import json
import shutil
import ssl
import tarfile
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

REGISTRY = "https://registry.red-soft.ru"
REPOSITORY = "redos8c/ubi-micro"
PINNED = "sha256:b2b1b9488c42a872e27b7f14833b78c1dacf91f519fc4afec0807d40730e11d4"
MANIFEST_TYPE = "application/vnd.docker.distribution.manifest.v2+json"
LOCAL_NAME = "registry.red-soft.ru/redos8c/ubi-micro:practice-pinned"


def verify(data, expected):
    actual = "sha256:" + hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"Digest mismatch: expected {expected}, got {actual}")


def fetch(ca, archive):
    context = ssl.create_default_context(cafile=str(ca))
    query = urllib.parse.urlencode(
        {"service": "harbor-registry", "scope": f"repository:{REPOSITORY}:pull"}
    )
    with urllib.request.urlopen(
        f"{REGISTRY}/service/token?{query}", context=context, timeout=30
    ) as reply:
        token = json.load(reply)["token"]

    def request(path, accept=None):
        req = urllib.request.Request(f"{REGISTRY}/v2/{REPOSITORY}/{path}")
        req.add_unredirected_header("Authorization", f"Bearer {token}")
        if accept:
            req.add_header("Accept", accept)
        return urllib.request.urlopen(req, context=context, timeout=60)

    with request(f"manifests/{PINNED}", MANIFEST_TYPE) as reply:
        manifest_bytes = reply.read()
    verify(manifest_bytes, PINNED)
    manifest = json.loads(manifest_bytes)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        blobs = root / "blobs/sha256"
        blobs.mkdir(parents=True)
        (blobs / PINNED.split(":")[1]).write_bytes(manifest_bytes)
        for descriptor in [manifest["config"], *manifest["layers"]]:
            digest = descriptor["digest"]
            algorithm, value = digest.split(":")
            if (
                algorithm != "sha256"
                or len(value) != 64
                or any(c not in "0123456789abcdef" for c in value)
            ):
                raise ValueError(f"Unsupported descriptor: {digest}")
            path = blobs / value
            with request(f"blobs/{digest}") as reply, path.open("wb") as stream:
                shutil.copyfileobj(reply, stream)
            sha = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    sha.update(block)
            if sha.hexdigest() != value or path.stat().st_size != descriptor["size"]:
                raise ValueError(f"Invalid blob: {digest}")
        config = json.loads(
            (blobs / manifest["config"]["digest"].split(":")[1]).read_bytes()
        )
        if (config["os"], config["architecture"]) != ("linux", "amd64"):
            raise ValueError("Expected linux/amd64")
        (root / "oci-layout").write_text(
            json.dumps({"imageLayoutVersion": "1.0.0"}), encoding="utf-8"
        )
        index = {
            "schemaVersion": 2,
            "manifests": [
                {
                    "mediaType": MANIFEST_TYPE,
                    "digest": PINNED,
                    "size": len(manifest_bytes),
                    "annotations": {
                        "org.opencontainers.image.ref.name": LOCAL_NAME,
                        "io.containerd.image.name": LOCAL_NAME,
                    },
                }
            ],
        }
        (root / "index.json").write_text(json.dumps(index), encoding="utf-8")
        with tarfile.open(archive, "x") as tar:
            for entry in ("oci-layout", "index.json", "blobs"):
                tar.add(root / entry, arcname=entry)
    print(
        f"Verified manifest {PINNED} and {len(manifest['layers'])} layer(s), linux/amd64"
    )
    print(f"OCI archive: {archive}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ca", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    fetch(args.ca, args.archive)
