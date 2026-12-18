"""RapidOCR (PP-OCRv4 ONNX) engine wrapper."""

import threading

import rapidocr_onnxruntime
from rapidocr_onnxruntime import RapidOCR

_ENGINE_LOCK = threading.Lock()
_ENGINE_INSTANCE = None


def get_ocr_engine() -> RapidOCR:
    """Return a thread-safe lazy-initialized RapidOCR instance."""
    global _ENGINE_INSTANCE
    if _ENGINE_INSTANCE is None:
        with _ENGINE_LOCK:
            if _ENGINE_INSTANCE is None:
                _ENGINE_INSTANCE = RapidOCR()
    return _ENGINE_INSTANCE


def get_engine_version() -> str:
    return getattr(rapidocr_onnxruntime, '__version__', '1.4')


def _parse_ocr_output(raw_result, page_num: int) -> list[dict]:
    lines = []
    if not raw_result:
        return lines
    for item in raw_result:
        if not item or len(item) < 3:
            continue
        box, text, score = item[0], item[1], item[2]
        cleaned_text = str(text or '').strip()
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
    # Sort top-to-bottom, left-to-right for deterministic reading order
    lines.sort(
        key=lambda ln: (
            ln['box'][0][1] if ln['box'] else 0.0,
            ln['box'][0][0] if ln['box'] else 0.0,
        )
    )
    return lines


def run_ocr_on_page(preprocessed: dict) -> list[dict]:
    """Run OCR on enhanced BGR image, falling back to adaptive variant when sparse."""
    engine = get_ocr_engine()
    page_num = preprocessed['page_num']

    raw_primary, _ = engine(preprocessed['enhanced_bgr'])
    lines_primary = _parse_ocr_output(raw_primary, page_num)

    avg_primary = (
        sum(ln['confidence'] for ln in lines_primary) / len(lines_primary)
        if lines_primary
        else 0.0
    )

    if len(lines_primary) >= 3 and avg_primary >= 78.0:
        return lines_primary

    raw_secondary, _ = engine(preprocessed['adaptive_bgr'])
    lines_secondary = _parse_ocr_output(raw_secondary, page_num)
    avg_secondary = (
        sum(ln['confidence'] for ln in lines_secondary) / len(lines_secondary)
        if lines_secondary
        else 0.0
    )

    if len(lines_secondary) > len(lines_primary) or (
        len(lines_secondary) == len(lines_primary) and avg_secondary > avg_primary
    ):
        return lines_secondary
    return lines_primary
