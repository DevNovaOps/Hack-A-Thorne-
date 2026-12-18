"""Document-type-specific structured field extraction from OCR lines."""

import re

from django.conf import settings

from apps.documents.models import DocumentType
from apps.ocr.models import FieldExtractionStatus
from apps.ocr.services.mrz import MRZ_COUNTRY_NATIONALITY_MAP, _looks_like_mrz_line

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
    'nationality': [
        r'\bnationalit[yée]\b',
        r'\bcitizenship\b',
    ],
    'date_of_birth': [
        r'\bdate\s*of\s*birth\b',
        r'\bdateof\s*birth\b',
        r'\bbirth\s*date\b',
        r'\bdob\b',
    ],
    'sex': [
        r'\bsex(?:e)?\b',
        r'\bgender\b',
    ],
    'issue_date': [
        r'\bdate\s*of\s*[il1]ss(?:ue)?\b',
        r'\bdateof\s*[il1]ss(?:ue)?\b',
        r'\b[il1]ssue\s*date\b',
        r'\bdate\s*[il1]ssued\b',
        r'\b[il1]ssued\s*on\b',
    ],
    'expiry_date': [
        r'\bdate\s*of\s*exp(?:iry|iration)?\b',
        r'\bdateof\s*exp(?:iry|iration)?\b',
        r'\bexpir(?:y|ation)\s*date\b',
        r'\bvalid\s*until\b',
        r'\bexpires?\b',
    ],
    'issuing_country': [r'\bissuing\s*country\b', r'\bcountry\s*(?:of\s*issue|code)\b'],
    'issuing_authority': [r'\bissuing\s*authority\b', r'\bauthority\b', r'\bissued\s*by\b'],
    'visa_category': [r'\bvisa\s*(?:type|category|class)\b', r'\bcategory\b'],
    'entries': [r'\b(?:number\s*of\s*)?entries\b'],
    'address': [r'\baddress\b', r'\bresidence\b'],
    'vehicle_categories': [r'\bvehicle\s*(?:categories|class(?:es)?)\b', r'\bcategories\b'],
}

KNOWN_LABEL_ONLY_WORDS = {
    'sex', 'sexe', 'gender', 'surname', 'given name', 'given names', 'name', 'full name',
    'nationality', 'nationalite', 'citizenship', 'date of birth', 'dateof birth', 'dob',
    'date of issue', 'dateof issue', 'date of iss', 'issue date', 'date issued',
    'date of expiry', 'dateof expiry', 'expiry date', 'passport no', 'passport number',
    'country code', 'type', 'place of birth', 'place of issue', 'signature',
}

KNOWN_NATIONALITY_DEMONYMS = set(MRZ_COUNTRY_NATIONALITY_MAP.values())

DATE_VALUE_REGEX = re.compile(
    r'(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}[./-]\d{1,2}[./-]\d{1,2}|\d{1,2}\s+[A-Z]{2,9}\s+\d{2,4}|[A-Z]{3,9}\s+\d{1,2}\s+\d{2,4})',
    re.IGNORECASE,
)


def _is_label_only(text: str) -> bool:
    cleaned = re.sub(r'[^a-z0-9\s]', ' ', str(text or '').lower())
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    if not cleaned:
        return True
    if cleaned in KNOWN_LABEL_ONLY_WORDS:
        return True
    for patterns in LABEL_PATTERNS.values():
        for pat in patterns:
            m = re.search(pat, text, flags=re.IGNORECASE)
            if m and not re.sub(r'^[\s:.\-/]+', '', text[m.end():]).strip():
                return True
    return False


def _strip_secondary_bilingual_label(tail: str, field_key: str) -> str:
    """Strip slash-repeated bilingual sub-labels like '/Sex', '/Nationalite', '/Date de delivrance'."""
    stripped = re.sub(r'^[\s:.\-]+', '', tail).strip()
    if not stripped.startswith('/'):
        return stripped

    after_slash = stripped[1:].strip()
    # Check if after_slash is a repeated label (e.g. 'Sex' in 'Sex/Sex', or 'Sex M' -> keep 'M')
    for pat in LABEL_PATTERNS.get(field_key, []):
        m = re.match(pat, after_slash, flags=re.IGNORECASE)
        if m:
            remainder = re.sub(r'^[\s:.\-/]+', '', after_slash[m.end():]).strip()
            return remainder

    # Bilingual French/secondary label before space or end
    tokens = after_slash.split()
    if tokens and tokens[0].lower() in {'sexe', 'nom', 'prenoms', 'nationalite', 'date', 'lieu', 'type'}:
        if len(tokens) == 1:
            return ''
    return after_slash


def _extract_value_from_line(text: str, pattern: str, field_key: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None
    tail = text[match.end():].strip()
    tail = _strip_secondary_bilingual_label(tail, field_key)
    tail = re.sub(r'^[\s:.\-]+', '', tail).strip()
    if tail and _is_label_only(tail):
        return ''
    return tail


def _normalize_sex_value(raw: str) -> str:
    cleaned = re.sub(r'[^A-Z]', '', str(raw or '').upper())
    if cleaned in {'M', 'MALE'}:
        return 'Male'
    if cleaned in {'F', 'FEMALE'}:
        return 'Female'
    if cleaned in {'X', 'OTHER', 'NONBINARY', 'UNSPECIFIED'}:
        return 'X'
    return ''


def _box_metrics(box) -> tuple[float, float, float, float] | None:
    if not box or len(box) < 4:
        return None
    xs = [pt[0] for pt in box]
    ys = [pt[1] for pt in box]
    return min(xs), min(ys), max(xs), max(ys)


def _find_associated_line(label_idx: int, label_line: dict, visual_lines: list[dict], field_key: str) -> dict | None:
    """Find the value line associated with a label using spatial box alignment or sequential fallback."""
    page = label_line.get('page', 1)
    label_box = _box_metrics(label_line.get('box'))

    if label_box is not None:
        lx1, ly1, lx2, ly2 = label_box
        l_height = max(12.0, ly2 - ly1)
        candidates = []
        for idx, cand in enumerate(visual_lines):
            if idx == label_idx or cand.get('page', 1) != page:
                continue
            cand_text = cand.get('text', '').strip()
            if not cand_text or _is_label_only(cand_text):
                continue
            cbox = _box_metrics(cand.get('box'))
            if cbox is None:
                continue
            cx1, cy1, cx2, cy2 = cbox

            # Same horizontal band to the right of label
            same_row = abs(cy1 - ly1) <= l_height * 0.9 and cx1 >= lx2 - 10
            # Below the label within column proximity
            below_col = (
                cy1 >= ly2 - 6
                and (cy1 - ly2) <= max(90.0, l_height * 4.0)
                and (min(cx2, lx2 + 120) - max(cx1, lx1 - 40)) > 0
            )
            if same_row or below_col:
                dist = (cy1 - ly1) + abs(cx1 - lx1) * 0.4
                if field_key in {'issue_date', 'expiry_date', 'date_of_birth'} and DATE_VALUE_REGEX.search(cand_text):
                    dist -= 25.0
                if field_key == 'sex' and _normalize_sex_value(cand_text):
                    dist -= 25.0
                candidates.append((dist, cand))

        if candidates:
            candidates.sort(key=lambda pair: pair[0])
            return candidates[0][1]

    # Sequential fallback when bounding boxes are unavailable
    for offset in (1, 2):
        if label_idx + offset < len(visual_lines):
            nxt = visual_lines[label_idx + offset]
            if nxt.get('page', 1) != page:
                break
            nxt_text = nxt.get('text', '').strip()
            if nxt_text and ':' not in nxt_text and not _is_label_only(nxt_text):
                return nxt
    return None


def _clean_extracted_value(field_key: str, raw_val: str) -> str:
    cleaned = re.sub(r'\s+', ' ', str(raw_val or '')).strip()
    if field_key == 'sex':
        return _normalize_sex_value(cleaned)
    if field_key in {'issue_date', 'expiry_date', 'date_of_birth'}:
        m = DATE_VALUE_REGEX.search(cleaned)
        if m:
            return m.group(1).strip()
    return cleaned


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
                val = _extract_value_from_line(text, pat, field_key)
                if val is None:
                    continue

                conf = ln.get('confidence')
                page = ln.get('page', 1)
                box = ln.get('box')

                if not val:
                    assoc = _find_associated_line(idx, ln, visual_lines, field_key)
                    if assoc is not None:
                        val = assoc.get('text', '').strip()
                        conf = assoc.get('confidence', conf)
                        box = assoc.get('box', box)

                cleaned_val = _clean_extracted_value(field_key, val) if val else ''
                if cleaned_val and not _is_label_only(cleaned_val):
                    extracted_map[field_key] = {
                        'value': cleaned_val,
                        'confidence': conf,
                        'source_page': page,
                        'bounding_box': box,
                    }
                    break

    # Standalone nationality demonym fallback ONLY from actual visual OCR lines (never inferred from issuing country)
    if 'nationality' not in extracted_map:
        for ln in visual_lines:
            token_upper = re.sub(r'[^A-Z\s]', ' ', ln.get('text', '').upper()).strip()
            if re.search(r'\b(REPUBLIC|GOVERNMENT|KINGDOM|COMMONWEALTH|FEDERATION)\s+OF\b', token_upper):
                continue
            for demonym in KNOWN_NATIONALITY_DEMONYMS:
                if re.search(rf'\b{re.escape(demonym)}\b', token_upper):
                    extracted_map['nationality'] = {
                        'value': demonym,
                        'confidence': ln.get('confidence'),
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('bbox') or ln.get('box'),
                    }
                    break
            if 'nationality' in extracted_map:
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
