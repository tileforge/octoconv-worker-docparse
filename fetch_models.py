"""Build-time download of the pinned Docling snapshots or offline integrity check."""

import argparse
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(url, dst, expected):
    tmp = dst.with_suffix(dst.suffix + ".part")
    dst.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(4):
        try:
            with urlopen(url, timeout=150) as response, tmp.open("wb") as output:
                shutil.copyfileobj(response, output)
            if digest(tmp) != expected:
                raise ValueError("Model checksum mismatch")
            tmp.replace(dst)
            return
        except (OSError, ValueError):
            tmp.unlink(missing_ok=True)
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def prepare(root, fetch=False):
    for snapshot in ("docling-layout-heron", "docling-models"):
        data = json.loads((ROOT / "models" / (snapshot + ".lock.json")).read_text())
        repo = data["repo"]
        for name, expected in data["files"].items():
            dst = root / repo.replace("/", "--") / name
            if dst.is_file() and digest(dst) == expected:
                continue
            if not fetch:
                raise SystemExit(f"Missing or invalid local model file {name}")
            download(f"https://huggingface.co/{repo}/resolve/{data['revision']}/{name}", dst, expected)
        print(f"Verified {repo} at {data['revision']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Allow model downloads during setup")
    args = parser.parse_args()
    prepare(Path(os.environ.get("DOCPARSE_MODELS", "/opt/models")), args.fetch)
