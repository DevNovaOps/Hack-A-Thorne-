"""Multilingual structured document field extraction with identity data preservation."""

import re

from django.conf import settings

from apps.documents.models import DocumentType
from apps.ocr.models import FieldExtractionStatus

from .language import (
    detect_line_language,
    normalize_identity_value,
    translate_field_value,
    transliterate_text,
)
from .mrz import MRZ_COUNTRY_NATIONALITY_MAP, _looks_like_mrz_line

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
        ('nationality', 'Nationality'),
        ('sex', 'Sex'),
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
    'surname': [
        r'\bsurname\b',
        r'\blast\s*name\b',
        r'\bfamily\s*name\b',
        r'\bnom\s*de\s*famille\b',
        r'\bnom\b(?=\s*[:/])',
        r'\bapellidos?\b',
        r'\bfamilienname\b',
        r'\bnachname\b',
        r'(?:उपनाम|अटक|अंतिम\s*नाम)',
        r'(?:અટક)',
        r'(?:اللقب|اسم\s*العائلة)',
        r'(?:^|\s)姓(?=\s*[:：\s])',
        r'\bфамилия\b',
    ],
    'given_names': [
        r'\bgiven\s*names?\b',
        r'\bfirst\s*name\b',
        r'\bforenames?\b',
        r'\bpr[ée]noms?\b',
        r'\bvornamen?\b',
        r'(?:पहला\s*नाम)',
        r'(?:الاسم\s*الأول)',
        r'\bимя\b',
    ],
    'full_name': [
        r'\bfull\s*name\b',
        r'\bapplicant\s*name\b',
        r'\bholder\s*name\b',
        r'\bname\b',
        r'\bnom\s*complet\b',
        r'\bnombre\s*completo\b',
        r'\bvollst[äa]ndiger\s*name\b',
        r'(?:पूरा\s*नाम|नाम)',
        r'(?:પૂરું\s*નામ|સંપૂર્ણ\s*નામ|નામ)',
        r'(?:الاسم\s*الكامل|الاسم)',
        r'(?:姓名|氏名)',
        r'\b(?:фио|имя\s+фамилия|полное\s+имя)\b',
    ],
    'document_number': [
        r'\bpassport\s*(?:no\.?|number)\b',
        r'\bvisa\s*(?:no\.?|number)\b',
        r'\blicen[cs]e\s*(?:no\.?|number)\b',
        r'\bid\s*(?:no\.?|number)\b',
        r'\bdocument\s*(?:no\.?|number)\b',
        r'\bpermit\s*(?:no\.?|number)\b',
        r'\bnum[ée]ro\s*(?:du\s*document|de\s*passeport|de\s*carte)\b',
        r'\bn[úu]mero\s*(?:de\s*documento|de\s*pasaporte)\b',
        r'\b(?:passnummer|ausweisnummer|dokumentnummer)\b',
        r'(?:पहचान\s*संख्या|पासपोर्ट\s*संख्या|दस्तावेज\s*संख्या|संख्या)',
        r'(?:દસ્તાવેજ\s*નંબર|ઓળખ\s*નંબર|પાસપોર્ટ\s*નંબર|નંબર)',
        r'(?:رقم\s*الجواز|رقم\s*الهوية|الرقم\s*القومي|رقم\s*الوثيقة)',
        r'(?:护照号码|身份证号|证件号码|旅券番号)',
        r'\b(?:номер\s*паспорта|номер\s*документа)\b',
    ],
    'nationality': [
        r'\bnationalit[yée]\b',
        r'\bcitizenship\b',
        r'\bnacionalidad\b',
        r'\bstaatsangeh[öo]rigkeit\b',
        r'(?:राष्ट्रीयता)',
        r'(?:રાષ્ટ્રીયતા)',
        r'(?:الجنسية)',
        r'(?:国籍|國籍)',
        r'\bгражданство\b',
    ],
    'date_of_birth': [
        r'\bdate\s*of\s*birth\b',
        r'\bdateof\s*birth\b',
        r'\bbirth\s*date\b',
        r'\bdob\b',
        r'\bdate\s*de\s*naissance\b',
        r'\bfecha\s*de\s*nacimiento\b',
        r'\bgeburtsdatum\b',
        r'(?:जन्म\s*तिथि)',
        r'(?:જન્મ\s*તારીખ)',
        r'(?:تاريخ\s*الميلاد)',
        r'(?:出生日期|生年月日)',
        r'\bдата\s*рождения\b',
    ],
    'sex': [
        r'\bsex(?:e|o)?\b',
        r'\bgender\b',
        r'\bgeschlecht\b',
        r'(?:लिंग)',
        r'(?:જાતિ)',
        r'(?:الجنس|النوع)',
        r'(?:性别|性別)',
        r'\bпол\b',
    ],
    'issue_date': [
        r'\bdate\s*of\s*[il1]ss(?:ue)?\b',
        r'\bdateof\s*[il1]ss(?:ue)?\b',
        r'\b[il1]ssue\s*date\b',
        r'\bdate\s*[il1]ssued\b',
        r'\b[il1]ssued\s*on\b',
        r'\bdate\s*de\s*d[ée]livrance\b',
        r'\bdate\s*d[\'’]?[ée]mission\b',
        r'\bfecha\s*de\s*(?:expedici[óo]n|emisi[óo]n)\b',
        r'\bausstellungsdatum\b',
        r'(?:जारी\s*करने\s*की\s*तिथि|जारी\s*तिथि)',
        r'(?:જારી\s*તારીખ)',
        r'(?:تاريخ\s*الإصدار|تاريخ\s*الاصدار)',
        r'(?:签发日期|発行年月日)',
        r'\bдата\s*выдачи\b',
    ],
    'expiry_date': [
        r'\bdate\s*of\s*exp(?:iry|iration)?\b',
        r'\bdateof\s*exp(?:iry|iration)?\b',
        r'\bexpir(?:y|ation)\s*date\b',
        r'\bvalid\s*until\b',
        r'\bexpires?\b',
        r'\bdate\s*d[\'’]?expiration\b',
        r'\bfecha\s*de\s*(?:caducidad|vencimiento|expiraci[óo]n)\b',
        r'\bg[üu]ltig\s*bis\b',
        r'(?:समाप्ति\s*तिथि|वैधता\s*तिथि)',
        r'(?:અંતિમ\s*તારીખ|માન્યતા\s*તારીખ)',
        r'(?:تاريخ\s*الانتهاء|تاريخ\s*انتهاء\s*الصلاحية)',
        r'(?:有效期至|有効期間満了日)',
        r'\b(?:дата\s*окончания\s*срока\s*действия|действителен\s*до)\b',
    ],
    'issuing_country': [
        r'\bissuing\s*country\b',
        r'\bcountry\s*(?:of\s*issue|code)\b',
        r'\bpays\s*d[\'’]?[ée]mission\b',
        r'\bpa[íi]s\s*(?:emisor|de\s*expedici[óo]n)\b',
        r'\bausstellendes\s*land\b',
        r'(?:जारीकर्ता\s*देश)',
        r'(?:بلد\s*الإصدار|دولة\s*الإصدار)',
    ],
    'issuing_authority': [
        r'\bissuing\s*authority\b',
        r'\bauthority\b',
        r'\bissued\s*by\b',
        r'\bautorit[ée]\s*de\s*d[ée]livrance\b',
        r'\bautoridad\s*expedidora\b',
        r'\bausstellende\s*beh[öo]rde\b',
        r'(?:जारीकर्ता\s*प्राधिकरण)',
        r'(?:જારી\s*કરનાર\s*અધિકારી)',
        r'(?:جهة\s*الإصدار|السلطة\s*المصدرة)',
        r'(?:签发机关|発行官庁)',
        r'\b(?:орган\s*выдачи|кем\s*выдан)\b',
    ],
    'visa_category': [r'\bvisa\s*(?:type|category|class)\b', r'\bcategory\b', r'\bcat[ée]gorie\b'],
    'entries': [r'\b(?:number\s*of\s*)?entries\b', r'\bnombre\s*d[\'’]?entr[ée]es\b'],
    'address': [
        r'\baddress\b',
        r'\bresidence\b',
        r'\badresse\b',
        r'\bdirecci[óo]n\b',
        r'\bdomicilio\b',
        r'\banschrift\b',
        r'(?:पता)',
        r'(?:સરનામું)',
        r'(?:العنوان)',
        r'(?:住址|住所)',
        r'\bадрес\b',
    ],
    'vehicle_categories': [
        r'\bvehicle\s*(?:categories|class(?:es)?)\b',
        r'\bcategories\b',
        r'\bcat[ée]gories\b',
    ],
}

KNOWN_LABEL_ONLY_WORDS = {
    'sex', 'sexe', 'sexo', 'geschlecht', 'gender', 'surname', 'given name', 'given names',
    'name', 'full name', 'nom', 'nom complet', 'prenom', 'prenoms', 'nombre', 'nombre completo',
    'nationality', 'nationalite', 'nacionalidad', 'staatsangehorigkeit', 'citizenship',
    'date of birth', 'dateof birth', 'dob', 'date de naissance', 'fecha de nacimiento', 'geburtsdatum',
    'date of issue', 'dateof issue', 'date of iss', 'issue date', 'date issued', 'date de delivrance',
    'date of expiry', 'dateof expiry', 'expiry date', 'date d expiration', 'fecha de caducidad', 'gultig bis',
    'passport no', 'passport number', 'passnummer', 'country code', 'type', 'place of birth', 'place of issue', 'signature',
    'लिंग', 'જાતિ', 'الجنس', 'النوع', '性别', '性別', 'пол',
    'राष्ट्रीयता', 'રાષ્ટ્રીયતા', 'الجنسية', '国籍', 'гражданство',
}

KNOWN_NATIONALITY_DEMONYMS = set(MRZ_COUNTRY_NATIONALITY_MAP.values()) | {
    'FRANÇAISE', 'FRANÇAIS', 'ESPAÑOLA', 'ESPAÑOL', 'DEUTSCH', 'DEUTSCHE',
    'भारतीय', 'ભારતીય', 'مصري', 'مصرية', 'سعودي', 'إماراتي',
}

DATE_VALUE_REGEX = re.compile(
    r'(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}[./-]\d{1,2}[./-]\d{1,2}|\d{1,2}\s+[A-Z]{2,9}\s+\d{2,4}|[A-Z]{3,9}\s+\d{1,2}\s+\d{2,4})',
    re.IGNORECASE,
)

_NON_EN_SEX_MAP = {
    'पुरुष': 'Male',
    'महिला': 'Female',
    'પુરુષ': 'Male',
    'સ્ત્રી': 'Female',
    'ذكر': 'Male',
    'أنثى': 'Female',
    'انثى': 'Female',
    'masculin': 'Male',
    'féminin': 'Female',
    'feminin': 'Female',
    'hombre': 'Male',
    'mujer': 'Female',
    'männlich': 'Male',
    'mannlich': 'Male',
    'weiblich': 'Female',
    'муж': 'Male',
    'мужской': 'Male',
    'жен': 'Female',
    'женский': 'Female',
    '男': 'Male',
    '女': 'Female',
}


def _is_label_only(text: str) -> bool:
    norm = normalize_identity_value(text)
    if not norm:
        return True
    cleaned_latin = re.sub(r'[^a-z0-9\s]', ' ', norm.lower())
    cleaned_latin = re.sub(r'\s+', ' ', cleaned_latin).strip()
    if cleaned_latin in KNOWN_LABEL_ONLY_WORDS or norm.lower() in KNOWN_LABEL_ONLY_WORDS:
        return True
    for patterns in LABEL_PATTERNS.values():
        for pat in patterns:
            m = re.search(pat, norm, flags=re.IGNORECASE)
            if m and not re.sub(r'^[\s:：.\-/]+', '', norm[m.end():]).strip():
                return True
    return False


def _strip_secondary_bilingual_label(tail: str, field_key: str) -> str:
    """Strip slash-repeated bilingual sub-labels like '/Sex', '/Sexe', '/Nationalite'."""
    stripped = re.sub(r'^[\s:：.\-]+', '', tail).strip()
    if not stripped.startswith('/'):
        return stripped

    after_slash = stripped[1:].strip()
    for pat in LABEL_PATTERNS.get(field_key, []):
        m = re.match(pat, after_slash, flags=re.IGNORECASE)
        if m:
            remainder = re.sub(r'^[\s:：.\-/]+', '', after_slash[m.end():]).strip()
            return remainder

    tokens = after_slash.split()
    if tokens and tokens[0].lower() in {'sexe', 'nom', 'prenoms', 'nationalite', 'date', 'lieu', 'type'}:
        if len(tokens) == 1:
            return ''
        return ' '.join(tokens[1:])
    return after_slash


def _extract_value_from_line(text: str, pattern: str, field_key: str) -> str | None:
    norm_line = normalize_identity_value(text)
    match = re.search(pattern, norm_line, flags=re.IGNORECASE)
    if not match:
        return None
    tail = norm_line[match.end():].strip()
    tail = _strip_secondary_bilingual_label(tail, field_key)
    tail = re.sub(r'^[\s:：.\-]+', '', tail).strip()
    if tail and _is_label_only(tail):
        return ''
    return tail


def _normalize_sex_token(raw: str) -> tuple[str, str]:
    """Return (original_display_value, canonical_normalized_value) while preserving non-ASCII native labels."""
    cleaned = normalize_identity_value(raw)
    if not cleaned:
        return '', ''
    lowered = cleaned.lower()
    if lowered in _NON_EN_SEX_MAP:
        return cleaned, _NON_EN_SEX_MAP[lowered]

    latin_only = re.sub(r'[^A-Z]', '', cleaned.upper())
    if latin_only in {'M', 'MALE'}:
        return 'Male', 'Male'
    if latin_only in {'F', 'FEMALE'}:
        return 'Female', 'Female'
    if latin_only in {'X', 'OTHER', 'NONBINARY', 'UNSPECIFIED'}:
        return 'X', 'X'
    return '', ''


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
            cand_text = normalize_identity_value(cand.get('text', ''))
            if not cand_text or _is_label_only(cand_text):
                continue
            cbox = _box_metrics(cand.get('box'))
            if cbox is None:
                continue
            cx1, cy1, cx2, cy2 = cbox

            # Support both LTR (to the right) and RTL (to the left) same-row neighbors
            same_row_right = abs(cy1 - ly1) <= l_height * 0.9 and cx1 >= lx2 - 10
            same_row_left = abs(cy1 - ly1) <= l_height * 0.9 and cx2 <= lx1 + 10
            below_col = (
                cy1 >= ly2 - 6
                and (cy1 - ly2) <= max(90.0, l_height * 4.0)
                and (min(cx2, lx2 + 140) - max(cx1, lx1 - 140)) > 0
            )
            if same_row_right or same_row_left or below_col:
                horiz_dist = abs(cx1 - lx1) if below_col else min(abs(cx1 - lx2), abs(lx1 - cx2))
                dist = abs(cy1 - ly1) + horiz_dist * 0.4
                if field_key in {'issue_date', 'expiry_date', 'date_of_birth'} and DATE_VALUE_REGEX.search(cand_text):
                    dist -= 25.0
                if field_key == 'sex' and _normalize_sex_token(cand_text)[1]:
                    dist -= 25.0
                candidates.append((dist, cand))

        if candidates:
            candidates.sort(key=lambda pair: pair[0])
            return candidates[0][1]

    for offset in (1, 2):
        if label_idx + offset < len(visual_lines):
            nxt = visual_lines[label_idx + offset]
            if nxt.get('page', 1) != page:
                break
            nxt_text = normalize_identity_value(nxt.get('text', ''))
            if nxt_text and ':' not in nxt_text and '：' not in nxt_text and not _is_label_only(nxt_text):
                return nxt
    return None


def _clean_extracted_value(field_key: str, raw_val: str) -> tuple[str, str]:
    """Return (original_preserved_value, normalized_value) without destroying non-Latin scripts."""
    cleaned = normalize_identity_value(raw_val)
    if not cleaned:
        return '', ''
    if field_key == 'sex':
        return _normalize_sex_token(cleaned)
    if field_key in {'issue_date', 'expiry_date', 'date_of_birth'}:
        m = DATE_VALUE_REGEX.search(cleaned)
        if m:
            val = m.group(1).strip()
            return val, val
    return cleaned, cleaned


def extract_structured_fields(
    document_type: str,
    lines: list[dict],
    mrz_data: dict,
    default_language: str = 'unknown',
    translate: bool = False,
) -> list[dict]:
    """Extract document-type-specific structured fields while preserving original scripts & transliteration."""
    schema = FIELD_SCHEMAS.get(document_type, COMMON_SCHEMA)
    low_conf_threshold = float(getattr(settings, 'OCR_LOW_CONFIDENCE_THRESHOLD', 80.0))

    visual_lines = [ln for ln in lines if not _looks_like_mrz_line(ln.get('text', ''))]
    extracted_map: dict[str, dict] = {}

    for idx, ln in enumerate(visual_lines):
        raw_line_text = ln.get('text', '').strip()
        if not raw_line_text:
            continue

        for field_key, patterns in LABEL_PATTERNS.items():
            if field_key in extracted_map:
                continue
            for pat in patterns:
                val = _extract_value_from_line(raw_line_text, pat, field_key)
                if val is None:
                    continue

                conf = ln.get('confidence')
                page = ln.get('page', 1)
                box = ln.get('box')
                src_lang = detect_line_language(raw_line_text) or default_language

                if not val:
                    assoc = _find_associated_line(idx, ln, visual_lines, field_key)
                    if assoc is not None:
                        val = assoc.get('text', '').strip()
                        conf = assoc.get('confidence', conf)
                        box = assoc.get('box', box)
                        src_lang = detect_line_language(val) or src_lang

                orig_val, norm_val = _clean_extracted_value(field_key, val) if val else ('', '')
                if orig_val and not _is_label_only(orig_val):
                    extracted_map[field_key] = {
                        'value': orig_val,
                        'normalized_value': norm_val,
                        'source_language': src_lang or default_language,
                        'confidence': conf,
                        'source_page': page,
                        'bounding_box': box,
                    }
                    break

    # Standalone nationality demonym fallback strictly from visual OCR lines (never inferred from issuing country)
    if 'nationality' not in extracted_map:
        for ln in visual_lines:
            norm_ln = normalize_identity_value(ln.get('text', ''))
            token_upper = re.sub(r'[^\w\s]', ' ', norm_ln.upper()).strip()
            if re.search(r'\b(REPUBLIC|GOVERNMENT|KINGDOM|COMMONWEALTH|FEDERATION)\s+OF\b', token_upper):
                continue
            for demonym in KNOWN_NATIONALITY_DEMONYMS:
                if demonym.isascii():
                    matched = bool(re.search(rf'\b{re.escape(demonym)}\b', token_upper))
                else:
                    matched = demonym in norm_ln
                if matched:
                    extracted_map['nationality'] = {
                        'value': demonym,
                        'normalized_value': demonym,
                        'source_language': detect_line_language(norm_ln) or default_language,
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
            src_meta = extracted_map.get('surname') or extracted_map.get('given_names')
            extracted_map['full_name'] = {
                'value': combined,
                'normalized_value': normalize_identity_value(combined),
                'source_language': src_meta.get('source_language', default_language),
                'confidence': round(sum(confs) / len(confs), 2) if confs else None,
                'source_page': src_meta.get('source_page', 1),
                'bounding_box': src_meta.get('bounding_box'),
            }

    if mrz_data.get('detected'):
        mrz_lines = mrz_data.get('raw_lines') or []
        if len(mrz_lines) >= 1:
            extracted_map['mrz_line_1'] = {
                'value': mrz_lines[0],
                'normalized_value': mrz_lines[0],
                'source_language': 'en',
                'confidence': mrz_data.get('confidence'),
                'source_page': mrz_data.get('page', 1),
                'bounding_box': None,
            }
        if len(mrz_lines) >= 2:
            extracted_map['mrz_line_2'] = {
                'value': mrz_lines[1],
                'normalized_value': mrz_lines[1],
                'source_language': 'en',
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
                    'normalized_value': '',
                    'transliterated_value': '',
                    'translated_value': '',
                    'source_language': default_language,
                    'confidence': None,
                    'source_page': 1,
                    'bounding_box': None,
                    'extraction_status': FieldExtractionStatus.NOT_DETECTED,
                }
            )
            continue

        orig_val = hit['value']
        norm_val = hit.get('normalized_value') or normalize_identity_value(orig_val)
        src_lang = hit.get('source_language') or default_language
        translit = transliterate_text(orig_val) if field_name not in {'mrz_line_1', 'mrz_line_2'} else ''
        translated = translate_field_value(field_name, orig_val, src_lang) if translate else ''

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
                'extracted_value': orig_val,
                'normalized_value': norm_val,
                'transliterated_value': translit,
                'translated_value': translated,
                'source_language': src_lang,
                'confidence': conf,
                'source_page': hit.get('source_page', 1),
                'bounding_box': hit.get('bounding_box'),
                'extraction_status': status,
            }
        )

    return results
