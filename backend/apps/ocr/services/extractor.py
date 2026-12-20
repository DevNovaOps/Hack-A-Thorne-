"""Document-specific multilingual field extraction with Aadhaar privacy masking & confidence separation."""

import difflib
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
        ('place_of_birth', 'Place of Birth'),
        ('sex', 'Sex'),
        ('issue_date', 'Date of Issue'),
        ('expiry_date', 'Expiry Date'),
        ('issuing_country', 'Issuing Country'),
        ('mrz_line_1', 'MRZ Line 1'),
        ('mrz_line_2', 'MRZ Line 2'),
    ],
    DocumentType.AADHAAR: [
        ('full_name', 'Full Name'),
        ('date_of_birth', 'Date of Birth'),
        ('gender', 'Gender'),
        ('address', 'Address'),
        ('document_number', 'Aadhaar Number (Masked)'),
        ('document_type_label', 'Document Type'),
    ],
    DocumentType.VISA: [
        ('document_number', 'Visa Number'),
        ('full_name', 'Applicant Name'),
        ('visa_category', 'Visa Category'),
        ('issue_date', 'Issue Date'),
        ('expiry_date', 'Expiry Date'),
        ('entries', 'Number of Entries'),
        ('stay_duration', 'Stay Duration'),
        ('issuing_country', 'Issuing Country'),
    ],
    DocumentType.NATIONAL_ID: [
        ('document_number', 'ID Number'),
        ('full_name', 'Full Name'),
        ('date_of_birth', 'Date of Birth'),
        ('nationality', 'Nationality'),
        ('sex', 'Gender'),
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
        ('address', 'Address'),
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
        r'\bgiv\s*en\s*na(?:m|rn)es?(?:\s*\(\s*s\s*\))?\b',
        r'\bgiven\s*name\s*/\s*pr[ée]noms?\b',
        r'\bfirst\s*name\b',
        r'\bforenames?\b',
        r'\bpr[ée]noms?\b',
        r'\bvornamen?\b',
        r'(?:दिया\s*गया\s*नाम|पहला\s*नाम)',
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
        r'\bd\.?l\.?\s*(?:no\.?|number)\b',
        r'\blic\.?\s*(?:no\.?|number)\b',
        r'\breg(?:istration)?\.?\s*(?:no\.?|number)\b',
        r'\bcard\s*(?:no\.?|number)\b',
        r'\bepic\s*(?:no\.?|number)\b',
        r'\bauthorization\s*(?:no\.?|number)\b',
        r'\bserial\s*(?:no\.?|number)\b',
        r'\bid\s*(?:no\.?|number)\b',
        r'\baadhaar\s*(?:no\.?|number)\b',
        r'\bdocument\s*(?:no\.?|number)\b',
        r'\bpermit\s*(?:no\.?|number)\b',
        r'\bnum[ée]ro\s*(?:du\s*document|de\s*passeport|de\s*carte)\b',
        r'\bn[úu]mero\s*(?:de\s*documento|de\s*pasaporte)\b',
        r'\b(?:passnummer|ausweisnummer|dokumentnummer)\b',
        r'(?:आधार\s*(?:संख्या|नंबर)|पहचान\s*संख्या|पासपोर्ट\s*संख्या|दस्तावेज\s*संख्या|संख्या)',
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
        r'\byear\s*of\s*birth\b',
        r'\b(?:dob|d0b|d\.o\.b\.?|yob)\b',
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
        r'\bd\.?o\.?i\.?\b',
        r'\bdate\s*of\s*reg(?:istration)?\b',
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
        r'\bdate\s*of\s*exp(?:iry|ry|iration)?\b',
        r'\bdateof\s*exp(?:iry|iration)?\b',
        r'\bexpir(?:y|ation)\s*date\b',
        r'\bvalid\s*(?:until|till|thru|through|up\s*to|upto|to)\b',
        r'\bvalidity\b',
        r'\bd\.?o\.?e\.?\b',
        r'\bexpires?\b',
        r'\bdate\s*d[\'’]?expiration\b',
        r'\bof\s*expir(?:y|ation)\b',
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
        r'\bcode\s*/\s*code\b',
        r'\bpays\s*d[\'’]?[ée]mission\b',
        r'\bpa[íi]s\s*(?:emisor|de\s*expedici[óo]n)\b',
        r'\bausstellendes\s*land\b',
        r'(?:जारीकर्ता\s*देश)',
        r'(?:بلد\s*الإصدار|دولة\s*الإصدار)',
    ],
    'place_of_birth': [
        r'\bplace\s*of\s*birth\b',
        r'\bbirth\s*place\b',
        r'\blieu\s*de\s*naissance\b',
        r'\blugar\s*de\s*nacimiento\b',
        r'\bgeburtsort\b',
        r'(?:जन्म\s*स्थान)',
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
    'stay_duration': [
        r'\bduration\s*of\s*stay\b',
        r'\bstay\s*duration\b',
        r'\bperiod\s*of\s*stay\b',
        r'\blength\s*of\s*stay\b',
        r'\bmax(?:imum)?\s*stay\b',
        r'\bauthorized\s*stay\b',
        r'\bauthorised\s*stay\b',
        r'\bvalidity\s*of\s*stay\b',
        r'\bdur[ée]e\s*d[eu]\s*s[ée]jour\b',
        r'\bduraci[óo]n\s*de\s*(?:la\s*)?estancia\b',
        r'\baufenthaltsdauer\b',
        r'(?:प्रवास\s*की\s*अवधि|ठहरने\s*की\s*अवधि)',
        r'(?:રોકાણનો\s*સમયગાળો)',
        r'(?:مدة\s*الإقامة)',
        r'(?:停留期限|停留期|滞在期間)',
        r'\bсрок\s*пребывания\b',
    ],
    'address': [
        r'\baddress\b',
        r'\badd(?:r)?\.?(?=\s*[:：])',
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
        r'\bclass(?:es)?\s*of\s*vehicles?\b',
        r'\bcov\b',
        r'\bcategories\b',
        r'\bcat[ée]gories\b',
    ],
}

KNOWN_LABEL_ONLY_WORDS = {
    'sex', 'sexe', 'sexo', 'geschlecht', 'gender', 'surname', 'given name', 'given names',
    'name', 'full name', 'nom', 'nom complet', 'prenom', 'prenoms', 'nombre', 'nombre completo',
    'nationality', 'nationalite', 'nacionalidad', 'staatsangehorigkeit', 'citizenship',
    'date of birth', 'dateof birth', 'dob', 'd0b', 'year of birth', 'yob', 'date de naissance',
    'fecha de nacimiento', 'geburtsdatum', 'date of issue', 'dateof issue', 'date of iss',
    'issue date', 'date issued', 'date de delivrance', 'date of expiry', 'dateof expiry',
    'expiry date', 'date d expiration', 'fecha de caducidad', 'gultig bis',
    'passport no', 'passport number', 'pesspon no', 'passnummer', 'aadhaar no', 'aadhaar number',
    'country code', 'type', 'place of birth', 'place of issue', 'signature', 'address',
    'visa', 'passport', 'aadhaar', 'driving licence', 'driving license', 'permit',
    'no of entries', 'number of entries', 'place of expiry', 'visa type',
    'duration of stay', 'stay duration', 'period of stay', 'length of stay',
    'max stay', 'maximum stay', 'authorized stay', 'authorised stay',
    'doi', 'doe', 'cov', 'valid till', 'dl no', 'add', 'bg',
    'लिंग', 'જાતિ', 'الجنس', 'النوع', '性别', '性別', 'пол',
    'राष्ट्रीयता', 'રાષ્ટ્રીયતા', 'الجنسية', '国籍', 'гражданство', 'पता', 'नाम', 'पूरा नाम', 'जन्म तिथि',
}

KNOWN_NATIONALITY_DEMONYMS = set(MRZ_COUNTRY_NATIONALITY_MAP.values()) | {
    'FRANÇAISE', 'FRANÇAIS', 'ESPAÑOLA', 'ESPAÑOL', 'DEUTSCH', 'DEUTSCHE',
    'भारतीय', 'ભારતીય', 'مصري', 'مصرية', 'سعودي', 'إماراتي',
}

DATE_VALUE_REGEX = re.compile(
    r'(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}[./-]\d{1,2}[./-]\d{1,2}|\d{1,2}\s+[A-Z]{2,9}\s+\d{2,4}|[A-Z]{3,9}\s+\d{1,2}\s+\d{2,4}|(?:19|20)\d{2})',
    re.IGNORECASE,
)

STAY_DURATION_VALUE_REGEX = re.compile(
    r'\b((?:UP\s+TO\s+|MAX(?:IMUM)?\s+)?\d{1,3}\s*(?:DAYS?|MONTHS?|YEARS?|WEEKS?))\b',
    re.IGNORECASE,
)

_AADHAAR_12_RE = re.compile(r'(?<!\d)((?:(?:\d{4}|[X*]{4})[\s\-]?){2}(\d{4}))(?!\d)')
_VID_16_RE = re.compile(r'\bVID\s*[:：]?\s*\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b', re.IGNORECASE)

_AADHAAR_HEADER_NOISE_RE = re.compile(
    r'(?:GOVERNMENT\s*OF\s*INDIA|UNIQUE\s*IDENTIFICATION|UIDAI|MERA\s*AADHAAR|MERI\s*PEHCHAN|AADHAAR|'
    r'भारत\s*सरकार|मेरा\s*आधार|अपनी\s*पहचान|मेरी\s*पहचान|भारतीय\s*विशिष्ट|Download\s*Date|Issue\s*Date|To\b)',
    re.IGNORECASE,
)
_AADHAAR_GENDER_STANDALONE_RE = re.compile(
    r'^(?:पुरुष\s*[/|]?\s*MALE|महिला\s*[/|]?\s*FEMALE|MALE|FEMALE|TRANSGENDER|पुरुष|महिला)$',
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


def mask_aadhaar_number(raw: str) -> str:
    """Mask 12-digit Aadhaar numbers as XXXX XXXX <last4>, preserving privacy."""
    cleaned = normalize_identity_value(raw)
    m = _AADHAAR_12_RE.search(cleaned)
    if m:
        return f'XXXX XXXX {m.group(2)}'
    digits = re.sub(r'\D', '', cleaned)
    if len(digits) == 12:
        return f'XXXX XXXX {digits[-4:]}'
    return cleaned


def mask_sensitive_text_for_aadhaar(text: str) -> str:
    """Mask any 12-digit Aadhaar numbers (excluding 16-digit VIDs) in raw text or logs."""
    if not text:
        return ''
    vid_placeholders: list[str] = []

    def _hold_vid(m):
        vid_placeholders.append(m.group(0))
        return f'__VID_HOLD_{len(vid_placeholders) - 1}__'

    held = _VID_16_RE.sub(_hold_vid, text)
    masked = _AADHAAR_12_RE.sub(lambda m: f'XXXX XXXX {m.group(2)}', held)
    for idx, vid in enumerate(vid_placeholders):
        masked = masked.replace(f'__VID_HOLD_{idx}__', vid)
    return masked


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
            if m and not re.sub(r'^[\s:：.\-/|]+', '', norm[m.end():]).strip():
                return True
    return False


def _strip_secondary_bilingual_label(tail: str, field_key: str) -> str:
    """Strip slash-repeated bilingual sub-labels like '/Sex', '/Sexe', '/ DOB', '/Nationalite'."""
    stripped = re.sub(r'^[\s:：.\-]+', '', tail).strip()
    if not stripped.startswith('/'):
        return stripped

    after_slash = stripped[1:].strip()
    # Map 'gender' schema key to 'sex' patterns for slash-stripped bilingual labels
    pattern_key = 'sex' if field_key == 'gender' else field_key
    for pat in LABEL_PATTERNS.get(pattern_key, []):
        m = re.match(pat, after_slash, flags=re.IGNORECASE)
        if m:
            remainder = re.sub(r'^[\s:：.\-/]+', '', after_slash[m.end():]).strip()
            return remainder

    tokens = after_slash.split()
    if tokens and tokens[0].lower() in {'sexe', 'nom', 'prenoms', 'nationalite', 'date', 'lieu', 'type', 'dob', 'd0b', 'gender'}:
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
    # Strip optional plural parentheticals like '(s)' / '(S)' left behind after matching 'Given Name'
    tail = re.sub(r'^\(\s*s\s*\)\s*', '', tail, flags=re.IGNORECASE).strip()
    tail = _strip_secondary_bilingual_label(tail, field_key)
    tail = re.sub(r'^[\s:：.\-]+', '', tail).strip()
    # Re-strip '(s)' in case it appeared after a bilingual slash label
    tail = re.sub(r'^\(\s*s\s*\)\s*$', '', tail, flags=re.IGNORECASE).strip()
    if tail and _is_label_only(tail):
        return ''
    return tail


def _normalize_sex_token(raw: str) -> tuple[str, str]:
    """Return (original_display_value, canonical_normalized_value) while preserving native labels."""
    cleaned = normalize_identity_value(raw)
    if not cleaned:
        return '', ''
    # Handle bilingual Aadhaar slash forms like 'पुरुष / MALE' or 'महिला / FEMALE'
    if '/' in cleaned or '|' in cleaned:
        parts = [p.strip() for p in re.split(r'[/|]', cleaned) if p.strip()]
        canonical = ''
        for part in parts:
            _, c = _normalize_sex_token(part)
            if c:
                canonical = c
                break
        if canonical:
            return cleaned, canonical

    lowered = cleaned.lower()
    if lowered in _NON_EN_SEX_MAP:
        return cleaned, _NON_EN_SEX_MAP[lowered]

    latin_only = re.sub(r'[^A-Z]', '', cleaned.upper())
    if latin_only in {'M', 'MALE'}:
        return ('Male' if latin_only == 'M' else cleaned), 'Male'
    if latin_only in {'F', 'FEMALE'}:
        return ('Female' if latin_only == 'F' else cleaned), 'Female'
    if latin_only in {'T', 'TRANSGENDER'}:
        return cleaned, 'Transgender'
    if latin_only in {'X', 'OTHER', 'NONBINARY', 'UNSPECIFIED'}:
        return 'X', 'X'
    return '', ''


FUZZY_LABEL_PHRASES = {
    'surname': ('surname', 'last name', 'family name'),
    'given_names': ('given names', 'given name', 'first name', 'forenames'),
    'full_name': ('full name', 'applicant name', 'holder name'),
    'document_number': ('passport no', 'passport number', 'visa no', 'visa number', 'licence no', 'license no', 'document no', 'document number'),
    'nationality': ('nationality', 'citizenship', 'nationalite', 'nacionalidad'),
    'date_of_birth': ('date of birth', 'birth date'),
    'place_of_birth': ('place of birth', 'birth place'),
    'sex': ('sex', 'gender'),
    'issue_date': ('date of issue', 'issue date', 'date issued'),
    'expiry_date': ('date of expiry', 'expiry date', 'expiration date', 'date of expiration'),
    'issuing_country': ('issuing country', 'country code', 'country of issue'),
    'issuing_authority': ('issuing authority', 'authority'),
    'vehicle_categories': ('vehicle categories', 'vehicle class'),
}


def _fold_ocr_latin(text: str) -> str:
    s = str(text or '').lower()
    s = s.replace('rn', 'm').replace('vv', 'w').replace('0', 'o').replace('1', 'i')
    s = re.sub(r'[^a-z\s]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def _fuzzy_match_label(line_text: str, field_key: str) -> str | None:
    """Match common OCR-typoed field labels (e.g. 'Surmame', 'Dale of Exsiry', 'Cemudality') universally."""
    phrases = FUZZY_LABEL_PHRASES.get(field_key)
    if not phrases:
        return None
    norm = normalize_identity_value(line_text)
    if not norm:
        return None
    # Inspect slash-delimited bilingual segments individually (e.g. 'q / Surmame', 'err of fef / Dale of Exsiry')
    segments = [seg.strip() for seg in re.split(r'[/|]', norm) if seg.strip()]
    for seg_idx, seg in enumerate(segments):
        folded = _fold_ocr_latin(seg)
        if not folded or len(folded) < 3 or len(folded) > 36:
            continue
        for target in phrases:
            if abs(len(folded) - len(target)) > max(3, len(target) // 2):
                continue
            ratio = difflib.SequenceMatcher(None, folded, target).ratio()
            if ratio >= 0.78:
                # If an inline value follows on the next slash segment? No, usually next line or colon tail.
                colon_split = re.split(r'[:：]', seg, maxsplit=1)
                if len(colon_split) == 2 and colon_split[1].strip():
                    return colon_split[1].strip()
                if seg_idx + 1 < len(segments) and not _is_label_only(segments[seg_idx + 1]):
                    # Guard against bilingual second label: only accept if segment looks like a value (e.g. date/digits)
                    nxt_seg = segments[seg_idx + 1]
                    if re.search(r'\d', nxt_seg):
                        return nxt_seg
                return ''
    return None


def _box_metrics(box) -> tuple[float, float, float, float] | None:
    if not box or len(box) < 4:
        return None
    xs = [pt[0] for pt in box]
    ys = [pt[1] for pt in box]
    return min(xs), min(ys), max(xs), max(ys)


def _find_associated_line(label_idx: int, label_line: dict, visual_lines: list[dict], field_key: str) -> dict | None:
    """Find the value line associated with a label using polygon-aware spatial matching and field-type filtering."""
    page = label_line.get('page', 1)
    label_box = _box_metrics(label_line.get('box'))

    if label_box is not None:
        lx1, ly1, lx2, ly2 = label_box
        l_height = max(12.0, ly2 - ly1)
        l_raw = label_line.get('box')
        # Estimate left-edge Y midpoint for angled/tilted document photos
        l_left_y = (float(l_raw[0][1]) + float(l_raw[3][1])) / 2.0 if (l_raw and len(l_raw) >= 4) else (ly1 + ly2) / 2.0
        l_right_y = (float(l_raw[1][1]) + float(l_raw[2][1])) / 2.0 if (l_raw and len(l_raw) >= 4) else (ly1 + ly2) / 2.0
        candidates = []
        for idx, cand in enumerate(visual_lines):
            if idx == label_idx or cand.get('page', 1) != page:
                continue
            cand_text = normalize_identity_value(cand.get('text', ''))
            if not cand_text or _is_label_only(cand_text):
                continue
            # Filter out candidates incompatible with the target field type BEFORE picking closest neighbor
            if field_key in {'issue_date', 'expiry_date', 'date_of_birth'} and not DATE_VALUE_REGEX.search(cand_text):
                continue
            if field_key in {'sex', 'gender'} and not _normalize_sex_token(cand_text)[1]:
                continue
            if field_key in {'document_number'} and (not re.search(r'\d', cand_text) or DATE_VALUE_REGEX.fullmatch(cand_text.strip())):
                continue
            if field_key in {'place_of_birth'} and (DATE_VALUE_REGEX.search(cand_text) or re.search(r'\d', cand_text)):
                continue
            if field_key in {'full_name', 'surname', 'given_names', 'nationality'} and not _is_valid_field_value(field_key, cand_text):
                continue
            if field_key == 'issuing_country' and not re.match(r'^[A-Z]{2,20}$', cand_text.upper().strip()):
                continue
            if field_key == 'stay_duration' and not (STAY_DURATION_VALUE_REGEX.search(cand_text) or re.fullmatch(r'\d{1,3}', cand_text.strip())):
                continue

            cbox = _box_metrics(cand.get('box'))
            if cbox is None:
                continue
            cx1, cy1, cx2, cy2 = cbox
            c_raw = cand.get('box')
            c_left_y = (float(c_raw[0][1]) + float(c_raw[3][1])) / 2.0 if (c_raw and len(c_raw) >= 4) else (cy1 + cy2) / 2.0

            cy_mid = (cy1 + cy2) / 2.0
            ly_mid = (ly1 + ly2) / 2.0
            same_row_right = abs(cy1 - l_right_y) <= max(20.0, l_height * 0.75) and cx1 >= lx2 - 10 and (cx1 - lx2) <= 220
            same_row_left = abs(cy1 - l_left_y) <= max(20.0, l_height * 0.75) and cx2 <= lx1 + 10 and (lx1 - cx2) <= 220
            below_col = (
                (c_left_y > l_left_y + 8.0 or cy_mid > ly_mid + 6.0)
                and (cy1 - ly2) <= max(95.0, l_height * 4.2)
                and (min(cx2, lx2 + 80) - max(cx1, lx1 - 80)) > 0
                and abs(cx1 - lx1) <= max(110.0, (lx2 - lx1) * 0.9)
            )
            if below_col or same_row_right or same_row_left:
                horiz_dist = abs(cx1 - lx1) if below_col else min(abs(cx1 - lx2), abs(lx1 - cx2))
                vert_dist = abs(c_left_y - l_left_y) if below_col else abs(cy1 - ly1)
                dist = vert_dist + horiz_dist * (0.65 if below_col else 0.9)
                # Prefer column-aligned values directly below a tilted label over neighbor-column text
                if below_col and abs(cx1 - lx1) <= 45:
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
                if field_key in {'issue_date', 'expiry_date', 'date_of_birth'} and not DATE_VALUE_REGEX.search(nxt_text):
                    continue
                if field_key in {'sex', 'gender'} and not _normalize_sex_token(nxt_text)[1]:
                    continue
                if field_key in {'full_name', 'surname', 'given_names'} and not _is_valid_field_value(field_key, nxt_text):
                    continue
                return nxt
    return None


def _is_valid_field_value(field_key: str, val: str) -> bool:
    if not val or _is_label_only(val):
        return False
    upper = val.upper().strip()
    if field_key in {'full_name', 'surname', 'given_names'}:
        if upper in {'VISA', 'PASSPORT', 'AADHAAR', 'TOURIST', 'MULTIPLE', 'SINGLE', 'REPUBLIC OF INDIA', 'PQ'}:
            return False
        if re.search(r'\d', val):
            return False
        if not re.search(r'[A-Za-z\u00C0-\u024F\u0900-\u097F\u0A80-\u0AFF\u0600-\u06FF\u0400-\u04FF\u4E00-\u9FFF\u3040-\u30FF]{3,}', val):
            return False
    if field_key == 'document_number':
        # Document numbers must contain at least one digit, not be a calendar date, and not be an OCR label fragment
        if not re.search(r'\d', val):
            return False
        if re.fullmatch(r'\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}[./-]\d{1,2}[./-]\d{1,2}', val.strip()):
            return False
        if re.search(r'\b(?:no|number|pesspon|passport)\b', val, re.IGNORECASE):
            return False
    if field_key == 'place_of_birth':
        if DATE_VALUE_REGEX.fullmatch(val.strip()) or re.search(r'\b\d{2}[./-]\d{2}[./-]\d{4}\b', val):
            return False
    if field_key in {'issue_date', 'expiry_date', 'date_of_birth'}:
        # Reject placeholder templates like '(MY/MY/YYYY)' or '(DD/MM/YYYY)' — require at least 4 digits
        if not DATE_VALUE_REGEX.search(val) or len(re.findall(r'\d', val)) < 4:
            return False
    if field_key == 'stay_duration':
        # Accept explicit duration phrases (e.g. '90 DAYS', '6 MONTHS', 'UP TO 30 DAYS') or bare day counts 1-365
        if DATE_VALUE_REGEX.fullmatch(val.strip()) and not STAY_DURATION_VALUE_REGEX.search(val):
            return False
        if STAY_DURATION_VALUE_REGEX.search(val):
            return True
        if re.fullmatch(r'\d{1,3}', val.strip()) and 1 <= int(val.strip()) <= 365:
            return True
        return False
    return True


def _clean_extracted_value(field_key: str, raw_val: str) -> tuple[str, str]:
    """Return (original_preserved_value, normalized_value) without destroying non-Latin scripts."""
    cleaned = normalize_identity_value(raw_val)
    if not cleaned:
        return '', ''
    if field_key in {'sex', 'gender'}:
        return _normalize_sex_token(cleaned)
    if field_key in {'issue_date', 'expiry_date', 'date_of_birth'}:
        m = DATE_VALUE_REGEX.search(cleaned)
        if m:
            val = m.group(1).strip()
            return val, val
        return '', ''
    if field_key == 'stay_duration':
        m = STAY_DURATION_VALUE_REGEX.search(cleaned)
        if m:
            val = re.sub(r'\s+', ' ', m.group(1)).strip()
            return val, val.upper()
        if re.fullmatch(r'\d{1,3}', cleaned.strip()) and 1 <= int(cleaned.strip()) <= 365:
            num = cleaned.strip()
            return num, f'{num} DAYS'
        return '', ''
    return cleaned, cleaned


def _extract_aadhaar_specifics(
    visual_lines: list[dict],
    extracted_map: dict[str, dict],
    default_language: str,
) -> None:
    """Apply Aadhaar-specific label-less name, gender, number masking, and address extraction."""
    # 1. Contextual Aadhaar Name above DOB / Gender when explicit 'Name:' label was absent
    if 'full_name' not in extracted_map:
        dob_idx = next(
            (
                i for i, ln in enumerate(visual_lines)
                if re.search(r'\b(?:DOB|D0B|YEAR OF BIRTH|YOB)\b|जन्म\s*तिथि', ln.get('text', ''), re.IGNORECASE)
            ),
            None,
        )
        search_end = dob_idx if dob_idx is not None else len(visual_lines)
        start_idx = max(0, search_end - 5)
        hindi_candidate = None
        english_candidate = None

        for i in range(start_idx, search_end):
            ln = visual_lines[i]
            txt = normalize_identity_value(ln.get('text', ''))
            if not txt or _is_label_only(txt) or _AADHAAR_HEADER_NOISE_RE.search(txt):
                continue
            if DATE_VALUE_REGEX.search(txt) or _AADHAAR_12_RE.search(txt):
                continue
            if re.match(r'^(?:S/O|D/O|W/O|C/O)\b', txt, re.IGNORECASE):
                continue
            has_dev = bool(re.search(r'[\u0900-\u097F]', txt))
            has_lat = bool(re.search(r'[A-Za-z]{2,}', txt))
            if has_dev and len(re.findall(r'[\u0900-\u097F]', txt)) >= 3:
                hindi_candidate = ln
            elif has_lat and len(re.findall(r'[A-Za-z]{2,}', txt)) >= 2:
                english_candidate = ln

        if hindi_candidate and english_candidate:
            hi_txt = normalize_identity_value(hindi_candidate.get('text', ''))
            en_txt = normalize_identity_value(english_candidate.get('text', ''))
            confs = [c for c in (hindi_candidate.get('confidence'), english_candidate.get('confidence')) if c is not None]
            ocr_c = round(sum(confs) / len(confs), 2) if confs else None
            extracted_map['full_name'] = {
                'value': hi_txt,
                'normalized_value': en_txt,
                'source_language': 'hi',
                'confidence': ocr_c,
                'field_confidence': round(ocr_c * 0.92, 2) if ocr_c is not None else None,
                'source_page': hindi_candidate.get('page', 1),
                'bounding_box': hindi_candidate.get('box'),
            }
        elif hindi_candidate or english_candidate:
            cand = hindi_candidate or english_candidate
            c_txt = normalize_identity_value(cand.get('text', ''))
            ocr_c = cand.get('confidence')
            extracted_map['full_name'] = {
                'value': c_txt,
                'normalized_value': c_txt,
                'source_language': detect_line_language(c_txt) or default_language,
                'confidence': ocr_c,
                'field_confidence': round(float(ocr_c) * 0.90, 2) if ocr_c is not None else None,
                'source_page': cand.get('page', 1),
                'bounding_box': cand.get('box'),
            }

    # 2. Standalone / bilingual Aadhaar Gender line ('पुरुष / MALE', 'MALE', 'FEMALE', 'महिला')
    if 'gender' not in extracted_map:
        for ln in visual_lines:
            txt = normalize_identity_value(ln.get('text', ''))
            if not txt:
                continue
            if _AADHAAR_GENDER_STANDALONE_RE.match(txt) or (
                '/' in txt and any(tok in txt.upper() for tok in ('MALE', 'FEMALE', 'पुरुष', 'महिला'))
            ):
                orig_g, norm_g = _normalize_sex_token(txt)
                if orig_g and norm_g:
                    ocr_c = ln.get('confidence')
                    extracted_map['gender'] = {
                        'value': orig_g,
                        'normalized_value': norm_g,
                        'source_language': detect_line_language(txt) or default_language,
                        'confidence': ocr_c,
                        'field_confidence': round(float(ocr_c) * 0.95, 2) if ocr_c is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('box'),
                    }
                    break

    # 3. Masked Aadhaar Number (exclude 16-digit VID)
    if 'document_number' not in extracted_map:
        for ln in visual_lines:
            txt = normalize_identity_value(ln.get('text', ''))
            if _VID_16_RE.search(txt):
                continue
            m = _AADHAAR_12_RE.search(txt)
            if m:
                masked = f'XXXX XXXX {m.group(2)}'
                ocr_c = ln.get('confidence')
                extracted_map['document_number'] = {
                    'value': masked,
                    'normalized_value': masked,
                    'source_language': 'en',
                    'confidence': ocr_c,
                    'field_confidence': round(float(ocr_c) * 0.95, 2) if ocr_c is not None else None,
                    'source_page': ln.get('page', 1),
                    'bounding_box': ln.get('box'),
                }
                break
    else:
        # Always enforce masking even when matched via explicit Aadhaar No label
        masked = mask_aadhaar_number(extracted_map['document_number']['value'])
        extracted_map['document_number']['value'] = masked
        extracted_map['document_number']['normalized_value'] = masked

    # 4. Document Type indicator for Aadhaar schema
    extracted_map['document_type_label'] = {
        'value': 'Aadhaar Card',
        'normalized_value': 'AADHAAR',
        'source_language': 'en',
        'confidence': extracted_map.get('document_number', {}).get('confidence') or (
            round(sum(ln['confidence'] for ln in visual_lines) / len(visual_lines), 2) if visual_lines else None
        ),
        'field_confidence': 95.0 if ('document_number' in extracted_map or 'full_name' in extracted_map) else 75.0,
        'source_page': 1,
        'bounding_box': None,
    }


def extract_structured_fields(
    document_type: str,
    lines: list[dict],
    mrz_data: dict,
    default_language: str = 'unknown',
    translate: bool = False,
) -> list[dict]:
    """Extract document-type-specific structured fields while preserving original scripts & masking sensitive IDs."""
    schema = FIELD_SCHEMAS.get(document_type, COMMON_SCHEMA)
    schema_keys = {k for k, _ in schema}
    low_conf_threshold = float(getattr(settings, 'OCR_LOW_CONFIDENCE_THRESHOLD', 80.0))

    visual_lines = [ln for ln in lines if not _looks_like_mrz_line(ln.get('text', ''))]
    extracted_map: dict[str, dict] = {}

    for idx, ln in enumerate(visual_lines):
        raw_line_text = ln.get('text', '').strip()
        if not raw_line_text:
            continue

        for field_key, patterns in LABEL_PATTERNS.items():
            # Map 'sex' pattern hits cleanly to 'gender' when active schema uses 'gender' (e.g., AADHAAR)
            target_key = 'gender' if (field_key == 'sex' and 'gender' in schema_keys and 'sex' not in schema_keys) else field_key
            if target_key in extracted_map:
                continue
            for pat in patterns:
                val = _extract_value_from_line(raw_line_text, pat, target_key)
                if val is not None:
                    break
            else:
                val = _fuzzy_match_label(raw_line_text, target_key)
            if val is not None:
                conf = ln.get('confidence')
                page = ln.get('page', 1)
                box = ln.get('box')
                src_lang = detect_line_language(raw_line_text) or default_language

                # Guard against short punctuation/label residue (e.g. '(s)') blocking spatial lookup
                if val and not _is_valid_field_value(target_key, val) and len(re.sub(r'[^A-Za-z0-9]', '', val)) <= 2:
                    val = ''

                if not val:
                    assoc = _find_associated_line(idx, ln, visual_lines, target_key)
                    if assoc is not None:
                        val = assoc.get('text', '').strip()
                        conf = assoc.get('confidence', conf)
                        box = assoc.get('box', box)
                        src_lang = detect_line_language(val) or src_lang

                # If address continues onto subsequent lines up to PIN code (skipping short signature noise)
                if target_key == 'address' and val and not re.search(r'\b\d{6}\b', val):
                    extra_parts = [val]
                    for offset in (1, 2, 3):
                        if idx + offset < len(visual_lines):
                            nxt = normalize_identity_value(visual_lines[idx + offset].get('text', ''))
                            if (
                                nxt
                                and not _AADHAAR_12_RE.search(nxt)
                                and not _VID_16_RE.search(nxt)
                                and not _AADHAAR_HEADER_NOISE_RE.search(nxt)
                                and not _is_label_only(nxt)
                                and not re.search(r'^\s*(?:DOB|Date of|पता|Address|Signature|Issuing)\b', nxt, re.IGNORECASE)
                            ):
                                if not re.search(r'[,.\s\d]', nxt) and nxt.isupper() and len(nxt) <= 12:
                                    # Skip likely scribbled signature OCR token between address and PIN
                                    continue
                                extra_parts.append(nxt)
                                if re.search(r'\b\d{6}\b', nxt):
                                    break
                    val = re.sub(r',(\s*,)+', ',', ', '.join(p.strip(' ,') for p in extra_parts if p.strip(' ,')))

                orig_val, norm_val = _clean_extracted_value(target_key, val) if val else ('', '')
                if _is_valid_field_value(target_key, orig_val):
                    extracted_map[target_key] = {
                        'value': orig_val,
                        'normalized_value': norm_val,
                        'source_language': src_lang or default_language,
                        'source': 'visual',
                        'confidence': conf,
                        'field_confidence': round(float(conf), 2) if conf is not None else None,
                        'source_page': page,
                        'bounding_box': box,
                    }

    if document_type == DocumentType.AADHAAR:
        _extract_aadhaar_specifics(visual_lines, extracted_map, default_language)

    if document_type == DocumentType.VISA:
        # 1) Top header Visa number (e.g. 'REPUBLIC OF INDIA VJ3492817') when unlabeled
        if 'document_number' not in extracted_map:
            for ln in visual_lines[:6]:
                m = re.search(r'\b([A-Z]{1,3}\d{6,9})\b', ln.get('text', '').upper())
                if m:
                    conf = ln.get('confidence')
                    extracted_map['document_number'] = {
                        'value': m.group(1),
                        'normalized_value': m.group(1),
                        'source_language': 'en',
                        'confidence': conf,
                        'field_confidence': round(float(conf) * 0.94, 2) if conf is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('box'),
                    }
                    break

        # 2) Visa category standalone keyword ('TOURIST', 'BUSINESS', 'EMPLOYMENT', 'STUDENT', 'MEDICAL', 'TRANSIT')
        if 'visa_category' not in extracted_map:
            for ln in visual_lines:
                m = re.search(r'\b(TOURIST|BUSINESS|EMPLOYMENT|STUDENT|MEDICAL|TRANSIT|DIPLOMATIC)\b', ln.get('text', '').upper())
                if m:
                    conf = ln.get('confidence')
                    extracted_map['visa_category'] = {
                        'value': m.group(1),
                        'normalized_value': m.group(1),
                        'source_language': 'en',
                        'confidence': conf,
                        'field_confidence': round(float(conf) * 0.95, 2) if conf is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('box'),
                    }
                    break

        # 3) Standalone Entries value ('MULTIPLE', 'SINGLE', 'DOUBLE')
        if 'entries' not in extracted_map:
            for ln in visual_lines:
                m = re.search(r'\b(MULTIPLE|SINGLE|DOUBLE|TRIPLE)\b', ln.get('text', '').upper())
                if m:
                    conf = ln.get('confidence')
                    extracted_map['entries'] = {
                        'value': m.group(1),
                        'normalized_value': m.group(1),
                        'source_language': 'en',
                        'confidence': conf,
                        'field_confidence': round(float(conf) * 0.95, 2) if conf is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('box'),
                    }
                    break

        # 3b) Standalone Stay Duration ('90 DAYS', 'UP TO 30 DAYS', '6 MONTHS', '1 YEAR')
        if 'stay_duration' not in extracted_map:
            for ln in visual_lines:
                txt = normalize_identity_value(ln.get('text', ''))
                m = STAY_DURATION_VALUE_REGEX.search(txt)
                if m:
                    val = re.sub(r'\s+', ' ', m.group(1)).strip()
                    conf = ln.get('confidence')
                    extracted_map['stay_duration'] = {
                        'value': val,
                        'normalized_value': val.upper(),
                        'source_language': 'en',
                        'confidence': conf,
                        'field_confidence': round(float(conf) * 0.94, 2) if conf is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('box'),
                    }
                    break

        # 4) Applicant name below 'Given Name' label when stamped line wasn't adjacent in CH det
        if 'full_name' not in extracted_map:
            name_lbl_idx = next(
                (i for i, ln in enumerate(visual_lines) if re.search(r'(?:given\s*name|surname|applicant|last\s*name|\bkame\b)', ln.get('text', ''), re.IGNORECASE)),
                None,
            )
            if name_lbl_idx is not None:
                lbl_box = _box_metrics(visual_lines[name_lbl_idx].get('box'))
                for cand in visual_lines:
                    ctxt = normalize_identity_value(cand.get('text', ''))
                    if not _is_valid_field_value('full_name', ctxt):
                        continue
                    cbox = _box_metrics(cand.get('box'))
                    if lbl_box and cbox and (-6 <= cbox[1] - lbl_box[3] <= 65.0) and cbox[0] <= lbl_box[2] + 60:
                        if len(ctxt.split()) >= 2 and ctxt.isupper():
                            conf = cand.get('confidence')
                            extracted_map['full_name'] = {
                                'value': ctxt,
                                'normalized_value': ctxt,
                                'source_language': 'en',
                                'confidence': conf,
                                'field_confidence': round(float(conf) * 0.92, 2) if conf is not None else None,
                                'source_page': cand.get('page', 1),
                                'bounding_box': cand.get('box'),
                            }
                            break

        # 5) Visa numeric dates (issue_date on left, expiry_date on right)
        numeric_date_candidates = []
        for ln in visual_lines:
            txt = normalize_identity_value(ln.get('text', ''))
            m = re.search(r'(\d{2}[./-]\d{2}[./-]\d{4})', txt)
            cbox = _box_metrics(ln.get('box'))
            if m and cbox:
                numeric_date_candidates.append((cbox, m.group(1), ln))

        if 'expiry_date' not in extracted_map and 'issue_date' not in extracted_map and len(numeric_date_candidates) >= 2:
            # Sort left-to-right on the top visual date row
            numeric_date_candidates.sort(key=lambda item: item[0][0])
            left_box, left_val, left_ln = numeric_date_candidates[0]
            for r_box, r_val, r_ln in numeric_date_candidates[1:]:
                if abs(r_box[1] - left_box[1]) <= 28.0:
                    extracted_map['issue_date'] = {
                        'value': left_val,
                        'normalized_value': left_val,
                        'source_language': 'en',
                        'confidence': left_ln.get('confidence'),
                        'field_confidence': round(float(left_ln.get('confidence') or 0.0) * 0.92, 2) if left_ln.get('confidence') is not None else None,
                        'source_page': left_ln.get('page', 1),
                        'bounding_box': left_ln.get('box'),
                    }
                    extracted_map['expiry_date'] = {
                        'value': r_val,
                        'normalized_value': r_val,
                        'source_language': 'en',
                        'confidence': r_ln.get('confidence'),
                        'field_confidence': round(float(r_ln.get('confidence') or 0.0) * 0.92, 2) if r_ln.get('confidence') is not None else None,
                        'source_page': r_ln.get('page', 1),
                        'bounding_box': r_ln.get('box'),
                    }
                    break
        elif 'expiry_date' not in extracted_map and 'issue_date' in extracted_map and extracted_map['issue_date'].get('bounding_box'):
            iss_box = _box_metrics(extracted_map['issue_date']['bounding_box'])
            for r_box, r_val, r_ln in numeric_date_candidates:
                if iss_box and abs(r_box[1] - iss_box[1]) <= 28.0 and r_box[0] > iss_box[2]:
                    conf = r_ln.get('confidence')
                    extracted_map['expiry_date'] = {
                        'value': r_val,
                        'normalized_value': r_val,
                        'source_language': 'en',
                        'confidence': conf,
                        'field_confidence': round(float(conf) * 0.92, 2) if conf is not None else None,
                        'source_page': r_ln.get('page', 1),
                        'bounding_box': r_ln.get('box'),
                    }
                    break
        elif 'issue_date' not in extracted_map and 'expiry_date' in extracted_map and extracted_map['expiry_date'].get('bounding_box'):
            exp_box = _box_metrics(extracted_map['expiry_date']['bounding_box'])
            for ln in visual_lines:
                txt = normalize_identity_value(ln.get('text', ''))
                m = DATE_VALUE_REGEX.search(txt)
                cbox = _box_metrics(ln.get('box'))
                if m and exp_box and cbox and abs(cbox[1] - exp_box[1]) <= 25.0 and cbox[2] < exp_box[0]:
                    val = m.group(1).strip()
                    conf = ln.get('confidence')
                    extracted_map['issue_date'] = {
                        'value': val,
                        'normalized_value': val,
                        'source_language': 'en',
                        'confidence': conf,
                        'field_confidence': round(float(conf) * 0.92, 2) if conf is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('box'),
                    }
                    break

        # 6) Issuing Country from header ('REPUBLIC OF <COUNTRY>' / 'GOVERNMENT OF <COUNTRY>')
        if 'issuing_country' not in extracted_map:
            for ln in visual_lines[:4]:
                m = re.search(r'(?:REPUBLIC\s+OF|GOVERNMENT\s+OF)\s+([A-Z]{3,20})\b', ln.get('text', '').upper())
                if m:
                    conf = ln.get('confidence')
                    extracted_map['issuing_country'] = {
                        'value': m.group(1),
                        'normalized_value': m.group(1),
                        'source_language': 'en',
                        'confidence': conf,
                        'field_confidence': round(float(conf) * 0.94, 2) if conf is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('box'),
                    }
                    break

    # Standalone nationality demonym fallback strictly for schemas containing 'nationality'
    if 'nationality' in schema_keys and 'nationality' not in extracted_map:
        for ln in visual_lines:
            norm_ln = normalize_identity_value(ln.get('text', ''))
            token_upper = re.sub(r'[^\w\s]', ' ', norm_ln.upper()).strip()
            if re.search(r'\b(REPUBLIC|GOVERNMENT|KINGDOM|COMMONWEALTH|FEDERATION)\s+OF\b', token_upper):
                continue
            for demonym in KNOWN_NATIONALITY_DEMONYMS:
                matched = bool(re.search(rf'\b{re.escape(demonym)}\b', token_upper)) if demonym.isascii() else (demonym in norm_ln)
                if matched:
                    ocr_c = ln.get('confidence')
                    extracted_map['nationality'] = {
                        'value': demonym,
                        'normalized_value': demonym,
                        'source_language': detect_line_language(norm_ln) or default_language,
                        'confidence': ocr_c,
                        'field_confidence': round(float(ocr_c) * 0.90, 2) if ocr_c is not None else None,
                        'source_page': ln.get('page', 1),
                        'bounding_box': ln.get('bbox') or ln.get('box'),
                    }
                    break
            if 'nationality' in extracted_map:
                break

    # Universal Driving Licence vehicle-class token collector (Indian & international codes)
    if 'vehicle_categories' in schema_keys:
        existing_vc = extracted_map.get('vehicle_categories', {}).get('value', '')
        vc_pattern = re.compile(
            r'\b(MCWOG|MCWG|LMV-NT|LMV-TR|LMV|HPMV|HGV|HMV|HTV|MGV|TRANS|3W-NT|3W-TR|TRACTOR|ADAPTED\s*VEHICLE|INVALID\s*CARRIAGE|A1|A2|B1|C1|D1|BE|CE|DE)\b'
        )
        found_classes = []
        found_confs = []
        first_box = None
        first_page = 1
        for ln in visual_lines:
            raw_t = ln.get('text', '').upper().strip()
            # Ignore generic header lines like 'AUTHORISATION TO DRIVE...' or addresses
            if re.search(r'\b(AUTHORISATION|NAGAR|MUMBAI|INDIA|STATE|ROAD|STREET|PIN)\b', raw_t):
                continue
            for m in vc_pattern.finditer(raw_t):
                tok = re.sub(r'\s+', ' ', m.group(1)).strip()
                if tok not in found_classes:
                    found_classes.append(tok)
                    if ln.get('confidence') is not None:
                        found_confs.append(float(ln['confidence']))
                    if first_box is None:
                        first_box = ln.get('box')
                        first_page = ln.get('page', 1)
        if found_classes and (not existing_vc or len(existing_vc) < 3 or existing_vc.upper() in {'MCWG', 'LMV', 'DOI', 'COV'} or not vc_pattern.search(existing_vc.upper())):
            joined_vc = ', '.join(found_classes)
            avg_vc = round(sum(found_confs) / len(found_confs), 2) if found_confs else None
            extracted_map['vehicle_categories'] = {
                'value': joined_vc,
                'normalized_value': joined_vc,
                'source_language': 'en',
                'confidence': avg_vc,
                'field_confidence': avg_vc,
                'source_page': first_page,
                'bounding_box': first_box,
            }

    # Universal header issuing_country fallback across all schemas (Passport, Visa, Permit, etc.)
    if 'issuing_country' in schema_keys and 'issuing_country' not in extracted_map:
        for ln in visual_lines[:8]:
            m = re.search(r'(?:REPUBLIC\s+OF|GOVERNMENT\s+OF|KINGDOM\s+OF|FEDERATION\s+OF)\s+([A-Z]{3,20})\b', ln.get('text', '').upper())
            if m:
                conf = ln.get('confidence')
                extracted_map['issuing_country'] = {
                    'value': m.group(1),
                    'normalized_value': m.group(1),
                    'source_language': 'en',
                    'confidence': conf,
                    'field_confidence': round(float(conf) * 0.94, 2) if conf is not None else None,
                    'source_page': ln.get('page', 1),
                    'bounding_box': ln.get('box'),
                }
                break

    # Compose full_name from visual given_names + surname BEFORE MRZ fallback so visual mismatches are never masked
    # and an existing surname-only visual hit never shadows a complete 'given_names surname' name.
    visual_given = extracted_map.get('given_names', {}).get('value', '').strip()
    visual_sur = extracted_map.get('surname', {}).get('value', '').strip()
    if visual_given and visual_sur:
        # Avoid duplicating words if visual_given already ends with surname
        given_tokens = visual_given.split()
        sur_tokens = visual_sur.split()
        if [t.upper() for t in given_tokens[-len(sur_tokens):]] == [t.upper() for t in sur_tokens]:
            composed_name = visual_given
        else:
            composed_name = f'{visual_given} {visual_sur}'
        existing_full = extracted_map.get('full_name', {}).get('value', '').strip()
        # Only replace missing or strictly shorter (e.g., surname-only) full_name values
        if not existing_full or existing_full.upper() in {visual_sur.upper(), visual_given.upper()}:
            confs = [
                c
                for c in (
                    extracted_map.get('given_names', {}).get('confidence'),
                    extracted_map.get('surname', {}).get('confidence'),
                )
                if c is not None
            ]
            src_meta = extracted_map.get('given_names') or extracted_map.get('surname')
            avg_c = round(sum(confs) / len(confs), 2) if confs else None
            extracted_map['full_name'] = {
                'value': composed_name,
                'normalized_value': normalize_identity_value(composed_name),
                'source_language': src_meta.get('source_language', default_language),
                'source': 'composed_visual',
                'confidence': avg_c,
                'field_confidence': avg_c,
                'source_page': src_meta.get('source_page', 1),
                'bounding_box': src_meta.get('bounding_box'),
            }
    elif 'full_name' not in extracted_map and (visual_given or visual_sur):
        combined = visual_given or visual_sur
        src_meta = extracted_map.get('surname') or extracted_map.get('given_names')
        extracted_map['full_name'] = {
            'value': combined,
            'normalized_value': normalize_identity_value(combined),
            'source_language': src_meta.get('source_language', default_language),
            'source': 'composed_visual',
            'confidence': src_meta.get('confidence'),
            'field_confidence': src_meta.get('confidence'),
            'source_page': src_meta.get('source_page', 1),
            'bounding_box': src_meta.get('bounding_box'),
        }

    # Universal MRZ fallback & visual-vs-MRZ disagreement flagging (never silently overwrites visual extraction)
    if mrz_data.get('detected'):
        mrz_conf = mrz_data.get('confidence')
        mrz_page = mrz_data.get('page', 1)
        mrz_sex_raw = mrz_data.get('sex') or ''
        mrz_sex_disp, mrz_sex_norm = _normalize_sex_token(mrz_sex_raw) if mrz_sex_raw else ('', '')
        mrz_fallbacks = {
            'surname': mrz_data.get('surname', ''),
            'given_names': mrz_data.get('given_names', ''),
            'full_name': mrz_data.get('full_name', ''),
            'document_number': mrz_data.get('document_number', ''),
            'nationality': mrz_data.get('nationality_name') or mrz_data.get('nationality', ''),
            'date_of_birth': mrz_data.get('date_of_birth') or '',
            'sex': mrz_sex_disp,
            'expiry_date': mrz_data.get('expiry_date') or '',
            'issuing_country': mrz_data.get('issuing_country', ''),
        }
        for fk, fval in mrz_fallbacks.items():
            if fk not in schema_keys or not fval:
                continue
            if fk not in extracted_map:
                extracted_map[fk] = {
                    'value': str(fval),
                    'normalized_value': mrz_sex_norm if fk == 'sex' and mrz_sex_norm else str(fval),
                    'source_language': 'en',
                    'source': 'mrz',
                    'confidence': mrz_conf,
                    'field_confidence': round(float(mrz_conf) * 0.85, 2) if mrz_conf is not None else None,
                    'source_page': mrz_page,
                    'bounding_box': None,
                    'force_review': True,
                }
            elif fk in {'surname', 'given_names'}:
                # Compare visual vs MRZ name tokens; flag disagreement for manual review without overwriting visual value
                vis_cmp = re.sub(r'\s+', ' ', extracted_map[fk]['value'].upper()).strip()
                mrz_cmp = re.sub(r'\s+', ' ', str(fval).upper()).strip()
                if vis_cmp and mrz_cmp and vis_cmp != mrz_cmp:
                    extracted_map[fk]['force_review'] = True
                    extracted_map[fk]['source'] = 'visual_mrz_mismatch'
                    if 'full_name' in extracted_map:
                        extracted_map['full_name']['force_review'] = True

    if 'mrz_line_1' in schema_keys and mrz_data.get('detected'):
        mrz_lines = mrz_data.get('raw_lines') or []
        if len(mrz_lines) >= 1:
            extracted_map['mrz_line_1'] = {
                'value': mrz_lines[0],
                'normalized_value': mrz_lines[0],
                'source_language': 'en',
                'confidence': mrz_data.get('confidence'),
                'field_confidence': mrz_data.get('confidence'),
                'source_page': mrz_data.get('page', 1),
                'bounding_box': None,
            }
        if len(mrz_lines) >= 2:
            extracted_map['mrz_line_2'] = {
                'value': mrz_lines[1],
                'normalized_value': mrz_lines[1],
                'source_language': 'en',
                'confidence': mrz_data.get('confidence'),
                'field_confidence': mrz_data.get('confidence'),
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
                    'field_confidence': None,
                    'source_page': 1,
                    'bounding_box': None,
                    'extraction_status': FieldExtractionStatus.NOT_DETECTED,
                }
            )
            continue

        orig_val = hit['value']
        norm_val = hit.get('normalized_value') or normalize_identity_value(orig_val)
        src_lang = hit.get('source_language') or default_language
        translit = transliterate_text(orig_val) if field_name not in {'mrz_line_1', 'mrz_line_2', 'document_number'} else ''
        translated = translate_field_value(field_name, orig_val, src_lang) if translate else ''

        conf = hit.get('confidence')
        f_conf = hit.get('field_confidence') if hit.get('field_confidence') is not None else conf
        if conf is not None and conf < 40.0:
            status = FieldExtractionStatus.UNREADABLE
        elif hit.get('force_review') or (conf is not None and conf < low_conf_threshold):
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
                'source': hit.get('source', 'visual'),
                'confidence': conf,
                'field_confidence': f_conf,
                'source_page': hit.get('source_page', 1),
                'bounding_box': hit.get('bounding_box'),
                'extraction_status': status,
            }
        )

    return results
