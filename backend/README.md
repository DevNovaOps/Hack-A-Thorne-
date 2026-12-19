# VeriShield AI — Backend Guide

Modular Django 5.2 + Django REST Framework backend powered by MySQL 8, Simple JWT, OpenCV, PyMuPDF, RapidOCR (PP-OCRv5/v4 ONNX), Tesseract 5 (`tessdata_fast`), and Lingua.

## Multilingual OCR Engine Evaluation & Architecture

Benchmark measured on local CPU (10 rendered ground-truth identity documents, initial RSS `102.1 MB`, final peak RSS after loading all ONNX + Tesseract models `357.2 MB`):

| Language / Script | Legacy RapidOCR (PP-OCRv4 CH) | RapidOCR v3 ONNX (PP-OCRv5/v4) | Tesseract 5 (`tessdata_fast`) | Production Router Selection |
| :--- | :--- | :--- | :--- | :--- |
| English (`en`, Latin) | CER 6.8% / WER 61.5% (5970 ms cold) | **CER 0.0% / WER 0.0%** (1964 ms) | CER 0.0% / WER 0.0% (408 ms) | `RapidOCR PP-OCRv5 EN` |
| French (`fr`, Latin) | CER 5.0% / WER 42.9% (2193 ms) | **CER 0.0% / WER 0.0%** (4682 ms) | CER 0.0% / WER 0.0% (403 ms) | `RapidOCR PP-OCRv5 LATIN` |
| Spanish (`es`, Latin) | CER 6.1% / WER 52.2% (2177 ms) | **CER 0.0% / WER 0.0%** (1556 ms) | CER 0.0% / WER 0.0% (378 ms) | `RapidOCR PP-OCRv5 LATIN` |
| German (`de`, Latin) | CER 5.8% / WER 82.3% (2236 ms) | **CER 0.0% / WER 0.0%** (1749 ms) | CER 0.0% / WER 0.0% (406 ms) | `RapidOCR PP-OCRv5 LATIN` |
| Hindi (`hi`, Devanagari) | CER 67.6% / WER 100% | CER 43.9% / WER 60.0% (4577 ms) | **CER 4.0% / WER 16.0%** (374 ms; `0%` w/ `eng+hin`) | `Tesseract-5 (eng+hin)` |
| Gujarati (`gu`, Gujarati) | CER 61.7% / WER 82.6% | Unsupported | **CER 2.4% / WER 8.7%** (336 ms) | `Tesseract-5 (eng+guj)` |
| Arabic (`ar`, RTL) | CER 72.1% / WER 87.5% | CER 55.2% / WER 79.2% (7871 ms) | **CER 26.2% / WER 33.3%** (393 ms, logical RTL) | `Tesseract-5 (eng+ara)` |
| Chinese (`zh`, Han) | CER 13.3% / WER 92.3% | CER 10.0% / WER 92.3% (8923 ms) | **CER 0.0% / WER 0.0%** (489 ms) | `Tesseract-5 (eng+chi_sim)` |
| Japanese (`ja`, Kana/Han) | CER 16.5% / WER 100% | CER 1.9% / WER 26.7% (4679 ms) | **CER 0.0% / WER 0.0%** (477 ms) | `Tesseract-5 (eng+jpn)` |
| Russian (`ru`, Cyrillic) | CER 69.2% / WER 85.7% | CER 9.9% / WER 14.3% (10125 ms) | **CER 0.0% / WER 0.0%** (395 ms) | `Tesseract-5 (eng+rus)` |

- **Engine Selection Rationale**:
  - EasyOCR (`PyTorch` + `torchvision` + `scipy` + `scikit-image`) and PaddleOCR (`paddlepaddle` + `paddlex`) carry ~500 MB–2+ GB heavy runtime footprints and lack Gujarati (`guj`) model support.
  - Combining cached **RapidOCR PP-OCRv5 ONNX** (best scene/MRZ robustness and `0.0% CER` for English/European Latin) with **Tesseract 5 `tessdata_fast`** (~32.5 MB total across all 10 languages + OSD, full Gujarati/Devanagari/RTL Arabic/CJK/Cyrillic support) yields **100% local offline execution** with minimal RAM (`~156–357 MB`).
- **Script & Language Identification (`apps/ocr/services/language.py`)**: Separates Unicode script analysis (`LATIN`, `DEVANAGARI`, `GUJARATI`, `ARABIC`, `CYRILLIC`, `HAN`, `JAPANESE`) + Tesseract OSD from statistical language identification (`lingua-language-detector`), supporting mixed-language detection and conservative `unknown` handling without assuming script equals language.
- **Identity Data Preservation**: `ExtractedField` stores original untouched Unicode text (`extracted_value`), `normalized_value`, `transliterated_value`, `translated_value` (when explicitly requested), and `source_language`.
- **Non-Destructive Preprocessing (`apps/ocr/services/preprocessing.py`)**: EXIF auto-orientation, resolution normalization (`1400px` min width, `2600px` max dimension), mild deskew (`±12°`), bilateral denoising, LAB CLAHE contrast enhancement, and adaptive threshold fallback. Processed pages are saved separately under `PRIVATE_MEDIA_ROOT/processed/<job_id>/` without modifying original uploads.
- **Document Classification (`apps/ocr/services/classifier.py`)**: Scores document types from MRZ prefixes (`P<`, `V<`, `I<`) and multilingual OCR keywords; marks low-confidence or ambiguous documents as `NEEDS_REVIEW`.
- **Field Extraction (`apps/ocr/services/extractor.py`)**: Multilingual schema-driven extraction for `PASSPORT`, `VISA`, `NATIONAL_ID`, `DRIVING_LICENSE`, `PERMIT`, `TRAVEL_AUTHORIZATION`, and `OTHER` without inventing missing fields (`NOT_DETECTED`).
- **MRZ Parsing (`apps/ocr/services/mrz.py`)**: Supports ICAO 9303 `TD3` (passports), `TD1` (ID cards), and `MRV-A`/`MRV-B` (visas) with `[7, 3, 1]` mod-10 check-digit verification. *Note: MRZ validation checks structural consistency only and does not prove document authenticity.*
- **Validation Engine (`apps/validation/services/engine.py`)**: Evaluates mandatory fields, expiry & chronology, document number format, MRZ check digits, visual-vs-MRZ cross-field consistency, and extraction quality.

## Performance & Known Limitations

- Models are lazily cached per worker process (`_RAPID_V3_CACHE`, `_DETECTOR`, `OCR_TESSDATA_DIR`); first RapidOCR ONNX load takes ~0.06–0.3s and cached inference runs in ~336–489 ms (Tesseract) or ~1.5–4.7 s (RapidOCR).
- Run `python scripts/download_ocr_models.py` after cloning to populate compact `tessdata_fast` models (~32.5 MB) into `backend/ocr_models/tessdata/`.
- `zh`, `ja`, `de`, and `ru` are integrated and benchmarked offline, while the Django/MySQL API integration test suite exercises `en`, `hi`, `gu`, `ar` (RTL), `fr`, `es`, plus bilingual `hi+en` documents; real-world handwritten calligraphy or heavy specular glare still require manual officer review.
- Currently runs synchronously in-request bounded by `OCR_MAX_PAGES=10`; long batch workloads in future phases can move `process_document_ocr` to Celery/Redis without changing `OCRJob` models.

## Phase 4 — Document Forensics & Tampering Detection (`apps/forensics`)

- **Algorithms**:
  - `ela.py`: JPEG controlled recompression (`FORENSICS_ELA_QUALITY=90`), median/MAD block outlier detection, Inferno heatmap PNG. Returns `NOT_APPLICABLE` for PNG and PDF.
  - `metadata.py`: Pillow EXIF/container metadata + PyMuPDF PDF metadata & incremental `%%EOF` revision count + optional `exiftool` (`FORENSICS_EXIFTOOL_CMD`) if installed. Stripped EXIF is reported as `UNKNOWN`.
  - `copy_move.py`: ORB (`nfeatures=2500`) + BFMatcher Hamming + Lowe ratio check + quantized `(dx, dy)` translation clustering with compact-area & competing-bin filters to suppress repetitive templates.
  - `image_integrity.py`: Immerkaer 3×3 Laplacian MAD local noise estimation, 8×8 JPEG blockiness ratio, Viridis noise map.
  - `text_analysis.py`: Couples with latest persisted `OCRResult` boxes (page-scaled) to compare sharpness, noise MAD, and ELA deltas. Never logs or embeds sensitive OCR text inside findings.
  - `portrait_analysis.py`: OpenCV Haar cascade when available, with honest `OpenCV-YCrCbPortraitRegion` fallback on headless builds lacking `CascadeClassifier`. Does **not** perform face recognition (Phase 5).
  - `stamp_analysis.py`: Separate red and blue/violet HSV ink segmentation with `RETR_LIST` so colored document borders do not mask inner stamps. Does **not** perform cryptographic seal verification.
- **Evidence Storage & Limitations**:
  - Private generated PNGs live under `PRIVATE_MEDIA_ROOT/forensics/<analysis_id>/` and are streamed exclusively via JWT-authenticated endpoints with path-traversal protection and `Cache-Control: private, no-store`.
  - Original uploaded files are strictly read-only.
  - *Important*: Forensic anomalies are statistical/structural indicators requiring manual review, never standalone proof of forgery. No artificial fraud probabilities are computed.

## Installation & Testing (Windows)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts\download_ocr_models.py
copy .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test tests -v 2
.\.venv\Scripts\python.exe manage.py runserver 8000
```

See [docs/API.md](docs/API.md) for full REST API documentation.
