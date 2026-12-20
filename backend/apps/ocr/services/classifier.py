"""OCR-driven multilingual document category & subtype classifier with NEEDS_REVIEW threshold."""

import re

from apps.documents.models import DocumentType
from apps.ocr.models import ClassificationStatus

CATEGORY_KEYWORDS = {
    DocumentType.PASSPORT: (
        'PASSPORT', 'PASSEPORT', 'REISEPASS', 'PASAPORTE', 'REPUBLIC', 'P<', 'SURNAME', 'GIVEN NAME',
        'पासपोर्ट', 'પારપત્ર', 'પાસપોર્ટ', 'جواز سفر', 'جواز السفر', '护照', '旅券', 'ПАСПОРТ',
    ),
    DocumentType.VISA: (
        'VISA', 'ENTRIES', 'NO OF ENTRIES', 'NUMBER OF ENTRIES', 'VISA CATEGORY', 'VISA TYPE',
        'DURATION OF STAY', 'TOURIST', 'MULTIPLE', 'V<', 'VT',
        'वीज़ा', 'वीजा', 'વિઝા', 'تأشيرة', 'التأشيرة', '签证', '査証', 'ВИЗА',
    ),
    DocumentType.AADHAAR: (
        'AADHAAR', 'AADHAR', 'UNIQUE IDENTIFICATION AUTHORITY', 'UIDAI', 'MERA AADHAAR',
        'MERI PEHCHAN', 'आधार', 'मेरा आधार', 'अपनी पहचान', 'मेरी पहचान', 'भारतीय विशिष्ट पहचान प्राधिकरण',
        'आम आदमी का अधिकार', 'AAM AADMI KA ADHIKAR',
    ),
    DocumentType.NATIONAL_ID: (
        'NATIONAL ID', 'IDENTITY CARD', 'CARTE NATIONALE', 'DOCUMENTO NACIONAL', 'PERSONALAUSWEIS',
        'CITIZEN', 'RESIDENT', 'ID NUMBER', 'IDENTIFICATION', 'ELECTION COMMISSION', 'ELECTOR',
        'VOTER ID', 'EPIC', 'INCOME TAX', 'PERMANENT ACCOUNT NUMBER', 'EMIRATES ID', 'RESIDENT ID',
        'पहचान पत्र', 'ઓળખ કાર્ડ', 'بطاقة الهوية', 'الهوية الوطنية', '身份证', 'マイナンバー', 'УДОСТОВЕРЕНИЕ',
    ),
    DocumentType.DRIVING_LICENSE: (
        'DRIVING LICENCE', 'DRIVING LICENSE', 'DRIVER LICENSE', 'DRIVER LICENCE', 'MOTOR DRIVING',
        'PERMIS DE CONDUIRE', 'PERMISO DE CONDUCIR', 'FÜHRERSCHEIN', 'VEHICLE', 'CATEGORIES',
        'DL NO', 'D.L. NO', 'VALID TILL', 'CLASS OF VEHICLE', 'AUTHORISATION TO DRIVE', 'FORM 7',
        'MCWG', 'MCWOG', 'LMV', 'HMV', 'HGV', 'HPMV',
        'ड्राइविंग लाइसेंस', 'ડ્રાઇવિંગ લાયસન્સ', 'رخصة القيادة', '驾驶证', '運転免許', 'ВОДИТЕЛЬСКОЕ',
    ),
    DocumentType.PERMIT: (
        'PERMIT', 'WORK PERMIT', 'RESIDENCE PERMIT', 'STUDY PERMIT', 'ENTRY PERMIT', 'EMPLOYMENT PASS',
        'TITRE DE SÉJOUR', 'AUFENTHALTSTITEL', 'AUTHORIZATION TO WORK',
        'अनुमति', 'परमिट', 'પરમિટ', 'تصريح', '居留许可', '在留カード', 'РАЗРЕШЕНИЕ',
    ),
    DocumentType.TRAVEL_AUTHORIZATION: (
        'TRAVEL AUTHORIZATION', 'ELECTRONIC TRAVEL', 'ESTA', 'ETA', 'E-VISA', 'EVISA',
        'AUTORISATION DE VOYAGE', 'AUTHORIZATION NUMBER',
    ),
}

_AADHAAR_NUMBER_PATTERN = re.compile(r'(?<!\d)(?:\d{4}|[X*]{4})[\s\-]?\d{4}[\s\-]?\d{4}(?!\d)')
_VID_LINE_PATTERN = re.compile(r'\bVID\s*[:：]?\s*\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b', re.IGNORECASE)
_NON_AADHAAR_EXCLUSIONS = (
    'PASSPORT', 'PASSEPORT', 'REISEPASS', 'PASAPORTE',
    'INCOME TAX', 'PERMANENT ACCOUNT NUMBER', 'ELECTION COMMISSION',
    'ELECTOR PHOTO', 'DRIVING LICENCE', 'DRIVING LICENSE', 'VOTER ID',
)


def classify_document_with_profile(
    raw_text: str,
    mrz_data: dict,
    declared_type: str = DocumentType.OTHER,
) -> tuple[str, str, float, str]:
    """Classify document category and specific subtype from OCR text and MRZ features.

    Returns (detected_type, document_subtype, confidence_percent, classification_status).
    Never classifies generic Indian IDs as Aadhaar without genuine Aadhaar evidence.
    """
    text = raw_text or ''
    upper_text = text.upper()
    scores = {cat: 0.0 for cat in CATEGORY_KEYWORDS}

    if mrz_data.get('detected'):
        fmt = mrz_data.get('format', '')
        raw_mrz_l1 = (mrz_data.get('raw_lines') or [''])[0].upper()
        weight = 0.65 if not mrz_data.get('malformed') else 0.55
        if fmt == 'TD3' or (raw_mrz_l1.startswith('P') and fmt != 'MRV-A'):
            scores[DocumentType.PASSPORT] += weight
        elif fmt.startswith('MRV') or raw_mrz_l1.startswith('V'):
            scores[DocumentType.VISA] += weight
        elif fmt == 'TD1':
            scores[DocumentType.NATIONAL_ID] += weight

    has_visa_marker = ('VISA' in upper_text) or ('वीजा' in text) or ('वीज़ा' in text)
    for category, keywords in CATEGORY_KEYWORDS.items():
        if category == DocumentType.AADHAAR:
            continue
        if category == DocumentType.PASSPORT and has_visa_marker:
            # Visas routinely contain 'Passport No.' and 'Change of Passport' field labels — only score P< or standalone title
            clean_text = re.sub(r'\bPASSPORT\s*(?:NO\.?|NUMBER)\b|CHANGE\s+OF\s+PASSPORT', '', upper_text)
            hits = sum(1 for kw in keywords if kw in clean_text)
        else:
            hits = sum(1 for kw in keywords if kw in upper_text or kw in text)
        if hits:
            scores[category] += min(0.75, hits * 0.25)

    # Dedicated Aadhaar scoring using explicit UIDAI/Aadhaar features + non-Aadhaar exclusions
    has_exclusion = bool(mrz_data.get('detected')) or any(ex in upper_text for ex in _NON_AADHAAR_EXCLUSIONS)
    if not has_exclusion:
        aadhaar_hits = sum(1 for kw in CATEGORY_KEYWORDS[DocumentType.AADHAAR] if kw in upper_text or kw in text)
        has_vid = bool(_VID_LINE_PATTERN.search(text))
        # Exclude 16-digit VID before checking for 12-digit Aadhaar number
        text_no_vid = _VID_LINE_PATTERN.sub('', text)
        has_12_digit = bool(_AADHAAR_NUMBER_PATTERN.search(text_no_vid))
        has_india_header = ('GOVERNMENT OF INDIA' in upper_text) or ('भारत सरकार' in text)
        has_dob_gender = bool(re.search(r'\b(?:DOB|D0B|YEAR OF BIRTH)\b|जन्म\s*तिथि|तारीख', text, re.IGNORECASE)) and bool(
            re.search(r'\b(?:MALE|FEMALE|TRANSGENDER)\b|पुरुष|महिला', text, re.IGNORECASE)
        )

        # Unambiguous Aadhaar token ('AADHAAR', 'UIDAI', 'आधार', etc.) with no exclusion gives strong baseline
        aadhaar_score = (0.65 + min(0.25, (aadhaar_hits - 1) * 0.15)) if aadhaar_hits >= 1 else 0.0
        if has_vid:
            aadhaar_score += 0.25
        if has_12_digit and (has_india_header or aadhaar_hits > 0 or has_dob_gender):
            aadhaar_score += 0.25
        if has_india_header and has_dob_gender:
            aadhaar_score += 0.15
        if has_dob_gender and aadhaar_hits > 0:
            aadhaar_score += 0.15
        scores[DocumentType.AADHAAR] = min(1.0, aadhaar_score)

    best_cat, best_score = max(scores.items(), key=lambda kv: kv[1])

    if best_score < 0.45:
        fallback = declared_type if declared_type in DocumentType.values else DocumentType.OTHER
        conf = round(max(10.0, best_score * 100.0), 2)
        subtype = 'AADHAAR' if fallback == DocumentType.AADHAAR else ''
        return fallback, subtype, conf, ClassificationStatus.NEEDS_REVIEW

    sorted_scores = sorted(scores.values(), reverse=True)
    margin = sorted_scores[0] - (sorted_scores[1] if len(sorted_scores) > 1 else 0.0)
    confidence = min(99.0, round((best_score * 0.75 + margin * 0.25) * 100.0, 2))
    status = ClassificationStatus.CLASSIFIED if confidence >= 60.0 else ClassificationStatus.NEEDS_REVIEW
    subtype = 'AADHAAR' if best_cat == DocumentType.AADHAAR else ''
    return best_cat, subtype, confidence, status


def classify_document(raw_text: str, mrz_data: dict, declared_type: str = DocumentType.OTHER) -> tuple[str, float, str]:
    """Backward-compatible wrapper returning (detected_type, confidence_percent, classification_status)."""
    det_type, _subtype, conf, status = classify_document_with_profile(
        raw_text=raw_text,
        mrz_data=mrz_data,
        declared_type=declared_type,
    )
    return det_type, conf, status
