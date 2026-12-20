"""Explicit CLI utility to download & MD5-verify official TruFor pretrained weights.

Notice:
  By downloading TruFor weights you agree to the GRIP-UNINA non-commercial
  license (informational, academic, and nonprofit purposes ONLY).
  Weights are saved into git-ignored ai/models/trufor/weights/.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ARCHIVE_URL = 'https://www.grip.unina.it/download/prog/TruFor/TruFor_weights.zip'
EXPECTED_ARCHIVE_MD5 = '7bee48f3476c75616c3c5721ab256ff8'

AI_ROOT = Path(__file__).resolve().parents[1]
WEIGHTS_DIR = AI_ROOT / 'models' / 'trufor' / 'weights'
ARCHIVE_PATH = WEIGHTS_DIR / 'TruFor_weights.zip'


def md5sum(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    target_ckpt = WEIGHTS_DIR / 'trufor.pth.tar'
    if target_ckpt.is_file():
        print(f'TruFor checkpoint already present: {target_ckpt}')
        print(f'  MD5: {md5sum(target_ckpt)}')
        return 0

    print('Downloading official TruFor weights (~249 MB) from GRIP-UNINA...')
    print('License reminder: informational, academic, and nonprofit purposes ONLY.')
    req = urllib.request.Request(ARCHIVE_URL, headers={'User-Agent': 'VeriShield-AI/1.0'})
    with urllib.request.urlopen(req, timeout=180) as resp, open(ARCHIVE_PATH, 'wb') as out:
        shutil.copyfileobj(resp, out, length=1024 * 1024)

    actual_md5 = md5sum(ARCHIVE_PATH)
    print(f'Archive MD5: {actual_md5}')
    if actual_md5.lower() != EXPECTED_ARCHIVE_MD5:
        ARCHIVE_PATH.unlink(missing_ok=True)
        print(f'ERROR: MD5 mismatch! Expected {EXPECTED_ARCHIVE_MD5}, got {actual_md5}.', file=sys.stderr)
        return 1

    print('MD5 verified. Extracting trufor.pth.tar...')
    extracted_path = None
    with zipfile.ZipFile(ARCHIVE_PATH, 'r') as zf:
        for member in zf.namelist():
            if member.endswith('trufor.pth.tar'):
                with zf.open(member) as src, open(target_ckpt, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                extracted_path = target_ckpt
                break

    ARCHIVE_PATH.unlink(missing_ok=True)
    if not extracted_path or not target_ckpt.is_file():
        print('ERROR: trufor.pth.tar not found inside downloaded archive.', file=sys.stderr)
        return 1

    ckpt_md5 = md5sum(target_ckpt)
    print(f'Extracted: {target_ckpt} ({target_ckpt.stat().st_size / (1024 * 1024):.1f} MB)')
    print(f'Checkpoint MD5: {ckpt_md5}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
