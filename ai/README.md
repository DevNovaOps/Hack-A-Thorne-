# VeriShield AI — Independent AI/ML Forensic Engine (`ai/`)

Standalone deep-learning image forgery detection, localization, and reliability engine designed to be completely **independent of Django and React**. Any Python service, CLI, or backend can import `ai.src` directly.

## Architecture

```text
ai/
├── models/
│   ├── trufor/          # Upstream GRIP-UNINA TruFor architecture + git-ignored weights/
│   └── catnet/          # CAT-Net v2 metadata & blocker documentation + git-ignored weights/
├── src/
│   ├── base.py          # BaseForensicModel ABC & standardized dataclasses
│   ├── errors.py        # Typed exceptions (CheckpointMissing, DependencyMissing, etc.)
│   ├── registry.py      # YAML config loader & thread-safe single-load-per-process cache
│   ├── adapters/        # TruForAdapter, CatNetAdapter
│   ├── inference/       # CUDA/CPU device detection & memory hygiene
│   ├── preprocessing/   # Strict image validation, EXIF orientation, safe max-dim resizing
│   ├── postprocessing/  # Inferno localization & Viridis reliability heatmap generators
│   ├── localization/    # Connected-component anomaly region & bounding-box extractor
│   └── evaluation/      # Real pixel IoU, F1, precision & recall utilities
├── configs/
│   └── models.yaml      # Active model registry configuration
├── scripts/
│   ├── download_trufor.py       # Explicit CLI checkpoint fetcher w/ MD5 verification
│   └── run_local_inference.py   # Standalone CLI inference runner (no Django required)
├── tests/
│   └── test_ai_engine.py        # Standalone unittest suite
├── config.example.yaml
└── requirements.txt
```

## Model Evaluation & Licenses

| Model | Status | License (Code / Weights) | Commercial Use | Checkpoint Source |
| :--- | :--- | :--- | :--- | :--- |
| **TruFor (`grip-unina/TruFor`)** | **Integrated** | GRIP-UNINA Custom License (informational, academic, nonprofit only) | **No** (requires separate permission) | Official archive `https://www.grip.unina.it/download/prog/TruFor/TruFor_weights.zip` (MD5: `7bee48f3476c75616c3c5721ab256ff8`) |
| **CAT-Net v2 (`mjkwon2021/CAT-Net`)** | **Blocked on Windows / Py 3.11** | Code: Apache-2.0 / Weights & datasets: CC-BY 4.0 (updated 2026-08-05) | **Yes** (with attribution; third-party dataset copyrights apply) | Google Drive / Baidu only; pins Python 3.6, `torch==1.1.0`, `jpegio` native C ext |

*Note*: Checkpoints are **never** committed to Git and **never** automatically downloaded during document processing.

## Installation & Setup

```powershell
# Using the repository Python 3.11 environment (or your own venv)
.\backend\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.\backend\.venv\Scripts\python.exe -m pip install timm yacs

# Explicitly download & MD5-verify official TruFor weights (~249 MB)
.\backend\.venv\Scripts\python.exe ai\scripts\download_trufor.py
```

For NVIDIA CUDA acceleration, install the matching CUDA wheel instead of the CPU wheel (`--index-url https://download.pytorch.org/whl/cu124`).

## Standalone CLI Usage

```powershell
.\backend\.venv\Scripts\python.exe ai\scripts\run_local_inference.py `
  --image path\to\image.jpg `
  --model trufor `
  --out-dir ai\outputs\sample
```

Outputs `localization_heatmap.png`, `reliability_map.png`, and JSON metadata containing the raw model score, connected anomaly regions, device, checkpoint MD5 prefix, and inference latency.

## Running Standalone AI Tests

```powershell
.\backend\.venv\Scripts\python.exe -m unittest discover -s ai\tests -v
```

## Important Limitations

- **Official Checkpoint**: `trufor.pth.tar` (`268.5 MB`, extracted MD5: `55d7075dd1ff945e9c0f9437c5df9495` from official archive MD5 `7bee48f3476c75616c3c5721ab256ff8`).
- **Measured Local Inference (`torch-2.16.0+cpu`, `timm-1.0.32`, 12-core CPU)**:
  - Synthetic spliced JPEG (`768×512`, patch pasted at `[460, 220, 588, 348]`): localized to **`[459, 219, 589, 350]`** (`score=0.68848`, `peak_prob=0.9942`, `mean_prob=0.9311`, `mean_reliability=0.94063`, **`5,640 ms`**).
  - Synthetic pristine PIL text JPEG (`768×512`): returned `score=0.54803` (`[64, 64, 225, 123]`, `5,669 ms`) — an honest false positive on synthetic sharp text reinforcing that TruFor requires human review and must never be used alone as proof of forgery.
- TruFor was trained on natural and synthetic photography (`COCO`, `RAISE`, `CASIA`, etc.), **not** scanned identity-document templates. High-contrast borders, holographic laminates, security guilloches, or aggressive compression can produce false positives.
- **Region-Aware Physical Damage Layer (`ai/src/postprocessing/physical_damage.py`)**:
  - Classifies observations into `PORTRAIT`, `SECONDARY_PORTRAIT`, `STAMP_OR_INK`, `TEXT`, `MRZ`, `SECURITY_PATTERN` (axis-masked 2D FFT periodicity), `DOCUMENT_EDGE_CORNER`, `PAPER_BACKGROUND`, or `UNKNOWN` using persisted OCR/portrait/stamp context from Django when supplied.
  - Colored portraits, secondary ghost photos, stamps, and repeating security patterns are excluded from diffuse stain alerts.
  - Emits structured `reliability_limitations` (`OVEREXPOSURE`, `BLUR`, `COMPRESSION`, `LOW_RESOLUTION`, `UNEVEN_ILLUMINATION`, `PHYSICAL_DAMAGE`, `INSUFFICIENT_IMAGE_QUALITY`) with affected region, actual measurement, explanation, and interpretation impact.
  - **Measured Synthetic Evaluation (NOT production accuracy)**: Across 8 varied synthetic non-tampered test cards (`clean_portrait_ghost`, `stamped_passport`, `security_pattern`, `stained`, `creased`, `torn`, `overexposed`, `blurred_compressed`), raw uncalibrated TruFor triggered `score >= 0.50` on **`7/8` (`0.88`)**, demonstrating why TruFor scores must never be treated as calibrated fraud probabilities or used for automated rejection.
- Outputs are statistical attention indicators requiring manual officer review — never standalone proof of forgery or portrait replacement.
- For PDF documents, the calling backend renders individual pages to images (`pdf_rendered_page`) before inference; TruFor does **not** directly analyze PDF container structures.
- CAT-Net v2 remains honestly marked `MODEL_UNAVAILABLE` until deployed inside a compatible legacy Linux/Conda worker environment.

---

## Phase 5 — Independent Face Verification (`ai/face_verification/`)

One-to-one document-portrait vs selfie verification engine with zero Django/React dependencies.

| Component | Model | License | Size | Official SHA-256 |
| :--- | :--- | :--- | :--- | :--- |
| **Face Detection & 5-pt Landmarks** | OpenCV Zoo `face_detection_yunet_2023mar.onnx` | **MIT** | `0.22 MB` | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| **Alignment & 128-D Deep Embeddings** | OpenCV Zoo `face_recognition_sface_2021dec.onnx` | **Apache 2.0** | `36.90 MB` | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |
| **Passive Presentation-Attack Detection** | Silent-Face `2.7_80x80_MiniFASNetV2.pth` | **Apache 2.0** | `1.76 MB` | `a5eb02e1843f19b5386b953cc4c9f011c3f985d0ee2bb9819eea9a142099bec0` |

### Download Verified Weights (git-ignored)

```powershell
.\backend\.venv\Scripts\python.exe ai\scripts\download_face_models.py
```

### Privacy, Thresholds & Limitations

- Raw 128-D embeddings exist strictly in memory during comparison and are **never** returned, logged, or saved in the database.
- Cosine similarity in `[-1, 1]` is **NOT** a calibrated probability of identity.
- `VERISHIELD_FACE_THRESHOLD_CALIBRATED` defaults to `false` (`sface-cosine-exp-0.1-uncalibrated`), returning `INCONCLUSIVE` for officer review until calibrated on an authorized ID-to-selfie evaluation dataset.
- Static uploaded selfies **always** return `LIVENESS_NOT_VERIFIED`. Single-frame passive MiniFASNetV2 runs only on explicit camera captures and is advisory only.
- **No FMR/FNMR production claims**: synthetic test fixtures do not represent real-world demographic, aging, lighting, or document-print variation.

### Running Face Verification Tests

```powershell
.\backend\.venv\Scripts\python.exe -m unittest ai.tests.test_face_detection ai.tests.test_face_quality ai.tests.test_embedding ai.tests.test_similarity ai.tests.test_liveness ai.tests.test_face_pipeline -v
```
