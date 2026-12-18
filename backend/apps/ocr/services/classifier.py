"""OCR-driven document category classifier with explicit NEEDS_REVIEW threshold."""

from apps.documents.models import DocumentType
from apps.ocr.models import ClassificationStatus

CATEGORY_KEYWORDS = {
    DocumentType.PASSPORT: ('PASSPORT', 'PASSEPORT', 'REPUBLIC', 'P<', 'SURNAME', 'GIVEN NAME'),
    DocumentType.VISA: ('VISA', 'ENTRIES', 'NUMBER OF ENTRIES', 'VISA CATEGORY', 'DURATION OF STAY', 'V<'),
    DocumentType.NATIONAL_ID: ('NATIONAL ID', 'IDENTITY CARD', 'CITIZEN', 'RESIDENT', 'ID NUMBER', 'IDENTIFICATION'),
    DocumentType.DRIVING_LICENSE: ('DRIVING LICENCE', 'DRIVING LICENSE', 'DRIVER LICENSE', 'DRIVER LICENCE', 'VEHICLE', 'CATEGORIES'),
    DocumentType.PERMIT: ('PERMIT', 'WORK PERMIT', 'RESIDENCE PERMIT', 'AUTHORIZATION TO WORK'),
    DocumentType.TRAVEL_AUTHORIZATION: ('TRAVEL AUTHORIZATION', 'ESTA', 'ETA', 'ELECTRONIC TRAVEL'),
}


def classify_document(raw_text: str, mrz_data: dict, declared_type: str = DocumentType.OTHER) -> tuple[str, float, str]:
    """Classify document type from OCR text and MRZ features.

    Returns (detected_type, confidence_percent, classification_status).
    Never silently guesses when OCR evidence is insufficient.
    """
    upper_text = (raw_text or '').upper()
    scores = {cat: 0.0 for cat in CATEGORY_KEYWORDS}

    if mrz_data.get('detected') and not mrz_data.get('malformed'):
        fmt = mrz_data.get('format', '')
        if fmt == 'TD3':
            scores[DocumentType.PASSPORT] += 0.65
        elif fmt.startswith('MRV'):
            scores[DocumentType.VISA] += 0.65
        elif fmt == 'TD1':
            scores[DocumentType.NATIONAL_ID] += 0.55

    for category, keywords in CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in upper_text)
        if hits:
            scores[category] += min(0.75, hits * 0.25)

    best_cat, best_score = max(scores.items(), key=lambda kv: kv[1])

    if best_score < 0.45:
        fallback = declared_type if declared_type in DocumentType.values else DocumentType.OTHER
        conf = round(max(10.0, best_score * 100.0), 2)
        return fallback, conf, ClassificationStatus.NEEDS_REVIEW

    sorted_scores = sorted(scores.values(), reverse=True)
    margin = sorted_scores[0] - (sorted_scores[1] if len(sorted_scores) > 1 else 0.0)
    confidence = min(99.0, round((best_score * 0.75 + margin * 0.25) * 100.0, 2))
    status = ClassificationStatus.CLASSIFIED if confidence >= 60.0 else ClassificationStatus.NEEDS_REVIEW
    return best_cat, confidence, status
