"""Explicit CLI utility to download & integrity-verify official TruFor pretrained weights.

Notice:
  By downloading TruFor weights you agree to the GRIP-UNINA non-commercial
  license (informational, academic, and nonprofit purposes ONLY).
  Weights are saved into git-ignored ai/models/trufor/weights/.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ARCHIVE_URL = 'https://www.grip.unina.it/download/prog/TruFor/TruFor_weights.zip'
EXPECTED_ARCHIVE_MD5 = '7bee48f3476c75616c3c5721ab256ff8'
EXPECTED_CONTENT_LENGTH = 260878690

AI_ROOT = Path(__file__).resolve().parents[1]
WEIGHTS_DIR = AI_ROOT / 'models' / 'trufor' / 'weights'
ARCHIVE_PATH = WEIGHTS_DIR / 'TruFor_weights.zip'
PARTS_DIR = WEIGHTS_DIR / '_parts'


def md5sum(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def _head_info(url: str) -> tuple[int, bool]:
    req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'VeriShield-AI/1.0'})
    with urllib.request.urlopen(req, timeout=30) as resp:
        size = int(resp.headers.get('Content-Length') or EXPECTED_CONTENT_LENGTH)
        ranges = (resp.headers.get('Accept-Ranges') or '').lower() == 'bytes'
        return size, ranges


def _download_part(url: str, start: int, end: int, dest: Path, retries: int = 6) -> int:
    expected = end - start + 1
    if dest.is_file() and dest.stat().st_size == expected:
        return expected

    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    'User-Agent': 'VeriShield-AI/1.0',
                    'Range': f'bytes={start}-{end}',
                },
            )
            with urllib.request.urlopen(req, timeout=120) as resp, open(dest, 'wb') as out:
                shutil.copyfileobj(resp, out, length=256 * 1024)
            got = dest.stat().st_size
            if got == expected:
                return got
            raise IOError(f'Short read on bytes {start}-{end}: got {got} / {expected}')
        except Exception as exc:
            dest.unlink(missing_ok=True)
            if attempt == retries:
                raise RuntimeError(f'Failed range {start}-{end} after {retries} attempts: {exc}') from exc
    return 0


def _download_archive(workers: int = 8) -> int:
    size, accepts_ranges = _head_info(ARCHIVE_URL)
    print(f'Remote archive size: {size:,} bytes ({size / (1024 * 1024):.1f} MB), range-support={accepts_ranges}')

    if accepts_ranges and workers > 1:
        PARTS_DIR.mkdir(parents=True, exist_ok=True)
        chunk = (size + workers - 1) // workers
        ranges = []
        for idx in range(workers):
            s = idx * chunk
            e = min(size - 1, s + chunk - 1)
            if s <= e:
                ranges.append((idx, s, e, PARTS_DIR / f'part_{idx:02d}.bin'))

        with ThreadPoolExecutor(max_workers=len(ranges)) as pool:
            futs = {pool.submit(_download_part, ARCHIVE_URL, s, e, p): (idx, e - s + 1) for idx, s, e, p in ranges}
            done_bytes = 0
            for fut in as_completed(futs):
                idx, _ = futs[fut]
                n = fut.result()
                done_bytes += n
                print(f'  Part {idx:02d} complete ({done_bytes / (1024 * 1024):.1f} / {size / (1024 * 1024):.1f} MB)', flush=True)

        with open(ARCHIVE_PATH, 'wb') as merged:
            for _, _, _, p in ranges:
                with open(p, 'rb') as src:
                    shutil.copyfileobj(src, merged, length=1024 * 1024)
        shutil.rmtree(PARTS_DIR, ignore_errors=True)
    else:
        req = urllib.request.Request(ARCHIVE_URL, headers={'User-Agent': 'VeriShield-AI/1.0'})
        with urllib.request.urlopen(req, timeout=300) as resp, open(ARCHIVE_PATH, 'wb') as out:
            shutil.copyfileobj(resp, out, length=1024 * 1024)

    return size


def main() -> int:
    parser = argparse.ArgumentParser(description='Download and verify official TruFor weights.')
    parser.add_argument('--workers', type=int, default=8, help='Parallel HTTP Range workers (default: 8).')
    parser.add_argument(
        '--allow-repackaged',
        action='store_true',
        help='Allow extracting only if Content-Length and ZIP CRC-32 pass even when upstream MD5 differs.',
    )
    args = parser.parse_args()

    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    target_ckpt = WEIGHTS_DIR / 'trufor.pth.tar'
    if target_ckpt.is_file():
        print(f'TruFor checkpoint already present: {target_ckpt}')
        print(f'  Size: {target_ckpt.stat().st_size / (1024 * 1024):.1f} MB')
        print(f'  MD5:  {md5sum(target_ckpt)}')
        return 0

    print('Downloading official TruFor weights (~249 MB) from GRIP-UNINA...')
    print('License reminder: informational, academic, and nonprofit purposes ONLY.')
    expected_size = _download_archive(workers=max(1, args.workers))
    actual_size = ARCHIVE_PATH.stat().st_size
    print(f'Downloaded size: {actual_size:,} / {expected_size:,} bytes')
    if actual_size != expected_size:
        ARCHIVE_PATH.unlink(missing_ok=True)
        print(f'ERROR: Size mismatch ({actual_size} != {expected_size}).', file=sys.stderr)
        return 1

    actual_md5 = md5sum(ARCHIVE_PATH)
    print(f'Archive MD5:  {actual_md5}')
    print(f'Expected MD5: {EXPECTED_ARCHIVE_MD5}')

    with zipfile.ZipFile(ARCHIVE_PATH, 'r') as zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            ARCHIVE_PATH.unlink(missing_ok=True)
            print(f'ERROR: ZIP CRC-32 check failed on member: {bad_member}', file=sys.stderr)
            return 1
        print('ZIP CRC-32 integrity check: OK')

        if actual_md5.lower() != EXPECTED_ARCHIVE_MD5:
            if not args.allow_repackaged:
                ARCHIVE_PATH.unlink(missing_ok=True)
                print(
                    'ERROR: Upstream archive MD5 differs from test_docker/README.md hash. '
                    'Re-run with --allow-repackaged ONLY if you trust the direct GRIP-UNINA HTTPS source '
                    '(size and ZIP CRC-32 both verified OK).',
                    file=sys.stderr,
                )
                return 1
            print('WARNING: Proceeding with CRC-32-verified archive from official GRIP-UNINA HTTPS source.')

        extracted_path = None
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

    print(f'Extracted: {target_ckpt} ({target_ckpt.stat().st_size / (1024 * 1024):.1f} MB)')
    print(f'Checkpoint MD5: {md5sum(target_ckpt)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
