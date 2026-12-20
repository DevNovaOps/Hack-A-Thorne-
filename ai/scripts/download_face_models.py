"""Explicit CLI utility to download & SHA-256 verify face verification models.

Models fetched into git-ignored ai/face_verification/weights/:
  1. OpenCV Zoo YuNet (MIT License, ~227 KB, exact LFS SHA-256 verified)
  2. OpenCV Zoo SFace (Apache-2.0 License, ~36.9 MB, exact LFS SHA-256 verified)
  3. Silent-Face-Anti-Spoofing MiniFASNetV2 (Apache-2.0 License, ~1.8 MB)

Weights are NEVER committed to Git and NEVER auto-downloaded during API requests.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.face_verification.configuration import (  # noqa: E402
    MINIFASNET_FILENAME,
    MINIFASNET_URL,
    SFACE_FILENAME,
    SFACE_SHA256,
    SFACE_URL,
    WEIGHTS_DIR,
    YUNET_FILENAME,
    YUNET_SHA256,
    YUNET_URL,
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def download_one(url: str, dest: Path, expected_sha256: str = '') -> None:
    if dest.is_file():
        actual = sha256_file(dest)
        if not expected_sha256 or actual.lower() == expected_sha256.lower():
            print(f'[OK] Already present: {dest.name} (sha256={actual[:16]}...)')
            return
        print(f'[WARN] Existing {dest.name} checksum mismatch; re-downloading...')
        dest.unlink()

    print(f'[GET] Downloading {dest.name}...')
    req = urllib.request.Request(url, headers={'User-Agent': 'VeriShield-AI/1.0'})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, 'wb') as out:
        shutil.copyfileobj(resp, out, length=256 * 1024)

    actual = sha256_file(dest)
    size_mb = dest.stat().st_size / (1024 * 1024)
    if expected_sha256 and actual.lower() != expected_sha256.lower():
        dest.unlink(missing_ok=True)
        raise RuntimeError(f'SHA-256 mismatch for {dest.name}: expected {expected_sha256}, got {actual}.')
    print(f'[OK] Saved {dest.name} ({size_mb:.2f} MB, sha256={actual})')


def main() -> int:
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    download_one(YUNET_URL, WEIGHTS_DIR / YUNET_FILENAME, YUNET_SHA256)
    download_one(SFACE_URL, WEIGHTS_DIR / SFACE_FILENAME, SFACE_SHA256)
    download_one(MINIFASNET_URL, WEIGHTS_DIR / MINIFASNET_FILENAME)
    print('All face verification models ready under', WEIGHTS_DIR)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
