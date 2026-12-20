"""Centralized, OCR-tolerant ISO 3166-1 alpha-3 nationality normalization service.

Preserves original OCR values untouched while recognizing official country names,
alpha-3/alpha-2/ICAO codes, demonyms, and native-script equivalents (e.g. Hindi/Devanagari).
Accompanying OCR noise tokens are tolerated ONLY when a single unambiguous nationality
token is independently recognized; conflicting valid nationalities always fail.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# Authoritative ISO 3166-1 alpha-3 canonical country names + ICAO code aliases
ISO3_COUNTRY_NAMES: dict[str, str] = {
    'AFG': 'AFGHANISTAN',
    'ALB': 'ALBANIA',
    'DZA': 'ALGERIA',
    'ARG': 'ARGENTINA',
    'ARM': 'ARMENIA',
    'AUS': 'AUSTRALIA',
    'AUT': 'AUSTRIA',
    'AZE': 'AZERBAIJAN',
    'BHR': 'BAHRAIN',
    'BGD': 'BANGLADESH',
    'BLR': 'BELARUS',
    'BEL': 'BELGIUM',
    'BTN': 'BHUTAN',
    'BOL': 'BOLIVIA',
    'BIH': 'BOSNIA AND HERZEGOVINA',
    'BRA': 'BRAZIL',
    'BRN': 'BRUNEI',
    'BGR': 'BULGARIA',
    'KHM': 'CAMBODIA',
    'CAN': 'CANADA',
    'CHL': 'CHILE',
    'CHN': 'CHINA',
    'COL': 'COLOMBIA',
    'HRV': 'CROATIA',
    'CUB': 'CUBA',
    'CYP': 'CYPRUS',
    'CZE': 'CZECHIA',
    'DNK': 'DENMARK',
    'ECU': 'ECUADOR',
    'EGY': 'EGYPT',
    'EST': 'ESTONIA',
    'ETH': 'ETHIOPIA',
    'FJI': 'FIJI',
    'FIN': 'FINLAND',
    'FRA': 'FRANCE',
    'GEO': 'GEORGIA',
    'DEU': 'GERMANY',
    'GHA': 'GHANA',
    'GRC': 'GREECE',
    'HKG': 'HONG KONG',
    'HUN': 'HUNGARY',
    'ISL': 'ICELAND',
    'IND': 'INDIA',
    'IDN': 'INDONESIA',
    'IRN': 'IRAN',
    'IRQ': 'IRAQ',
    'IRL': 'IRELAND',
    'ISR': 'ISRAEL',
    'ITA': 'ITALY',
    'JAM': 'JAMAICA',
    'JPN': 'JAPAN',
    'JOR': 'JORDAN',
    'KAZ': 'KAZAKHSTAN',
    'KEN': 'KENYA',
    'KOR': 'SOUTH KOREA',
    'PRK': 'NORTH KOREA',
    'KWT': 'KUWAIT',
    'KGZ': 'KYRGYZSTAN',
    'LAO': 'LAOS',
    'LVA': 'LATVIA',
    'LBN': 'LEBANON',
    'LBY': 'LIBYA',
    'LTU': 'LITHUANIA',
    'LUX': 'LUXEMBOURG',
    'MYS': 'MALAYSIA',
    'MDV': 'MALDIVES',
    'MLT': 'MALTA',
    'MUS': 'MAURITIUS',
    'MEX': 'MEXICO',
    'MNG': 'MONGOLIA',
    'MAR': 'MOROCCO',
    'MMR': 'MYANMAR',
    'NPL': 'NEPAL',
    'NLD': 'NETHERLANDS',
    'NZL': 'NEW ZEALAND',
    'NGA': 'NIGERIA',
    'NOR': 'NORWAY',
    'OMN': 'OMAN',
    'PAK': 'PAKISTAN',
    'PAN': 'PANAMA',
    'PER': 'PERU',
    'PHL': 'PHILIPPINES',
    'POL': 'POLAND',
    'PRT': 'PORTUGAL',
    'QAT': 'QATAR',
    'ROU': 'ROMANIA',
    'RUS': 'RUSSIA',
    'SAU': 'SAUDI ARABIA',
    'SRB': 'SERBIA',
    'SGP': 'SINGAPORE',
    'SVK': 'SLOVAKIA',
    'SVN': 'SLOVENIA',
    'ZAF': 'SOUTH AFRICA',
    'ESP': 'SPAIN',
    'LKA': 'SRI LANKA',
    'SDN': 'SUDAN',
    'SWE': 'SWEDEN',
    'CHE': 'SWITZERLAND',
    'SYR': 'SYRIA',
    'TWN': 'TAIWAN',
    'TJK': 'TAJIKISTAN',
    'TZA': 'TANZANIA',
    'THA': 'THAILAND',
    'TUN': 'TUNISIA',
    'TUR': 'TURKEY',
    'TKM': 'TURKMENISTAN',
    'UKR': 'UKRAINE',
    'ARE': 'UNITED ARAB EMIRATES',
    'GBR': 'UNITED KINGDOM',
    'USA': 'UNITED STATES',
    'URY': 'URUGUAY',
    'UZB': 'UZBEKISTAN',
    'VEN': 'VENEZUELA',
    'VNM': 'VIETNAM',
    'YEM': 'YEMEN',
    'ZMB': 'ZAMBIA',
    'ZWE': 'ZIMBABWE',
    'UTO': 'UTOPIA',
}

# ICAO 9303 special single-letter/legacy codes -> ISO3
ICAO_CODE_ALIASES: dict[str, str] = {
    'D': 'DEU',
    'GBD': 'GBR',
    'GBN': 'GBR',
    'GBO': 'GBR',
    'GBP': 'GBR',
    'GBS': 'GBR',
}

# Normalized token / phrase aliases -> ISO3
_EXTRA_ALIASES: dict[str, str] = {
    'IND': 'IND',
    'IN': 'IND',
    'INDIA': 'IND',
    'INDIAN': 'IND',
    'BHARAT': 'IND',
    'BHARATIYA': 'IND',
    'BHARTIYA': 'IND',
    'BHARATHIYA': 'IND',
    'भारतीय': 'IND',
    'भारत': 'IND',
    'REPUBLIC OF INDIA': 'IND',
    'USA': 'USA',
    'US': 'USA',
    'AMERICAN': 'USA',
    'UNITED STATES': 'USA',
    'UNITED STATES OF AMERICA': 'USA',
    'GBR': 'GBR',
    'UK': 'GBR',
    'BRITISH': 'GBR',
    'UNITED KINGDOM': 'GBR',
    'CAN': 'CAN',
    'CANADIAN': 'CAN',
    'AUS': 'AUS',
    'AUSTRALIAN': 'AUS',
    'MYS': 'MYS',
    'MALAYSIAN': 'MYS',
    'SGP': 'SGP',
    'SINGAPOREAN': 'SGP',
    'ARE': 'ARE',
    'UAE': 'ARE',
    'EMIRATI': 'ARE',
    'DEU': 'DEU',
    'GERMAN': 'DEU',
    'DEUTSCH': 'DEU',
    'DEUTSCHLAND': 'DEU',
    'FRA': 'FRA',
    'FRENCH': 'FRA',
    'FRANCAIS': 'FRA',
    'FRANCAISE': 'FRA',
    'JPN': 'JPN',
    'JAPANESE': 'JPN',
    'CHN': 'CHN',
    'CHINESE': 'CHN',
    'KOR': 'KOR',
    'KOREAN': 'KOR',
    'SOUTH KOREAN': 'KOR',
    'PRK': 'PRK',
    'NORTH KOREAN': 'PRK',
    'PAK': 'PAK',
    'PAKISTANI': 'PAK',
    'BGD': 'BGD',
    'BANGLADESHI': 'BGD',
    'LKA': 'LKA',
    'SRI LANKAN': 'LKA',
    'SRILANKAN': 'LKA',
    'NPL': 'NPL',
    'NEPALESE': 'NPL',
    'NEPALI': 'NPL',
    'BTN': 'BTN',
    'BHUTANESE': 'BTN',
    'MDV': 'MDV',
    'MALDIVIAN': 'MDV',
    'IDN': 'IDN',
    'INDONESIAN': 'IDN',
    'THA': 'THA',
    'THAI': 'THA',
    'PHL': 'PHL',
    'FILIPINO': 'PHL',
    'PHILIPPINE': 'PHL',
    'NGA': 'NGA',
    'NIGERIAN': 'NGA',
    'ZAF': 'ZAF',
    'SOUTH AFRICAN': 'ZAF',
    'ITA': 'ITA',
    'ITALIAN': 'ITA',
    'ESP': 'ESP',
    'SPANISH': 'ESP',
    'ESPANOL': 'ESP',
    'ESPANOLA': 'ESP',
    'NLD': 'NLD',
    'DUTCH': 'NLD',
    'CHE': 'CHE',
    'SWISS': 'CHE',
    'NZL': 'NZL',
    'NEW ZEALANDER': 'NZL',
    'RUS': 'RUS',
    'RUSSIAN': 'RUS',
    'UKR': 'UKR',
    'UKRAINIAN': 'UKR',
    'POL': 'POL',
    'POLISH': 'POL',
    'PRT': 'PRT',
    'PORTUGUESE': 'PRT',
    'BRA': 'BRA',
    'BRAZILIAN': 'BRA',
    'MEX': 'MEX',
    'MEXICAN': 'MEX',
    'ARG': 'ARG',
    'ARGENTINE': 'ARG',
    'ARGENTINIAN': 'ARG',
    'EGY': 'EGY',
    'EGYPTIAN': 'EGY',
    'SAU': 'SAU',
    'SAUDI': 'SAU',
    'SAUDI ARABIAN': 'SAU',
    'TUR': 'TUR',
    'TURKISH': 'TUR',
    'ISR': 'ISR',
    'ISRAELI': 'ISR',
    'IRN': 'IRN',
    'IRANIAN': 'IRN',
    'AFG': 'AFG',
    'AFGHAN': 'AFG',
    'VNM': 'VNM',
    'VIETNAMESE': 'VNM',
    'KEN': 'KEN',
    'KENYAN': 'KEN',
    'GHA': 'GHA',
    'GHANAIAN': 'GHA',
    'IRL': 'IRL',
    'IRISH': 'IRL',
    'SWE': 'SWE',
    'SWEDISH': 'SWE',
    'NOR': 'NOR',
    'NORWEGIAN': 'NOR',
    'DNK': 'DNK',
    'DANISH': 'DNK',
    'FIN': 'FIN',
    'FINNISH': 'FIN',
    'AUT': 'AUT',
    'AUSTRIAN': 'AUT',
    'BEL': 'BEL',
    'BELGIAN': 'BEL',
    'GRC': 'GRC',
    'GREEK': 'GRC',
    'QAT': 'QAT',
    'QATARI': 'QAT',
    'KWT': 'KWT',
    'KUWAITI': 'KWT',
    'OMN': 'OMN',
    'OMANI': 'OMN',
    'BHR': 'BHR',
    'BAHRAINI': 'BHR',
    'UTO': 'UTO',
    'UTOPIAN': 'UTO',
}


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize('NFD', text)
    return ''.join(ch for ch in nfd if unicodedata.category(ch) != 'Mn')


def _clean_token(tok: str) -> str:
    t = unicodedata.normalize('NFC', str(tok or '')).strip()
    # Strip edge punctuation while preserving Devanagari / Unicode letters & ASCII alphanumerics
    t = re.sub(r'^[^\w\u0900-\u097F]+|[^\w\u0900-\u097F]+$', '', t)
    if re.search(r'[\u0900-\u097F]', t):
        return t
    return _strip_accents(t).upper()


def _build_lookup() -> dict[str, str]:
    table: dict[str, str] = {}
    for code, name in ISO3_COUNTRY_NAMES.items():
        table[code] = code
        table[_clean_token(name)] = code
    for alias, code in ICAO_CODE_ALIASES.items():
        table[alias] = code
    for alias, code in _EXTRA_ALIASES.items():
        table[_clean_token(alias)] = code
    return table


NATIONALITY_LOOKUP = _build_lookup()

_MULTI_WORD_ALIASES = sorted(
    [k for k in NATIONALITY_LOOKUP if ' ' in k],
    key=len,
    reverse=True,
)


def _lookup_single_token(token: str) -> str | None:
    if not token:
        return None
    if token in NATIONALITY_LOOKUP:
        return NATIONALITY_LOOKUP[token]
    return None


def normalize_nationality(raw_value: str | None) -> dict[str, Any]:
    """Normalize a raw OCR or MRZ nationality string without discarding original text.

    Returns:
      status: 'RESOLVED' | 'CONFLICT' | 'UNKNOWN' | 'MISSING'
      normalized_code: ISO 3166-1 alpha-3 code when resolved
      canonical_name: Canonical country name when resolved
      had_ocr_noise: True when unrecognized accompanying tokens were present alongside a single valid match
    """
    original = str(raw_value if raw_value is not None else '').strip()
    if not original:
        return {
            'original': '',
            'normalized_code': None,
            'canonical_name': None,
            'status': 'MISSING',
            'matched_tokens': [],
            'matched_codes': [],
            'noise_tokens': [],
            'had_ocr_noise': False,
        }

    # First check exact full string (handles multi-word names like 'SOUTH AFRICAN', 'UNITED KINGDOM')
    whole_clean = re.sub(r'\s+', ' ', _clean_token(original))
    whole_match = _lookup_single_token(whole_clean)
    if whole_match:
        return {
            'original': original,
            'normalized_code': whole_match,
            'canonical_name': ISO3_COUNTRY_NAMES.get(whole_match, whole_match),
            'status': 'RESOLVED',
            'matched_tokens': [original],
            'matched_codes': [whole_match],
            'noise_tokens': [],
            'had_ocr_noise': False,
        }

    # Tokenize on separators common on bilingual passport lines ('HRA/INDIAN', 'भारतीय / INDIAN', etc.)
    raw_segments = [seg.strip() for seg in re.split(r'[/|,;:\n\r]+', original) if seg.strip()]
    matched_tokens: list[str] = []
    matched_codes: list[str] = []
    noise_tokens: list[str] = []

    for seg in raw_segments:
        seg_clean = re.sub(r'\s+', ' ', _clean_token(seg))
        if not seg_clean:
            continue
        direct = _lookup_single_token(seg_clean)
        if direct:
            matched_tokens.append(seg)
            if direct not in matched_codes:
                matched_codes.append(direct)
            continue

        # Check multi-word nationality phrases inside the segment (e.g. 'NOISE SOUTH AFRICAN')
        remaining = seg_clean
        seg_matched = False
        for phrase in _MULTI_WORD_ALIASES:
            pat = r'(?<!\w)' + re.escape(phrase) + r'(?!\w)'
            if re.search(pat, remaining):
                code = NATIONALITY_LOOKUP[phrase]
                matched_tokens.append(phrase)
                if code not in matched_codes:
                    matched_codes.append(code)
                remaining = re.sub(pat, ' ', remaining).strip()
                seg_matched = True

        # Check individual whitespace-separated tokens remaining
        for word in [w for w in remaining.split() if w]:
            w_clean = _clean_token(word)
            w_code = _lookup_single_token(w_clean)
            if w_code:
                matched_tokens.append(word)
                if w_code not in matched_codes:
                    matched_codes.append(w_code)
                seg_matched = True
            elif w_clean:
                noise_tokens.append(word)

        if not seg_matched and seg_clean not in noise_tokens and not remaining.split():
            noise_tokens.append(seg)

    if len(matched_codes) == 1:
        code = matched_codes[0]
        return {
            'original': original,
            'normalized_code': code,
            'canonical_name': ISO3_COUNTRY_NAMES.get(code, code),
            'status': 'RESOLVED',
            'matched_tokens': matched_tokens,
            'matched_codes': matched_codes,
            'noise_tokens': noise_tokens,
            'had_ocr_noise': bool(noise_tokens),
        }

    if len(matched_codes) > 1:
        return {
            'original': original,
            'normalized_code': None,
            'canonical_name': None,
            'status': 'CONFLICT',
            'matched_tokens': matched_tokens,
            'matched_codes': matched_codes,
            'noise_tokens': noise_tokens,
            'had_ocr_noise': bool(noise_tokens),
        }

    return {
        'original': original,
        'normalized_code': None,
        'canonical_name': None,
        'status': 'UNKNOWN',
        'matched_tokens': [],
        'matched_codes': [],
        'noise_tokens': noise_tokens or raw_segments,
        'had_ocr_noise': False,
    }


def compare_nationalities(visual_raw: str | None, mrz_raw: str | None) -> dict[str, Any]:
    """Compare visual OCR nationality against MRZ nationality using ISO 3166-1 alpha-3 normalization.

    Returns:
      result: 'PASS' | 'FAIL' | 'NEEDS_REVIEW' | 'INSUFFICIENT_EVIDENCE'
    """
    vis = normalize_nationality(visual_raw)
    mrz = normalize_nationality(mrz_raw)

    if vis['status'] == 'MISSING' or mrz['status'] == 'MISSING':
        missing_side = 'visual' if vis['status'] == 'MISSING' else 'MRZ'
        return {
            'result': 'INSUFFICIENT_EVIDENCE',
            'ocr_noise_warning': False,
            'visual': vis,
            'mrz': mrz,
            'explanation': f'Cannot compare visual and MRZ nationality because the {missing_side} value was not detected.',
        }

    if vis['status'] == 'CONFLICT':
        return {
            'result': 'FAIL',
            'ocr_noise_warning': vis['had_ocr_noise'],
            'visual': vis,
            'mrz': mrz,
            'explanation': (
                f'Visual nationality "{vis["original"]}" contains conflicting recognized nationality '
                f'values ({", ".join(vis["matched_codes"])}); requires manual review.'
            ),
        }

    if mrz['status'] == 'CONFLICT':
        return {
            'result': 'FAIL',
            'ocr_noise_warning': mrz['had_ocr_noise'],
            'visual': vis,
            'mrz': mrz,
            'explanation': (
                f'MRZ nationality "{mrz["original"]}" contains conflicting values; requires manual review.'
            ),
        }

    if vis['status'] == 'UNKNOWN' or mrz['status'] == 'UNKNOWN':
        return {
            'result': 'NEEDS_REVIEW',
            'ocr_noise_warning': False,
            'visual': vis,
            'mrz': mrz,
            'explanation': (
                f'Unable to confidently normalize visual nationality ("{vis["original"]}") '
                f'and/or MRZ nationality ("{mrz["original"]}"); manual review required.'
            ),
        }

    if vis['normalized_code'] == mrz['normalized_code']:
        noise_warn = vis['had_ocr_noise'] or mrz['had_ocr_noise']
        if noise_warn:
            noise_list = ', '.join(vis['noise_tokens'] + mrz['noise_tokens'])
            explanation = (
                f'Visual nationality "{vis["original"]}" normalized to {vis["canonical_name"]} '
                f'({vis["normalized_code"]}) and matches MRZ nationality "{mrz["original"]}" '
                f'({mrz["canonical_name"]}). OCR noise warning: unrecognized accompanying token(s) '
                f'[{noise_list}] ignored after unambiguous nationality match.'
            )
        else:
            explanation = (
                f'Visual nationality "{vis["original"]}" normalized to {vis["canonical_name"]} '
                f'({vis["normalized_code"]}) matches MRZ nationality "{mrz["original"]}" '
                f'({mrz["canonical_name"]}).'
            )
        return {
            'result': 'PASS',
            'ocr_noise_warning': noise_warn,
            'visual': vis,
            'mrz': mrz,
            'explanation': explanation,
        }

    return {
        'result': 'FAIL',
        'ocr_noise_warning': vis['had_ocr_noise'] or mrz['had_ocr_noise'],
        'visual': vis,
        'mrz': mrz,
        'explanation': (
            f'Inconsistency between visual nationality "{vis["original"]}" '
            f'(normalized: {vis["canonical_name"]} / {vis["normalized_code"]}) and '
            f'MRZ nationality "{mrz["original"]}" '
            f'(normalized: {mrz["canonical_name"]} / {mrz["normalized_code"]}); requires manual review.'
        ),
    }
