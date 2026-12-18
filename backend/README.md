# VeriShield AI — Backend Guide

Modular Django 5.2 + Django REST Framework backend powered by MySQL 8, Simple JWT, OpenCV, PyMuPDF, and RapidOCR (PP-OCRv4 ONNX).

## OCR Engine Selection & Architecture

- **Engine**: `rapidocr-onnxruntime` (PaddleOCR PP-OCRv4 ONNX detection, angle classification, and recognition) paired with `opencv-python-headless` and `pymupdf`.
- **Why RapidOCR + PyMuPDF**: Runs locally with zero third-party cloud API calls (preserving identity document PII), installs cleanly on Windows Python 3.11 without external Tesseract or Poppler binaries, supports multi-page PDF rendering via PyMuPDF, and returns per-line bounding boxes and calibrated confidence scores.
- **Non-Destructive Preprocessing (`apps/ocr/services/preprocessing.py`)**: EXIF auto-orientation, resolution normalization (`1400px` min width, `2600px` max dimension), mild deskew (`±12°`), bilateral denoising, LAB CLAHE contrast enhancement, and adaptive threshold fallback. Processed pages are saved separately under `PRIVATE_MEDIA_ROOT/processed/<job_id>/` without modifying original uploads.
- **Document Classification (`apps/ocr/services/classifier.py`)**: Scores document types from MRZ prefixes (`P<`, `V<`, `I<`) and OCR keywords; marks low-confidence or ambiguous documents as `NEEDS_REVIEW`.
- **Field Extraction (`apps/ocr/services/extractor.py`)**: Schema-driven extraction for `PASSPORT`, `VISA`, `NATIONAL_ID`, `DRIVING_LICENSE`, `PERMIT`, `TRAVEL_AUTHORIZATION`, and `OTHER` without inventing missing fields (`NOT_DETECTED`).
- **MRZ Parsing (`apps/ocr/services/mrz.py`)**: Supports ICAO 9303 `TD3` (passports), `TD1` (ID cards), and `MRV-A`/`MRV-B` (visas) with `[7, 3, 1]` mod-10 check-digit verification. *Note: MRZ validation checks structural consistency only and does not prove document authenticity.*
- **Validation Engine (`apps/validation/services/engine.py`)**: Evaluates mandatory fields, expiry & chronology, document number format, MRZ check digits, visual-vs-MRZ cross-field consistency, and extraction quality.

## Performance & Known Limitations

- Cold-start RapidOCR ONNX session initialization takes ~2–3 seconds on first call; subsequent pages average ~1–2 seconds on CPU.
- OCR accuracy degrades on severe motion blur, heavy glare over MRZ digits, or non-Latin scripts outside the PP-OCRv4 English/Latin dictionary.
- Currently runs synchronously in-request bounded by `OCR_MAX_PAGES=10`; long batch workloads in future phases can move `process_document_ocr` to Celery/Redis without changing `OCRJob` models.

## Installation & Testing (Windows)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test tests -v 2
.\.venv\Scripts\python.exe manage.py runserver 8000
```

See [docs/API.md](docs/API.md) for full REST API documentation.
