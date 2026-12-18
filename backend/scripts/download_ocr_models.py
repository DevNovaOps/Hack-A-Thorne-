"""Download compact Tesseract tessdata_fast language models into backend/ocr_models/tessdata."""

import pathlib
import urllib.request

BASE_URL = 'https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/'
DEFAULT_LANGS = ('eng', 'hin', 'guj', 'ara', 'fra', 'spa', 'deu', 'chi_sim', 'jpn', 'rus', 'osd')


def download_tessdata(target_dir: pathlib.Path | None = None, langs=DEFAULT_LANGS) -> dict[str, int]:
    if target_dir is None:
        target_dir = pathlib.Path(__file__).resolve().parent.parent / 'ocr_models' / 'tessdata'
    target_dir.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for code in langs:
        dest = target_dir / f'{code}.traineddata'
        if not dest.exists() or dest.stat().st_size == 0:
            urllib.request.urlretrieve(f'{BASE_URL}{code}.traineddata', dest)
        sizes[code] = dest.stat().st_size
    return sizes


if __name__ == '__main__':
    print(download_tessdata())
