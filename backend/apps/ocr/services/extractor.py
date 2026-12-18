"""Document-type-specific structured field extraction from OCR lines."""

import re

from django.conf import settings

from apps.documents.models import DocumentType
from apps.ocr.models import FieldExtractionStatus
from apps.ocr.services.mrz import _looks_like_mrz_line

FIELD_SCHEMAS = {
    DocumentType.PASSPORT: [
        ('surname', 'Surname'),
        ('given_names', 'Given Names'),
        ('full_name', 'Full Name'),
        ('document_number', 'Passport Number'),
        ('nationality', 'Nationality'),
        ('date_of_birth', 'Date of Birth'),
        ('sex', 'Sex'),
        ('issue_date', 'Date of Issue'),
        ('expiry_date', 'Expiry Date'),
        ('issuing_country', 'Issuing Country'),
        ('mrz_line_1', 'MRZ Line 1'),
        ('mrz_line_2', 'MRZ Line 2'),
    ],
    DocumentType.VISA: [
        ('document_number', 'Visa Number'),
        ('full_name', 'Applicant Name'),
        ('visa_category', 'Visa Category'),
        ('issue_date', 'Issue Date'),
        ('expiry_date', 'Expiry Date'),
        ('entries', 'Number of Entries'),
        ('issuing_country', 'Issuing Country'),
    ],
    DocumentType.NATIONAL_ID: [
        ('document_number', 'ID Number'),
        ('full_name', 'Full Name'),
        ('date_of_birth', 'Date of Birth'),
        ('address', 'Address'),
        ('issuing_authority', 'Issuing Authority'),
        ('issue_date', 'Issue Date'),
        ('expiry_date', 'Expiry Date'),
    ],
    DocumentType.DRIVING_LICENSE: [
        ('document_number', 'Licence Number'),
        ('full_name', 'Full Name'),
        ('date_of_birth', 'Date of Birth'),
        ('vehicle_categories', 'Vehicle Categories'),
        ('issue_date', 'Issue Date'),
        ('expiry_date', 'Expiry Date'),
        ('issuing_authority', 'Issuing Authority'),
    ],
}

COMMON_SCHEMA = [
    ('full_name', 'Full Name'),
    ('document_number', 'Document Number'),
    ('nationality', 'Nationality'),
    ('date_of_birth', 'Date of Birth'),
    ('sex', 'Gender'),
    ('issue_date', 'Issue Date'),
    ('expiry_date', 'Expiry Date'),
    ('issuing_authority', 'Issuing Authority'),
    ('issuing_country', 'Country of Issue'),
]

LABEL_PATTERNS = {
    'surname': [r'\bsurname\b', r'\blast\s*name\b', r'\bfamily\s*name\b'],
    'given_names': [r'\bgiven\s*names?\b', r'\bfirst\s*name\b', r'\bforenames?\b'],
    'full_name': [r'\bfull\s*name\b', r'\bapplicant\s*name\b', r'\bholder\s*name\b', r'\bname\b'],
    'document_number': [
        r'\bpassport\s*(?:no\.?|number)\b',
        r'\bvisa\s*(?:no\.?|number)\b',
        r'\blicen[cs]e\s*(?:no\.?|number)\b',
        r'\bid\s*(?:no\.?|number)\b',
        r'\bdocument\s*(?:no\.?|number)\b',
        r'\bpermit\s*(?:no\.?|number)\b',
    ],
    'nationality': [r'\bnationality\b', r'\bcitizenship\b'],
    'date_of_birth': [r'\bdate\s*of\s*birth\b', r'\bbirth\s*date\b', r'\bdob\b'],
    'sex': [r'\bsex\b', r'\bgender\b'],
    'issue_date': [r'\bdate\s*of\s*issue\b', r'\bissue\s*date\b', r'\bissued\s*on\b'],
    'expiry_date': [r'\bdate\s*of\s*expiry\b', r'\bexpiry\s*date\b', r'\bvalid\s*until\b', r'\bexpires?\b'],
    'issuing_country': [r'\bissuing\s*country\b', r'\bcountry\s*(?:of\s*issue|code)\b'],
    'issuing_authority': [r'\bissuing\s*authority\b', r'\bauthority\b', r'\bissued\s*by\b'],
    'visa_category': [r'\bvisa\s*(?:type|category|class)\b', r'\bcategory\b'],
    'entries': [r'\b(?:number\s*of\s*)?entries\b'],
    'address': [r'\baddress\b', r'\bresidence\b'],
    'vehicle_categories': [r'\bvehicle\s*(?:categories|class(?:es)?)\b', r'\bcategories\b'],
}


def _extract_value_from_line(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None
    tail = text[match.end():].strip()
    # Strip common OCR separator punctuation (:, ., -, /)
    tail = re.sub(r'^[\s:.\-/]+', '', tail).strip()
    return tail


def extract_structured_fields(document_type: str, lines: list[dict], mrz_data: dict) -> list[dict]:
    """Extract document-type-specific structured fields from visual OCR lines and MRZ."""
    schema = FIELD_SCHEMAS.get(document_type, COMMON_SCHEMA)
    low_conf_threshold = float(getattr(settings, 'OCR_LOW_CONFIDENCE_THRESHOLD', 80.0))

    visual_lines = [ln for ln in lines if not _looks_like_mrz_line(ln.get('text', ''))]
    extracted_map: dict[str, dict] = {}

    for idx, ln in enumerate(visual_lines):
        text = ln.get('text', '').strip()
        if not text:
            continue

        for field_key, patterns in LABEL_PATTERNS.items():
            if field_key in extracted_map:
                continue
            for pat in patterns:
                val = _extract_value_from_line(text, pat)
                if val is None:
                    continue

                conf = ln.get('confidence')
                page = ln.get('page', 1)
                box = ln.get('box')

                if not val and idx + 1 < len(visual_lines):
                    nxt = visual_lines[idx + 1]
                    if nxt.get('page', 1) == page:
                        nxt_text = nxt.get('text', '').strip()
                        # Only take next line if it doesn't look like another field label
                        if nxt_text and ':' not in nxt_text:
                            val = nxt_text
                            conf = nxt.get('confidence', conf)
                            box = nxt.get('box', box)

                if val:
                    # Clean minor OCR space artifacts inside short codes/dates if needed
                    cleaned_val = re.sub(r'\s+', ' ', val).strip()
                    extracted_map[field_key] = {
                        'value': cleaned_val,
                        'confidence': conf,
                        'source_page': page,
                        'bounding_box': box,
                    }
                    break

    # Compose full_name from given_names + surname if full_name was not directly labeled
    if 'full_name' not in extracted_map and ('surname' in extracted_map or 'given_names' in extracted_map):
        given = extracted_map.get('given_names', {}).get('value', '')
        sur = extracted_map.get('surname', {}).get('value', '')
        combined = ' '.join(p for p in (given, sur) if p).strip()
        if combined:
            confs = [
                c
                for c in (
                    extracted_map.get('given_names', {}).get('confidence'),
                    extracted_map.get('surname', {}).get('confidence'),
                )
                if c is not None
            ]
            extracted_map['full_name'] = {
                'value': combined,
                'confidence': round(sum(confs) / len(confs), 2) if confs else None,
                'source_page': (extracted_map.get('surname') or extracted_map.get('given_names')).get('source_page', 1),
                'bounding_box': (extracted_map.get('surname') or extracted_map.get('given_names')).get('bounding_box'),
            }

    # Add MRZ lines when present
    if mrz_data.get('detected'):
        mrz_lines = mrz_data.get('raw_lines') or []
        if len(mrz_lines) >= 1:
            extracted_map['mrz_line_1'] = {
                'value': mrz_lines[0],
                'confidence': mrz_data.get('confidence'),
                'source_page': mrz_data.get('page', 1),
                'bounding_box': None,
            }
        if len(mrz_lines) >= 2:
            extracted_map['mrz_line_2'] = {
                'value': mrz_lines[1],
                'confidence': mrz_data.get('confidence'),
                'source_page': mrz_data.get('page', 1),
                'bounding_box': None,
            }

    results = []
    for field_name, field_label in schema:
        hit = extracted_map.get(field_name)
        if not hit or not hit.get('value'):
            results.append(
                {
                    'field_name': field_name,
                    'field_label': field_label,
                    'extracted_value': '',
                    'confidence': None,
                    'source_page': 1,
                    'bounding_box': None,
                    'extraction_status': FieldExtractionStatus.NOT_DETECTED,
                }
            )
            continue

        conf = hit.get('confidence')
        if conf is not None and conf < 40.0:
            status = FieldExtractionStatus.UNREADABLE
        elif conf is not None and conf < low_conf_threshold:
            status = FieldExtractionStatus.REQUIRES_REVIEW
        else:
            status = FieldExtractionStatus.EXTRACTED

        results.append(
            {
                'field_name': field_name,
                'field_label': field_label,
                'extracted_value': hit['value'],
                'confidence': conf,
                'source_page': hit.get('source_page', 1),
                'bounding_box': hit.get('bounding_box'),
                'extraction_status': status,
            }
        )

    return results
