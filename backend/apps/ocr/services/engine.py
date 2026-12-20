"""Configurable multilingual OCR engine router (RapidOCR PP-OCRv5/v4 ONNX + Tesseract 5)."""

import logging
import os
import re
import threading
from pathlib import Path

import cv2
import pytesseract
import rapidocr
import rapidocr_onnxruntime
from django.conf import settings
from pytesseract import Output
from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion
from rapidocr import RapidOCR as RapidOCRv3
from rapidocr_onnxruntime import RapidOCR as RapidOCRLegacy

from .language import analyze_scripts, detect_language_and_script, normalize_unicode

logger = logging.getLogger(__name__)

_ENGINE_LOCK = threading.Lock()
_LEGACY_ENGINE = None
_RAPID_V3_CACHE: dict[tuple[str, str, str], RapidOCRv3] = {}


def get_ocr_engine() -> RapidOCRLegacy:
    """Return a thread-safe lazy-initialized legacy RapidOCR PP-OCRv4 instance."""
    global _LEGACY_ENGINE
    if _LEGACY_ENGINE is None:
        with _ENGINE_LOCK:
            if _LEGACY_ENGINE is None:
                _LEGACY_ENGINE = RapidOCRLegacy()
    return _LEGACY_ENGINE


def get_rapidocr_v3(
    ocr_version: OCRVersion = OCRVersion.PPOCRV5,
    lang_rec: LangRec = LangRec.EN,
    det_ocr_version: OCRVersion = OCRVersion.PPOCRV4,
    lang_det: LangDet = LangDet.CH,
) -> RapidOCRv3:
    """Return a cached thread-safe RapidOCR v3 ONNX instance for a given detector & recognition script."""
    key = (det_ocr_version.name, lang_det.name, f'{ocr_version.name}:{lang_rec.name}')
    if key not in _RAPID_V3_CACHE:
        with _ENGINE_LOCK:
            if key not in _RAPID_V3_CACHE:
                _RAPID_V3_CACHE[key] = RapidOCRv3(
                    params={
                        'Det.engine_type': EngineType.ONNXRUNTIME,
                        'Det.ocr_version': det_ocr_version,
                        'Det.lang_type': lang_det,
                        'Det.model_type': ModelType.MOBILE,
                        'Rec.engine_type': EngineType.ONNXRUNTIME,
                        'Rec.ocr_version': ocr_version,
                        'Rec.lang_type': lang_rec,
                        'Rec.model_type': ModelType.MOBILE,
                    }
                )
    return _RAPID_V3_CACHE[key]


def get_engine_version() -> str:
    r3_ver = getattr(rapidocr, '__version__', '3.10')
    tess_ver = ''
    try:
        if _tesseract_available():
            tess_ver = f'/Tesseract-{pytesseract.get_tesseract_version()}'
    except Exception:
        tess_ver = ''
    return f'rapidocr-{r3_ver}{tess_ver}'


def _tesseract_cmd() -> str:
    return str(getattr(settings, 'OCR_TESSERACT_CMD', r'C:\Program Files\Tesseract-OCR\tesseract.exe'))


def _tessdata_dir() -> Path:
    return Path(getattr(settings, 'OCR_TESSDATA_DIR', Path(settings.BASE_DIR) / 'ocr_models' / 'tessdata')).resolve()


def _tesseract_available() -> bool:
    cmd = _tesseract_cmd()
    return bool(cmd and Path(cmd).exists())


def _has_tessdata_langs(lang_spec: str) -> bool:
    tdir = _tessdata_dir()
    if not tdir.exists():
        return False
    return all((tdir / f'{part.strip()}.traineddata').exists() for part in lang_spec.split('+') if part.strip())


def _configure_tesseract():
    pytesseract.pytesseract.tesseract_cmd = _tesseract_cmd()
    os.environ['TESSDATA_PREFIX'] = str(_tessdata_dir())


def _sort_lines(lines: list[dict]) -> list[dict]:
    lines.sort(
        key=lambda ln: (
            ln['box'][0][1] if ln['box'] else 0.0,
            ln['box'][0][0] if ln['box'] else 0.0,
        )
    )
    return lines


def _parse_legacy_output(raw_result, page_num: int) -> list[dict]:
    lines = []
    if not raw_result:
        return lines
    for item in raw_result:
        if not item or len(item) < 3:
            continue
        box, text, score = item[0], item[1], item[2]
        cleaned_text = normalize_unicode(str(text or '').strip())
        if not cleaned_text:
            continue
        conf_pct = round(float(score) * 100.0, 2) if float(score) <= 1.0 else round(float(score), 2)
        normalized_box = [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in box] if box else []
        lines.append(
            {
                'text': cleaned_text,
                'confidence': min(100.0, max(0.0, conf_pct)),
                'box': normalized_box,
                'page': page_num,
            }
        )
    return _sort_lines(lines)


def _parse_rapidv3_output(out, page_num: int) -> list[dict]:
    lines = []
    txts = getattr(out, 'txts', None) if out is not None else None
    if txts is None or len(txts) == 0:
        return lines
    raw_boxes = getattr(out, 'boxes', None)
    boxes = raw_boxes if raw_boxes is not None else []
    raw_scores = getattr(out, 'scores', None)
    scores = raw_scores if raw_scores is not None else []
    for idx, text in enumerate(txts):
        cleaned_text = normalize_unicode(str(text or '').strip())
        if not cleaned_text:
            continue
        raw_score = float(scores[idx]) if idx < len(scores) else 0.0
        conf_pct = round(raw_score * 100.0, 2) if raw_score <= 1.0 else round(raw_score, 2)
        raw_box = boxes[idx] if idx < len(boxes) else None
        norm_box = [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in raw_box] if raw_box is not None else []
        lines.append(
            {
                'text': cleaned_text,
                'confidence': min(100.0, max(0.0, conf_pct)),
                'box': norm_box,
                'page': page_num,
            }
        )
    return _sort_lines(lines)


def _avg_conf(lines: list[dict]) -> float:
    return round(sum(float(ln.get('confidence') or 0.0) for ln in lines) / len(lines), 2) if lines else 0.0


def _run_rapidocr_v3(
    bgr_image,
    page_num: int,
    ocr_version: OCRVersion,
    lang_rec: LangRec,
    det_ocr_version: OCRVersion = OCRVersion.PPOCRV4,
    lang_det: LangDet = LangDet.CH,
    use_cls: bool = True,
) -> tuple[list[dict], float]:
    engine = get_rapidocr_v3(
        ocr_version=ocr_version,
        lang_rec=lang_rec,
        det_ocr_version=det_ocr_version,
        lang_det=lang_det,
    )
    out = engine(bgr_image, use_cls=use_cls)
    lines = _parse_rapidv3_output(out, page_num)

    # Guard against ch_ppocr_mobile_v2.0_cls flipping horizontal MRZ/text lines 180 degrees ('>>>∀λ')
    if use_cls and any(_has_inverted_mrz_artifact(ln.get('text', '')) for ln in lines):
        out_nocls = engine(bgr_image, use_cls=False)
        nocls_lines = _parse_rapidv3_output(out_nocls, page_num)
        if nocls_lines:
            inv_cls = sum(1 for ln in lines if _has_inverted_mrz_artifact(ln.get('text', '')))
            inv_nocls = sum(1 for ln in nocls_lines if _has_inverted_mrz_artifact(ln.get('text', '')))
            if inv_nocls < inv_cls or (inv_nocls == inv_cls and _avg_conf(nocls_lines) >= _avg_conf(lines)):
                lines = nocls_lines

    return lines, _avg_conf(lines)


def _has_inverted_mrz_artifact(text: str) -> bool:
    """Detect upside-down MRZ / glyph artifacts emitted when the 180-deg line classifier misfires."""
    if not text:
        return False
    return bool(re.search(r'>{4,}|[∀λ∨∠∑∏]', text))


def _run_tesseract(bgr_image, page_num: int, lang_spec: str, psm: int = 6) -> tuple[list[dict], float]:
    """Run Tesseract 5 LSTM and group word-level outputs into lines with real bounding boxes & confidences."""
    if not _tesseract_available() or not _has_tessdata_langs(lang_spec):
        return [], 0.0

    _configure_tesseract()
    rgb = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2RGB)
    data = pytesseract.image_to_data(rgb, lang=lang_spec, config=f'--psm {psm}', output_type=Output.DICT)

    grouped: dict[tuple[int, int, int], dict] = {}
    n = len(data.get('text', []))
    for i in range(n):
        word = normalize_unicode(str(data['text'][i] or '').strip())
        if not word:
            continue
        try:
            conf = float(data['conf'][i])
        except (TypeError, ValueError):
            conf = -1.0
        if conf < 0:
            continue

        key = (int(data['block_num'][i]), int(data['par_num'][i]), int(data['line_num'][i]))
        x = int(data['left'][i])
        y = int(data['top'][i])
        w = int(data['width'][i])
        h = int(data['height'][i])

        bucket = grouped.setdefault(
            key,
            {
                'words': [],
                'confs': [],
                'x1': x,
                'y1': y,
                'x2': x + w,
                'y2': y + h,
            },
        )
        bucket['words'].append(word)
        bucket['confs'].append(conf)
        bucket['x1'] = min(bucket['x1'], x)
        bucket['y1'] = min(bucket['y1'], y)
        bucket['x2'] = max(bucket['x2'], x + w)
        bucket['y2'] = max(bucket['y2'], y + h)

    lines = []
    for bucket in grouped.values():
        line_text = normalize_unicode(' '.join(bucket['words']).strip())
        if not line_text:
            continue
        avg_c = round(sum(bucket['confs']) / len(bucket['confs']), 2) if bucket['confs'] else 0.0
        x1, y1, x2, y2 = float(bucket['x1']), float(bucket['y1']), float(bucket['x2']), float(bucket['y2'])
        lines.append(
            {
                'text': line_text,
                'confidence': min(100.0, max(0.0, avg_c)),
                'box': [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                'page': page_num,
            }
        )

    _sort_lines(lines)
    page_avg = round(sum(ln['confidence'] for ln in lines) / len(lines), 2) if lines else 0.0
    return lines, page_avg


def _probe_osd(bgr_image) -> dict:
    """Use Tesseract OSD for coarse script & orientation detection when osd.traineddata is available."""
    if not _tesseract_available() or not _has_tessdata_langs('osd'):
        return {}
    _configure_tesseract()
    try:
        rgb = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2RGB)
        osd = pytesseract.image_to_osd(rgb, output_type=Output.DICT)
        return {
            'script': osd.get('script', ''),
            'script_conf': float(osd.get('script_conf') or 0.0),
            'rotate': int(osd.get('rotate') or 0),
        }
    except Exception:
        return {}


def _run_with_adaptive_fallback(
    primary_fn,
    preprocessed: dict,
    min_conf: float = 78.0,
    primary_key: str = 'enhanced_bgr',
) -> tuple[list[dict], float]:
    """Run an OCR callable on primary image variant, falling back to adaptive_bgr only if sparse or low-confidence."""
    primary_img = preprocessed.get(primary_key)
    if primary_img is None:
        primary_img = preprocessed['enhanced_bgr']
    lines_primary, avg_primary = primary_fn(primary_img)
    if len(lines_primary) >= 3 and avg_primary >= min_conf:
        return lines_primary, avg_primary

    lines_secondary, avg_secondary = primary_fn(preprocessed['adaptive_bgr'])
    if len(lines_secondary) > len(lines_primary) or (
        len(lines_secondary) == len(lines_primary) and avg_secondary > avg_primary
    ):
        return lines_secondary, avg_secondary
    return lines_primary, avg_primary


def run_ocr_on_page(preprocessed: dict) -> list[dict]:
    """Backward-compatible wrapper returning lines from the multilingual OCR router."""
    return run_multilingual_ocr_on_page(preprocessed)['lines']


def _line_y_band(box) -> tuple[float, float, float, float] | None:
    if not box or len(box) < 4:
        return None
    xs = [pt[0] for pt in box]
    ys = [pt[1] for pt in box]
    return min(xs), min(ys), max(xs), max(ys)


def _overlaps_existing_line(box, existing_lines: list[dict]) -> bool:
    metrics = _line_y_band(box)
    if metrics is None:
        return True
    x1, y1, x2, y2 = metrics
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    for ln in existing_lines:
        eb = _line_y_band(ln.get('box'))
        if eb is None:
            continue
        ex1, ey1, ex2, ey2 = eb
        # Vertical overlap > 40% of smaller height AND horizontal proximity
        inter_y = min(y2, ey2) - max(y1, ey1)
        min_h = max(1.0, min(y2 - y1, ey2 - ey1))
        inter_x = min(x2 + 25.0, ex2 + 25.0) - max(x1 - 25.0, ex1 - 25.0)
        if inter_y / min_h >= 0.35 and inter_x > 0:
            return True
        if ey1 - 6 <= cy <= ey2 + 6 and ex1 - 20 <= cx <= ex2 + 20:
            return True
    return False


def _merge_uncovered_dbnet_regions(
    tess_lines: list[dict],
    dbnet_lines: list[dict],
    bgr_image,
    lang_spec: str,
    page_num: int,
) -> list[dict]:
    """Recover headers, footers, or isolated numbers (like 12-digit Aadhaar IDs) detected by DBNet when Tesseract PSM missed them."""
    if not dbnet_lines or bgr_image is None:
        return tess_lines
    h_img, w_img = bgr_image.shape[:2]
    merged = list(tess_lines)
    cropped_probes = 0

    for dln in dbnet_lines:
        box = dln.get('box')
        txt = (dln.get('text') or '').strip()
        conf = float(dln.get('confidence') or 0.0)
        if not txt or _overlaps_existing_line(box, merged):
            continue

        # Clean high-confidence English/numeric box (e.g. '6310 2407 7955', 'Government of India', 'AADHAAR')
        is_clean_ascii = txt.isascii() and len(txt.strip()) >= 4 and not re.search(r'^[^A-Za-z0-9]+$', txt)
        if is_clean_ascii and conf >= 88.0:
            merged.append(dln)
            continue

        # Otherwise crop uncovered colored/noisy band and run single-line Tesseract PSM 7
        if cropped_probes < 3 and _tesseract_available() and _has_tessdata_langs(lang_spec):
            mb = _line_y_band(box)
            if mb is not None:
                x1, y1, x2, y2 = int(max(0, mb[0] - 10)), int(max(0, mb[1] - 8)), int(min(w_img, mb[2] + 10)), int(min(h_img, mb[3] + 8))
                if x2 > x1 + 12 and y2 > y1 + 10:
                    crop_lines, _ = _run_tesseract(bgr_image[y1:y2, x1:x2], page_num, lang_spec, psm=7)
                    cropped_probes += 1
                    best_crop = max(crop_lines, key=lambda c: c.get('confidence', 0.0), default=None)
                    if best_crop and best_crop.get('text') and float(best_crop.get('confidence', 0.0)) >= 45.0:
                        merged.append(
                            {
                                'text': best_crop['text'],
                                'confidence': best_crop['confidence'],
                                'box': box,
                                'page': page_num,
                            }
                        )
                        continue
        if conf >= 75.0 and len(txt) >= 4:
            merged.append(dln)

    return _sort_lines(merged)


def _needs_multi_supplement(primary_lines: list[dict]) -> bool:
    """Run the secondary MULTI detector only when a travel doc appears to miss stamped name lines or has sparse output."""
    if not primary_lines:
        return False
    if len(primary_lines) < 6:
        return True
    upper_all = ' '.join(ln.get('text', '') for ln in primary_lines).upper()
    if 'VISA' not in upper_all:
        return False
    # If a Visa already has an uppercase 2+ word line right after the 'Given Name' / 'Name' label, skip redundant pass
    for idx, ln in enumerate(primary_lines):
        if re.search(r'(?:given\s*name|surname|last\s*name|\bkame\b)', ln.get('text', ''), re.IGNORECASE):
            for nxt in primary_lines[idx + 1:idx + 3]:
                ntxt = (nxt.get('text') or '').strip()
                if re.match(r'^[A-Z]{3,}(?:\s+[A-Z]{2,})+$', ntxt):
                    return False
            return True
    return False


def _supplement_stamped_latin_words(primary_lines: list[dict], preprocessed: dict, page_num: int) -> list[dict]:
    """Recover clean Latin words (e.g. names under ink stamps) missed by CH DBNet using MULTI DBNet."""
    probe_img = preprocessed.get('deskewed_bgr') if preprocessed.get('deskewed_bgr') is not None else preprocessed.get('enhanced_bgr')
    if probe_img is None:
        return primary_lines
    try:
        multi_lines, _ = _run_rapidocr_v3(
            probe_img,
            page_num,
            OCRVersion.PPOCRV5,
            LangRec.EN,
            det_ocr_version=OCRVersion.PPOCRV4,
            lang_det=LangDet.MULTI,
            use_cls=False,
        )
    except Exception as exc:
        logger.debug('MULTI detector supplement skipped: %s', exc)
        return primary_lines

    candidates = []
    for mln in multi_lines:
        txt = (mln.get('text') or '').strip()
        conf = float(mln.get('confidence') or 0.0)
        box = mln.get('box')
        if conf < 88.0 or not box or len(txt) < 3 or not txt.isascii():
            continue
        if not re.search(r'[A-Za-z]{2,}', txt):
            continue
        if _overlaps_existing_line(box, primary_lines):
            continue
        band = _line_y_band(box)
        if band is not None:
            candidates.append((band, txt, conf, box))

    if not candidates:
        return primary_lines

    # Group uncovered words lying on the same horizontal row left-to-right (e.g. 'SHARMA' + 'AARAV')
    candidates.sort(key=lambda item: (item[0][1], item[0][0]))
    rows: list[list[tuple[tuple[float, float, float, float], str, float, list]]] = []
    for item in candidates:
        x1, y1, x2, y2 = item[0]
        h = max(8.0, y2 - y1)
        placed = False
        for row in rows:
            rx1, ry1, rx2, ry2 = row[0][0]
            if abs(y1 - ry1) <= max(14.0, h * 0.85):
                row.append(item)
                placed = True
                break
        if not placed:
            rows.append([item])

    merged = list(primary_lines)
    for row in rows:
        row.sort(key=lambda item: item[0][0])
        joined_text = ' '.join(item[1] for item in row)
        avg_c = round(sum(item[2] for item in row) / len(row), 2)
        min_x = min(item[0][0] for item in row)
        min_y = min(item[0][1] for item in row)
        max_x = max(item[0][2] for item in row)
        max_y = max(item[0][3] for item in row)
        merged.append(
            {
                'text': joined_text,
                'confidence': avg_c,
                'box': [[min_x, min_y], [max_x, min_y], [max_x, max_y], [min_x, max_y]],
                'page': page_num,
            }
        )

    return _sort_lines(merged)


def _run_explicit_language(preprocessed: dict, lang_code: str, page_num: int) -> dict | None:
    """Execute the benchmarked optimal engine for a known/hinted language code."""
    code = (lang_code or '').lower().strip()
    if code == 'en':
        lines, _ = _run_with_adaptive_fallback(
            lambda img: _run_rapidocr_v3(img, page_num, OCRVersion.PPOCRV5, LangRec.EN),
            preprocessed,
        )
        return {
            'lines': lines,
            'engine_name': 'RapidOCR-PPOCRv5',
            'engine_version': getattr(rapidocr, '__version__', '3.10'),
            'model_version': 'en_PP-OCRv5_rec_mobile',
        }

    if code in {'fr', 'es', 'de'}:
        lines, _ = _run_with_adaptive_fallback(
            lambda img: _run_rapidocr_v3(img, page_num, OCRVersion.PPOCRV5, LangRec.LATIN),
            preprocessed,
        )
        return {
            'lines': lines,
            'engine_name': 'RapidOCR-PPOCRv5',
            'engine_version': getattr(rapidocr, '__version__', '3.10'),
            'model_version': 'latin_PP-OCRv5_rec_mobile',
        }

    tess_map = {
        'hi': 'eng+hin',
        'gu': 'eng+guj',
        'ar': 'eng+ara',
        'zh': 'eng+chi_sim',
        'ja': 'eng+jpn',
        'ru': 'eng+rus',
    }
    if code in tess_map:
        tspec = tess_map[code]
        if _tesseract_available() and _has_tessdata_langs(tspec):
            psm_mode = 3 if code in {'hi', 'gu'} else 6
            img_key = 'deskewed_bgr' if code in {'hi', 'gu'} else 'enhanced_bgr'
            lines, _ = _run_with_adaptive_fallback(
                lambda img: _run_tesseract(img, page_num, tspec, psm=psm_mode),
                preprocessed,
                min_conf=68.0,
                primary_key=img_key,
            )
            return {
                'lines': lines,
                'engine_name': 'Tesseract-5',
                'engine_version': str(pytesseract.get_tesseract_version()),
                'model_version': f'tessdata_fast/{tspec}',
            }

        # Fallback to RapidOCR ONNX models for scripts RapidOCR covers
        rapid_fallback = {
            'ar': (OCRVersion.PPOCRV5, LangRec.ARABIC, 'arabic_PP-OCRv5_rec_mobile'),
            'hi': (OCRVersion.PPOCRV5, LangRec.DEVANAGARI, 'devanagari_PP-OCRv5_rec_mobile'),
            'zh': (OCRVersion.PPOCRV5, LangRec.CH, 'ch_PP-OCRv5_rec_mobile'),
            'ja': (OCRVersion.PPOCRV4, LangRec.JAPAN, 'japan_PP-OCRv4_rec_mobile'),
            'ru': (OCRVersion.PPOCRV5, LangRec.CYRILLIC, 'cyrillic_PP-OCRv5_rec_mobile'),
        }
        if code in rapid_fallback:
            ver, lrec, mname = rapid_fallback[code]
            lines, _ = _run_with_adaptive_fallback(
                lambda img: _run_rapidocr_v3(img, page_num, ver, lrec),
                preprocessed,
            )
            return {
                'lines': lines,
                'engine_name': f'RapidOCR-{ver.name}',
                'engine_version': getattr(rapidocr, '__version__', '3.10'),
                'model_version': mname,
            }

    return None


def _looks_like_clean_latin_or_mrz(lines: list[dict]) -> bool:
    if not lines:
        return False
    text = '\n'.join(ln['text'] for ln in lines)
    avg_conf = sum(ln['confidence'] for ln in lines) / len(lines)
    if '<<' in text and avg_conf >= 82.0:
        return True
    lang_info = detect_language_and_script(text, lines)
    return lang_info['detected_language'] in {'en', 'fr', 'es', 'de'} and avg_conf >= 82.0


def run_multilingual_ocr_on_page(
    preprocessed: dict,
    language_hint: str = 'auto',
    engine_preference: str = 'auto',
) -> dict:
    """Route a preprocessed page through script probing & cached multilingual OCR engines."""
    page_num = preprocessed['page_num']
    enhanced = preprocessed['enhanced_bgr']
    hint = (language_hint or 'auto').lower().strip()
    pref = (engine_preference or 'auto').lower().strip()

    # Optional legacy-only override if explicitly configured
    if pref == 'legacy':
        engine = get_ocr_engine()
        lines, _ = _run_with_adaptive_fallback(
            lambda img: (lambda res: (_parse_legacy_output(res, page_num), 0.0))(engine(img)[0]),
            preprocessed,
        )
        return {
            'lines': lines,
            'engine_name': 'RapidOCR-PPOCRv4',
            'engine_version': getattr(rapidocr_onnxruntime, '__version__', '1.4'),
            'model_version': 'ch_PP-OCRv4_rec_infer',
            'probe': {},
        }

    if hint != 'auto':
        routed = _run_explicit_language(preprocessed, hint, page_num)
        if routed is not None:
            routed['probe'] = {'explicit_hint': hint}
            return routed

    osd = _probe_osd(enhanced)
    osd_script = (osd.get('script') or '').lower()
    osd_conf = float(osd.get('script_conf') or 0.0)

    # Strong non-Latin OSD signals route directly to the highest-accuracy specialist model
    if osd_script == 'arabic' and osd_conf >= 1.2:
        routed = _run_explicit_language(preprocessed, 'ar', page_num)
        if routed:
            routed['probe'] = {'osd': osd}
            return routed

    if osd_script == 'cyrillic' and osd_conf >= 1.5:
        routed = _run_explicit_language(preprocessed, 'ru', page_num)
        if routed:
            routed['probe'] = {'osd': osd}
            return routed

    if osd_script in {'han', 'japanese'}:
        if _tesseract_available() and _has_tessdata_langs('jpn+chi_sim+eng'):
            probe_lines, _ = _run_tesseract(enhanced, page_num, 'jpn+chi_sim+eng', psm=6)
            probe_text = '\n'.join(ln['text'] for ln in probe_lines)
            scr = analyze_scripts(probe_text)
            target_lang = 'ja' if scr['primary_script'] == 'JAPANESE' else 'zh'
            routed = _run_explicit_language(preprocessed, target_lang, page_num)
            if routed:
                routed['probe'] = {'osd': osd, 'cjk_resolved': target_lang}
                return routed

    # Try RapidOCR EN (0% CER on EN + accurate MRZ '<' brackets + resilient to guilloche patterns)
    en_lines, en_avg = _run_with_adaptive_fallback(
        lambda img: _run_rapidocr_v3(img, page_num, OCRVersion.PPOCRV5, LangRec.EN),
        preprocessed,
    )
    en_text = '\n'.join(ln['text'] for ln in en_lines)
    en_lang_info = detect_language_and_script(en_text, en_lines) if en_lines else {'detected_language': 'unknown'}

    upper_en = en_text.upper()
    has_weak_line = any(ln['confidence'] < 85.0 for ln in en_lines)
    has_mrz_or_travel_title = (
        '<<' in upper_en
        or bool(re.search(r'\b(PASSPORT|VISA|PASSEPORT|REISEPASS|PASAPORTE)\b', upper_en))
    )

    # Indic routing only runs on non-MRZ / non-international-travel documents, or when OSD
    # clearly identifies Devanagari/Gujarati without MRZ/travel headings. Never let a noisy
    # Tesseract pass over stamps/guilloche overwrite a clean RapidOCR EN travel-document read.
    if not has_mrz_or_travel_title and osd_script in {'devanagari', 'gujarati'} and osd_conf >= 1.0:
        target_indic = 'hi' if osd_script == 'devanagari' else 'gu'
        routed = _run_explicit_language(preprocessed, target_indic, page_num)
        if routed:
            routed_avg = _avg_conf(routed['lines'])
            if routed_avg >= max(62.0, en_avg - 12.0):
                probe_img = preprocessed.get('deskewed_bgr') if preprocessed.get('deskewed_bgr') is not None else enhanced
                if target_indic == 'hi' and not any(
                    re.search(r'(?<!\d)\d{4}[\s\-]?\d{4}[\s\-]?\d{4}(?!\d)', ln.get('text', ''))
                    for ln in routed['lines']
                ):
                    routed['lines'] = _merge_uncovered_dbnet_regions(
                        routed['lines'], en_lines, probe_img, 'eng+hin', page_num
                    )
                elif target_indic == 'gu':
                    routed['lines'] = _merge_uncovered_dbnet_regions(
                        routed['lines'], en_lines, probe_img, 'eng+guj', page_num
                    )
                routed['probe'] = {'osd': osd, 'dbnet_merged': True}
                return routed

    indian_bilingual_hint = (
        any(k in upper_en for k in ('GOVERNMENT OF INDIA', 'AADHAAR', 'AADHAR', 'UIDAI', 'UNIQUE IDENTIFICATION'))
        and not has_mrz_or_travel_title
    )
    needs_script_probe = (
        not has_mrz_or_travel_title
        and (
            not osd
            or osd_script != 'latin'
            or osd_conf < 2.0
            or has_weak_line
            or indian_bilingual_hint
            or not _looks_like_clean_latin_or_mrz(en_lines)
        )
    )

    if needs_script_probe and _tesseract_available() and _has_tessdata_langs('eng+hin+guj'):
        probe_img = preprocessed.get('deskewed_bgr') if preprocessed.get('deskewed_bgr') is not None else enhanced
        indic_lines, _ = _run_tesseract(probe_img, page_num, 'eng+hin+guj', psm=3)
        indic_text = '\n'.join(ln['text'] for ln in indic_lines)
        indic_scr = analyze_scripts(indic_text)
        guj_cnt = indic_scr['script_counts'].get('GUJARATI', 0)
        dev_cnt = indic_scr['script_counts'].get('DEVANAGARI', 0)
        if guj_cnt >= 4 and guj_cnt >= dev_cnt:
            routed = _run_explicit_language(preprocessed, 'gu', page_num)
            if routed and _avg_conf(routed['lines']) >= max(62.0, en_avg - 12.0):
                routed['lines'] = _merge_uncovered_dbnet_regions(
                    routed['lines'], en_lines, probe_img, 'eng+guj', page_num
                )
                routed['probe'] = {'osd': osd, 'indic_resolved': 'gu', 'dbnet_merged': True}
                return routed
        if dev_cnt >= 4:
            routed = _run_explicit_language(preprocessed, 'hi', page_num)
            if routed and _avg_conf(routed['lines']) >= max(62.0, en_avg - 12.0):
                routed['lines'] = _merge_uncovered_dbnet_regions(
                    routed['lines'], en_lines, probe_img, 'eng+hin', page_num
                )
                routed['probe'] = {'osd': osd, 'indic_resolved': 'hi', 'dbnet_merged': True}
                return routed

    # If European diacritics or French/Spanish/German detected, upgrade to LATIN rec model (0% CER on FR/ES/DE accents)
    if en_lang_info.get('detected_language') in {'fr', 'es', 'de'}:
        lat_lines, lat_avg = _run_with_adaptive_fallback(
            lambda img: _run_rapidocr_v3(img, page_num, OCRVersion.PPOCRV5, LangRec.LATIN),
            preprocessed,
        )
        if lat_avg >= max(80.0, en_avg - 5.0) and lat_lines:
            return {
                'lines': lat_lines,
                'engine_name': 'RapidOCR-PPOCRv5',
                'engine_version': getattr(rapidocr, '__version__', '3.10'),
                'model_version': 'latin_PP-OCRv5_rec_mobile',
                'probe': {'osd': osd, 'latin_upgraded_from': 'en'},
            }

    if (has_mrz_or_travel_title or en_lang_info.get('detected_language') == 'en') and _needs_multi_supplement(en_lines):
        en_lines = _supplement_stamped_latin_words(en_lines, preprocessed, page_num)

    if _looks_like_clean_latin_or_mrz(en_lines):
        return {
            'lines': en_lines,
            'engine_name': 'RapidOCR-PPOCRv5',
            'engine_version': getattr(rapidocr, '__version__', '3.10'),
            'model_version': 'en_PP-OCRv5_rec_mobile',
            'probe': {'osd': osd},
        }

    # Try Arabic fallback if Indic wasn't triggered and RapidOCR was low confidence
    if en_avg < 80.0 and _tesseract_available() and _has_tessdata_langs('eng+ara'):
        ara_lines, ara_avg = _run_tesseract(enhanced, page_num, 'eng+ara', psm=6)
        ara_text = '\n'.join(ln['text'] for ln in ara_lines)
        if analyze_scripts(ara_text)['primary_script'] == 'ARABIC' and ara_avg >= en_avg:
            return {
                'lines': ara_lines,
                'engine_name': 'Tesseract-5',
                'engine_version': str(pytesseract.get_tesseract_version()),
                'model_version': 'tessdata_fast/eng+ara',
                'probe': {'osd': osd, 'fallback_resolved': 'ar'},
            }

    return {
        'lines': en_lines,
        'engine_name': 'RapidOCR-PPOCRv5',
        'engine_version': getattr(rapidocr, '__version__', '3.10'),
        'model_version': 'en_PP-OCRv5_rec_mobile',
        'probe': {'osd': osd},
    }
