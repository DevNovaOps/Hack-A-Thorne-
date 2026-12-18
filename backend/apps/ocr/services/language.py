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
    significant = [scr for scr, cnt in ordered if cnt >= 3 and (cnt / total) >= 0.12]
    if not significant:
        significant = [ordered[0][0]]

    is_mixed = len(significant) > 1
    primary = ordered[0][0]
    if is_mixed and ordered[0][1] / total < 0.72:
        # Preserve dominant script for routing while flagging mixed-script document
        pass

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
    """Perform combined Unicode script analysis and Lingua statistical language identification.

    Explicitly separates script identification from language identification:
    a script alone never guarantees a specific language without lexical verification.
    """
    cleaned_full = _strip_mrz_and_codes(normalize_unicode(raw_text, strip_bidi=True))
    script_info = analyze_scripts(cleaned_full or raw_text)
    primary_script = script_info['primary_script']

    if primary_script == 'UNKNOWN' or len(re.sub(r'[^A-Za-z\u00C0-\u024F\u0400-\u04FF\u0600-\u06FF\u0900-\u097F\u0A80-\u0AFF\u3040-\u30FF\u4E00-\u9FFF]', '', cleaned_full)) < 4:
        return {
            'detected_language': 'unknown',
            'detected_language_name': 'Unknown',
            'detected_script': primary_script,
            'language_confidence': None,
            'is_mixed_language': False,
            'is_rtl': script_info['is_rtl'],
            'languages': [],
            'scripts': script_info['scripts'],
            'script_counts': script_info['script_counts'],
        }

    detector = get_language_detector()

    # Check overall text confidence values
    conf_values = detector.compute_language_confidence_values(cleaned_full)
    overall_candidates = [
        (SUPPORTED_LINGUA_MAP[cv.language], round(cv.value * 100.0, 2))
        for cv in conf_values
        if cv.language in SUPPORTED_LINGUA_MAP and cv.value >= 0.15
    ]

    # Inspect per-line languages to detect genuine bilingual/mixed-language documents
    line_lang_counts: dict[str, int] = {}
    source_lines = lines if lines is not None else [{'text': ln} for ln in cleaned_full.splitlines()]
    for ln in source_lines:
        lcode = detect_line_language(ln.get('text', ''))
        if lcode:
            line_lang_counts[lcode] = line_lang_counts.get(lcode, 0) + 1

    significant_line_langs = [
        code for code, cnt in sorted(line_lang_counts.items(), key=lambda kv: kv[1], reverse=True)
        if cnt >= 1
    ]

    # Determine primary language carefully (do NOT assume Latin=English without Lingua support)
    primary_lang = 'unknown'
    primary_conf = None
    if overall_candidates:
        cand_code, cand_conf = overall_candidates[0]
        # Verify script consistency with candidate language so noise doesn't mislabel scripts
        script_lang_compat = {
            'DEVANAGARI': {'hi'},
            'GUJARATI': {'gu'},
            'ARABIC': {'ar'},
            'CYRILLIC': {'ru'},
            'JAPANESE': {'ja'},
            'HAN': {'zh', 'ja'},
            'LATIN': {'en', 'fr', 'es', 'de'},
        }
        allowed = script_lang_compat.get(primary_script, set())
        if cand_code in allowed and cand_conf >= 35.0:
            primary_lang = cand_code
            primary_conf = cand_conf
        else:
            # Find highest compatible candidate in Lingua output
            for code, conf in overall_candidates:
                if code in allowed and conf >= 35.0:
                    primary_lang = code
                    primary_conf = conf
                    break

    # Fall back to dominant line language if overall mixed document confused global detector
    if primary_lang == 'unknown' and significant_line_langs:
        primary_lang = significant_line_langs[0]
        primary_conf = overall_candidates[0][1] if overall_candidates else 70.0

    # Mixed-language check: distinct compatible languages across lines or strong secondary language
    detected_languages = []
    if len(significant_line_langs) >= 2:
        total_lang_lines = sum(line_lang_counts.values())
        for code in significant_line_langs:
            ratio = round((line_lang_counts[code] / max(1, total_lang_lines)) * 100.0, 2)
            detected_languages.append(
                {
                    'code': code,
                    'name': LANGUAGE_NAMES.get(code, code),
                    'line_share_pct': ratio,
                }
            )
    elif primary_lang != 'unknown':
        detected_languages.append(
            {
                'code': primary_lang,
                'name': LANGUAGE_NAMES.get(primary_lang, primary_lang),
                'confidence': primary_conf,
            }
        )

    is_mixed = len([d for d in detected_languages if d.get('line_share_pct', 100.0) >= 15.0]) > 1 or script_info['is_mixed_script']

    return {
        'detected_language': primary_lang,
        'detected_language_name': LANGUAGE_NAMES.get(primary_lang, 'Unknown'),
        'detected_script': primary_script,
        'language_confidence': primary_conf,
        'is_mixed_language': is_mixed,
        'is_rtl': script_info['is_rtl'],
        'languages': detected_languages,
        'scripts': script_info['scripts'],
        'script_counts': script_info['script_counts'],
    }
