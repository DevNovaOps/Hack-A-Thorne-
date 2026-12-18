"""Script identification, language detection, Unicode normalization, RTL handling, and transliteration."""

import re
import threading
import unicodedata

from lingua import Language, LanguageDetectorBuilder
from unidecode import unidecode

LANGUAGE_NAMES = {
    'en': 'English',
    'hi': 'Hindi',
    'gu': 'Gujarati',
    'ar': 'Arabic',
    'fr': 'French',
    'es': 'Spanish',
    'de': 'German',
    'zh': 'Chinese',
    'ja': 'Japanese',
    'ru': 'Russian',
    'mixed': 'Mixed',
    'unknown': 'Unknown',
}

RTL_LANGUAGES = {'ar'}
RTL_SCRIPTS = {'ARABIC'}

SUPPORTED_LINGUA_MAP = {
    Language.ENGLISH: 'en',
    Language.HINDI: 'hi',
    Language.GUJARATI: 'gu',
    Language.ARABIC: 'ar',
    Language.FRENCH: 'fr',
    Language.SPANISH: 'es',
    Language.GERMAN: 'de',
    Language.CHINESE: 'zh',
    Language.JAPANESE: 'ja',
    Language.RUSSIAN: 'ru',
}

BIDI_CONTROL_RE = re.compile(r'[\u200e\u200f\u202a-\u202e\u2066-\u2069]')

_DETECTOR_LOCK = threading.Lock()
_DETECTOR = None


def get_language_detector():
    """Return a lazily-initialized thread-safe Lingua language detector."""
    global _DETECTOR
    if _DETECTOR is None:
        with _DETECTOR_LOCK:
            if _DETECTOR is None:
                _DETECTOR = LanguageDetectorBuilder.from_languages(
                    *SUPPORTED_LINGUA_MAP.keys()
                ).build()
    return _DETECTOR


def normalize_unicode(text: str, strip_bidi: bool = False) -> str:
    """Normalize text to Unicode NFC while strictly preserving original script characters."""
    if not text:
        return ''
    out = unicodedata.normalize('NFC', str(text))
    if strip_bidi:
        out = BIDI_CONTROL_RE.sub('', out)
    return out


def normalize_identity_value(text: str) -> str:
    """Clean whitespace and invisible bidi controls without modifying script characters."""
    cleaned = normalize_unicode(text, strip_bidi=True)
    return re.sub(r'\s+', ' ', cleaned).strip()


def transliterate_text(text: str) -> str:
    """Return Latin/ASCII transliteration only when text contains non-ASCII script characters."""
    cleaned = normalize_identity_value(text)
    if not cleaned:
        return ''
    if all(ord(ch) < 128 for ch in cleaned):
        return ''
    translit = unidecode(cleaned).strip()
    return re.sub(r'\s+', ' ', translit)


_CATEGORICAL_TRANSLATIONS = {
    'sex': {
        'पुरुष': 'Male',
        'महिला': 'Female',
        'પુરુષ': 'Male',
        'સ્ત્રી': 'Female',
        'ذكر': 'Male',
        'أنثى': 'Female',
        'انثى': 'Female',
        'masculin': 'Male',
        'féminin': 'Female',
        'hombre': 'Male',
        'mujer': 'Female',
        'männlich': 'Male',
        'weiblich': 'Female',
        'муж': 'Male',
        'жен': 'Female',
        'мужской': 'Male',
        'женский': 'Female',
        '男': 'Male',
        '女': 'Female',
    },
    'nationality': {
        'भारतीय': 'Indian',
        'ભારતીય': 'Indian',
        'مصري': 'Egyptian',
        'سعودي': 'Saudi Arabian',
        'إماراتي': 'Emirati',
        'française': 'French',
        'français': 'French',
        'española': 'Spanish',
        'español': 'Spanish',
        'deutsch': 'German',
        'россия': 'Russian',
        'российская': 'Russian',
        '中国': 'Chinese',
        '日本': 'Japanese',
    },
}


def translate_field_value(field_name: str, value: str, source_language: str) -> str:
    """Translate categorical identity labels when explicitly requested; transliterate names rather than translating."""
    cleaned = normalize_identity_value(value)
    if not cleaned:
        return ''
    if source_language == 'en' and all(ord(ch) < 128 for ch in cleaned):
        return ''
    lookup = _CATEGORICAL_TRANSLATIONS.get(field_name, {})
    lowered = cleaned.lower()
    if lowered in lookup:
        return lookup[lowered]
    if field_name in {'full_name', 'surname', 'given_names'}:
        return transliterate_text(cleaned)
    return transliterate_text(cleaned)


def _classify_char_script(ch: str) -> str | None:
    cp = ord(ch)
    if (0x0041 <= cp <= 0x005A) or (0x0061 <= cp <= 0x007A) or (0x00C0 <= cp <= 0x024F):
        return 'LATIN'
    if 0x0900 <= cp <= 0x097F:
        return 'DEVANAGARI'
    if 0x0A80 <= cp <= 0x0AFF:
        return 'GUJARATI'
    if (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F) or (0x08A0 <= cp <= 0x08FF) or (0xFB50 <= cp <= 0xFDFF) or (0xFE70 <= cp <= 0xFEFF):
        return 'ARABIC'
    if 0x0400 <= cp <= 0x04FF:
        return 'CYRILLIC'
    if (0x3040 <= cp <= 0x309F) or (0x30A0 <= cp <= 0x30FF):
        return 'KANA'
    if (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF):
        return 'HAN'
    return None


def analyze_scripts(text: str) -> dict:
    """Inspect actual Unicode blocks present in text (never conflating script with language)."""
    counts: dict[str, int] = {}
    for ch in normalize_unicode(text, strip_bidi=True):
        scr = _classify_char_script(ch)
        if scr:
            counts[scr] = counts.get(scr, 0) + 1

    # Merge KANA + HAN into JAPANESE when Japanese kana characters exist
    if counts.get('KANA', 0) > 0:
        counts['JAPANESE'] = counts.pop('KANA', 0) + counts.pop('HAN', 0)

    total = sum(counts.values())
    if total == 0:
        return {
            'primary_script': 'UNKNOWN',
            'scripts': [],
            'script_counts': {},
            'is_mixed_script': False,
            'is_rtl': False,
        }

    ordered = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    # Include secondary scripts whenever at least 3 script characters and >= 4% share (or any non-Latin >= 4 chars)
    significant = [
        scr for scr, cnt in ordered
        if (cnt >= 3 and (cnt / total) >= 0.04) or (scr != 'LATIN' and cnt >= 4)
    ]
    if not significant:
        significant = [ordered[0][0]]

    is_mixed = len(significant) > 1
    primary = ordered[0][0]
    # On mixed regional + Latin identity cards with substantive non-Latin text (>= 8 chars), keep non-Latin script visible first in scripts if dominant or bilingual primary
    return {
        'primary_script': primary,
        'scripts': significant,
        'script_counts': counts,
        'is_mixed_script': is_mixed,
        'is_rtl': 'ARABIC' in counts and counts['ARABIC'] >= 3,
    }


def _strip_mrz_and_codes(text: str) -> str:
    """Remove MRZ lines and pure uppercase ID codes before statistical Latin language scoring."""
    kept = []
    for raw_ln in str(text or '').splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if '<<' in ln and len(re.sub(r'[^A-Z0-9<]', '', ln.upper())) >= 18:
            continue
        kept.append(ln)
    return '\n'.join(kept)


def detect_line_language(text: str) -> str:
    """Identify the likely ISO language of a single line, returning '' if too short/ambiguous."""
    cleaned = normalize_identity_value(text)
    if not cleaned:
        return ''
    scripts = analyze_scripts(cleaned)
    prim = scripts['primary_script']
    if prim == 'GUJARATI':
        return 'gu'
    if prim == 'DEVANAGARI':
        return 'hi'
    if prim == 'ARABIC':
        return 'ar'
    if prim == 'JAPANESE':
        return 'ja'
    if prim == 'CYRILLIC':
        # Distinguish Russian cleanly when Lingua agrees
        lang_obj = get_language_detector().detect_language_of(cleaned)
        return SUPPORTED_LINGUA_MAP.get(lang_obj, 'ru') if lang_obj else 'ru'
    if prim == 'HAN':
        lang_obj = get_language_detector().detect_language_of(cleaned)
        return SUPPORTED_LINGUA_MAP.get(lang_obj, 'zh') if lang_obj else 'zh'
    if prim == 'LATIN':
        # Require enough alphabetic characters so single numbers/codes do not trigger false language guesses
        alpha = re.findall(r'[A-Za-zÀ-ÖØ-öø-ÿ]+', cleaned)
        if sum(len(w) for w in alpha) < 6:
            return ''
        confs = get_language_detector().compute_language_confidence_values(cleaned)
        if confs:
            top = confs[0]
            if top.value >= 0.55 and top.language in SUPPORTED_LINGUA_MAP:
                return SUPPORTED_LINGUA_MAP[top.language]
    return ''


def detect_language_and_script(raw_text: str, lines: list[dict] | None = None) -> dict:
    """Perform Unicode script analysis + per-script Lingua language identification.

    Explicitly separates script identification from language identification and
    combines Unicode evidence with lexical confidence so mixed-script documents
    (e.g., Hindi + English Aadhaar cards) never collapse into English-only.
    """
    cleaned_full = _strip_mrz_and_codes(normalize_unicode(raw_text, strip_bidi=True))
    script_info = analyze_scripts(cleaned_full or raw_text)
    primary_script = script_info['primary_script']

    if primary_script == 'UNKNOWN' or len(re.sub(r'[^A-Za-z\u00C0-\u024F\u0400-\u04FF\u0600-\u06FF\u0900-\u097F\u0A80-\u0AFF\u3040-\u30FF\u4E00-\u9FFF]', '', cleaned_full)) < 4:
        return {
            'detected_language': 'unknown',
            'detected_language_name': 'Unknown',
            'detected_languages': [],
            'detected_script': primary_script,
            'detected_scripts': [],
            'language_confidence': None,
            'is_mixed_language': False,
            'is_rtl': script_info['is_rtl'],
            'languages': [],
            'scripts': [],
            'script_counts': script_info['script_counts'],
        }

    detector = get_language_detector()
    counts = script_info['script_counts']

    # Inspect per-line languages independently
    line_lang_counts: dict[str, int] = {}
    source_lines = lines if lines is not None else [{'text': ln} for ln in cleaned_full.splitlines()]
    latin_alpha_segments = []
    for ln in source_lines:
        ltxt = normalize_identity_value(ln.get('text', ''))
        if not ltxt:
            continue
        lcode = detect_line_language(ltxt)
        if lcode:
            line_lang_counts[lcode] = line_lang_counts.get(lcode, 0) + 1
        # Collect Latin word fragments separately so Hindi/Arabic chars don't skew Latin detector
        latin_words = re.findall(r'[A-Za-zÀ-ÖØ-öø-ÿ]{2,}', ltxt)
        if latin_words:
            latin_alpha_segments.append(' '.join(latin_words))

    detected_lang_entries: list[dict] = []
    seen_codes: set[str] = set()

    def _add_lang(code: str, conf: float | None):
        if not code or code == 'unknown' or code in seen_codes:
            return
        seen_codes.add(code)
        detected_lang_entries.append(
            {
                'code': code,
                'name': LANGUAGE_NAMES.get(code, code),
                'confidence': conf,
                'line_count': line_lang_counts.get(code, 0),
            }
        )

    # 1. Identify non-Latin script languages backed by Unicode script presence + Lingua verification
    if counts.get('DEVANAGARI', 0) >= 4:
        dev_only = ' '.join(re.findall(r'[\u0900-\u097F]+', cleaned_full))
        cvals = detector.compute_language_confidence_values(dev_only)
        hi_conf = next((round(cv.value * 100.0, 2) for cv in cvals if cv.language == Language.HINDI), 95.0)
        _add_lang('hi', hi_conf)

    if counts.get('GUJARATI', 0) >= 4:
        gu_only = ' '.join(re.findall(r'[\u0A80-\u0AFF]+', cleaned_full))
        cvals = detector.compute_language_confidence_values(gu_only)
        gu_conf = next((round(cv.value * 100.0, 2) for cv in cvals if cv.language == Language.GUJARATI), 95.0)
        _add_lang('gu', gu_conf)

    if counts.get('ARABIC', 0) >= 4:
        ar_only = ' '.join(re.findall(r'[\u0600-\u06FF]+', cleaned_full))
        cvals = detector.compute_language_confidence_values(ar_only)
        ar_conf = next((round(cv.value * 100.0, 2) for cv in cvals if cv.language == Language.ARABIC), 95.0)
        _add_lang('ar', ar_conf)

    if counts.get('CYRILLIC', 0) >= 4:
        ru_only = ' '.join(re.findall(r'[\u0400-\u04FF]+', cleaned_full))
        cvals = detector.compute_language_confidence_values(ru_only)
        ru_conf = next((round(cv.value * 100.0, 2) for cv in cvals if cv.language == Language.RUSSIAN), 95.0)
        _add_lang('ru', ru_conf)

    if counts.get('JAPANESE', 0) >= 3:
        _add_lang('ja', 95.0)
    elif counts.get('HAN', 0) >= 3:
        zh_only = ' '.join(re.findall(r'[\u4E00-\u9FFF]+', cleaned_full))
        cvals = detector.compute_language_confidence_values(zh_only)
        top = cvals[0] if cvals else None
        if top and top.language == Language.JAPANESE and top.value >= 0.65:
            _add_lang('ja', round(top.value * 100.0, 2))
        else:
            zh_conf = next((round(cv.value * 100.0, 2) for cv in cvals if cv.language == Language.CHINESE), 90.0)
            _add_lang('zh', zh_conf)

    # 2. Identify Latin-script language from isolated Latin lexical content (must have >= 6 letters)
    latin_joined = ' '.join(latin_alpha_segments).strip()
    latin_alpha_len = len(re.sub(r'[^A-Za-zÀ-ÖØ-öø-ÿ]', '', latin_joined))
    if counts.get('LATIN', 0) >= 6 and latin_alpha_len >= 6:
        cvals = detector.compute_language_confidence_values(latin_joined)
        for cv in cvals:
            if cv.language in SUPPORTED_LINGUA_MAP and SUPPORTED_LINGUA_MAP[cv.language] in {'en', 'fr', 'es', 'de'}:
                if cv.value >= 0.35:
                    _add_lang(SUPPORTED_LINGUA_MAP[cv.language], round(cv.value * 100.0, 2))
                break

    # Primary language selection:
    # For bilingual Indian/regional documents with meaningful native script (>= 6 chars / >= 1 line),
    # prioritize the native regional language first while listing both languages cleanly.
    regional_entries = [e for e in detected_lang_entries if e['code'] in {'hi', 'gu', 'ar', 'ru', 'ja', 'zh'}]
    if regional_entries:
        primary_entry = max(regional_entries, key=lambda e: (e['line_count'], counts.get({'hi': 'DEVANAGARI', 'gu': 'GUJARATI', 'ar': 'ARABIC', 'ru': 'CYRILLIC', 'ja': 'JAPANESE', 'zh': 'HAN'}.get(e['code'], ''), 0)))
    elif detected_lang_entries:
        primary_entry = detected_lang_entries[0]
    else:
        primary_entry = None

    primary_lang = primary_entry['code'] if primary_entry else 'unknown'
    primary_lang_name = primary_entry['name'] if primary_entry else 'Unknown'
    primary_conf = primary_entry['confidence'] if primary_entry else None

    # Put primary language first in languages list & align scripts list
    if primary_entry:
        ordered_entries = [primary_entry] + [e for e in detected_lang_entries if e['code'] != primary_entry['code']]
    else:
        ordered_entries = detected_lang_entries

    lang_names = [e['name'] for e in ordered_entries]
    is_mixed = len(lang_names) > 1 or script_info['is_mixed_script']

    ordered_scripts = list(script_info['scripts'])
    if primary_lang == 'hi' and 'DEVANAGARI' in ordered_scripts:
        ordered_scripts = ['DEVANAGARI'] + [s for s in ordered_scripts if s != 'DEVANAGARI']
        effective_primary_script = 'DEVANAGARI'
    else:
        effective_primary_script = primary_script

    return {
        'detected_language': primary_lang,
        'detected_language_name': primary_lang_name,
        'detected_languages': lang_names,
        'detected_script': effective_primary_script,
        'detected_scripts': ordered_scripts,
        'language_confidence': primary_conf,
        'is_mixed_language': is_mixed,
        'is_rtl': script_info['is_rtl'],
        'languages': ordered_entries,
        'scripts': ordered_scripts,
        'script_counts': counts,
    }
