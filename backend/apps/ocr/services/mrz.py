"""ICAO 9303 Machine Readable Zone (MRZ) parser and check-digit validator.

Note: MRZ check-digit validation verifies internal structural consistency of the
MRZ text and does NOT prove document authenticity or absence of tampering.
"""

import re
from datetime import date

MRZ_WEIGHTS = (7, 3, 1)

MRZ_COUNTRY_NATIONALITY_MAP = {
    'IND': 'INDIAN',
    'USA': 'AMERICAN',
    'GBR': 'BRITISH',
    'CAN': 'CANADIAN',
    'AUS': 'AUSTRALIAN',
    'MYS': 'MALAYSIAN',
    'SGP': 'SINGAPOREAN',
    'ARE': 'EMIRATI',
    'DEU': 'GERMAN',
    'D': 'GERMAN',
    'FRA': 'FRENCH',
    'JPN': 'JAPANESE',
    'CHN': 'CHINESE',
    'KOR': 'SOUTH KOREAN',
    'PAK': 'PAKISTANI',
    'BGD': 'BANGLADESHI',
    'LKA': 'SRI LANKAN',
    'NPL': 'NEPALESE',
    'IDN': 'INDONESIAN',
    'THA': 'THAI',
    'PHL': 'FILIPINO',
    'NGA': 'NIGERIAN',
    'ZAF': 'SOUTH AFRICAN',
    'ITA': 'ITALIAN',
    'ESP': 'SPANISH',
    'NLD': 'DUTCH',
    'CHE': 'SWISS',
    'NZL': 'NEW ZEALANDER',
    'UTO': 'UTOPIAN',
}


def nationality_matches_mrz_code(visual_nationality: str, mrz_code: str) -> bool:
    """Compare a visual nationality string (e.g. 'INDIAN' or 'IND') against a 3-letter MRZ code."""
    vis = re.sub(r'[^A-Z]', '', str(visual_nationality or '').upper())
    code = re.sub(r'[^A-Z]', '', str(mrz_code or '').upper())
    if not vis or not code:
        return False
    if vis == code:
        return True
    mapped = MRZ_COUNTRY_NATIONALITY_MAP.get(code)
    if mapped and re.sub(r'[^A-Z]', '', mapped) == vis:
        return True
    # Support prefix match (e.g. INDIA vs IND) only when >= 3 chars and same ISO root
    if len(code) == 3 and vis.startswith(code) and len(vis) <= 8:
        return True
    return False


def _char_value(ch: str) -> int:
    if ch == '<':
        return 0
    if '0' <= ch <= '9':
        return ord(ch) - ord('0')
    if 'A' <= ch <= 'Z':
        return ord(ch) - ord('A') + 10
    return 0


def compute_mrz_check_digit(field: str) -> str:
    """Compute ICAO 9303 mod-10 check digit for an MRZ string using weights 7, 3, 1."""
    total = sum(_char_value(ch) * MRZ_WEIGHTS[idx % 3] for idx, ch in enumerate(field))
    return str(total % 10)


_MRZ_NUM_CONFUSIONS = str.maketrans({
    'O': '0',
    'Q': '0',
    'D': '0',
    'I': '1',
    'L': '1',
    'Z': '2',
    'S': '5',
    'G': '6',
    'B': '8',
})

_MRZ_ALPHA_CONFUSIONS = str.maketrans({
    '0': 'O',
    '1': 'I',
    '2': 'Z',
    '5': 'S',
    '6': 'G',
    '8': 'B',
})


def _norm_mrz_numeric(val: str) -> str:
    return str(val or '').upper().translate(_MRZ_NUM_CONFUSIONS)


def _norm_mrz_alpha(val: str) -> str:
    return str(val or '').upper().translate(_MRZ_ALPHA_CONFUSIONS)


def _normalize_mrz_line(text: str) -> str:
    return re.sub(r'[^A-Z0-9<]', '', str(text or '').upper())


def _trim_excess_fillers(line: str, target_len: int) -> str:
    """Safely trim or pad trailing '<' filler characters to ICAO target_len without shifting fields."""
    if len(line) == target_len:
        return line
    if len(line) > target_len and line[target_len:].replace('<', '') == '':
        return line[:target_len]
    if len(line) < target_len:
        return line.ljust(target_len, '<')
    # Collapse duplicate leading filler before country code (e.g. 'P<<IND<<' -> 'P<IND<') only if length > target_len
    collapsed = re.sub(r'^([PV])<{2,}([A-Z0-9]{3})', r'\1<\2', line)
    if len(collapsed) == target_len:
        return collapsed
    return line[:target_len] if collapsed[target_len:].replace('<', '') == '' else collapsed[:target_len]


def _looks_like_mrz_line(text: str) -> bool:
    raw = str(text or '').strip()
    if not raw:
        return False
    # Real ICAO MRZ lines never contain lowercase prose, colons, commas, or multiple prose words
    if any(ch in raw for ch in (':', ';', ',', '(', ')', '.')):
        return False
    if len(raw.split()) >= 4 and '<' not in raw:
        return False
    cleaned = _normalize_mrz_line(raw)
    if re.match(r'^[PV][A-Z<][A-Z0-9<]{3}[A-Z0-9<]*<<', cleaned) and len(cleaned) >= 18:
        return True
    if len(cleaned) < 26:
        return False
    has_fillers = '<<' in cleaned or cleaned.count('<') >= 3
    has_dates = bool(re.search(r'[0-9OIQDLSGB]{6}[0-9OIQDLSGB<][MFX<][0-9OIQDLSGB]{6}[0-9OIQDLSGB<]', cleaned))
    # Never classify plain uppercase visual text as MRZ without '<' fillers or MRZ date syntax
    return has_fillers or has_dates


def _parse_mrz_date(yymmdd: str, is_expiry: bool = False) -> str | None:
    if not re.match(r'^\d{6}$', yymmdd):
        return None
    yy = int(yymmdd[0:2])
    mm = int(yymmdd[2:4])
    dd = int(yymmdd[4:6])
    if not (1 <= mm <= 12 and 1 <= dd <= 31):
        return None
    current_yy = date.today().year % 100
    if is_expiry:
        year = 2000 + yy if yy <= current_yy + 30 else 1900 + yy
    else:
        year = 2000 + yy if yy <= current_yy else 1900 + yy
    try:
        parsed = date(year, mm, dd)
    except ValueError:
        return None
    return parsed.isoformat()


def _split_names(name_block: str) -> tuple[str, str, str]:
    parts = name_block.split('<<', 1)
    surname = parts[0].replace('<', ' ').strip()
    given_names = parts[1].replace('<', ' ').strip() if len(parts) > 1 else ''
    given_names = re.sub(r'\s+', ' ', given_names)
    surname = re.sub(r'\s+', ' ', surname)
    full_name = ' '.join(p for p in (given_names, surname) if p).strip()
    return surname, given_names, full_name


def _make_check_entry(field_name: str, expected: str, actual: str) -> dict:
    passed = expected == actual
    return {
        'field': field_name,
        'expected': expected,
        'actual': actual,
        'status': 'PASS' if passed else 'FAIL',
    }


def parse_mrz(lines: list[dict]) -> dict:
    """Detect and parse TD3, TD2, or TD1 MRZ lines from OCR output."""
    candidates = []
    for ln in lines:
        raw = ln.get('text', '')
        norm = _normalize_mrz_line(raw)
        if _looks_like_mrz_line(raw):
            candidates.append(
                {
                    'normalized': norm,
                    'raw': raw,
                    'confidence': ln.get('confidence', 0.0),
                    'page': ln.get('page', 1),
                }
            )

    if len(candidates) == 1:
        only = candidates[0]
        l_only = only['normalized']
        # Normalize 45-46 char OCR filler over-counts in optional data region (positions 28..-1) when all tail is '<'
        if 44 < len(l_only) <= 46 and re.match(r'^<{10,}$', l_only[28:-1]):
            l_only = l_only[:43] + l_only[-1]
        # Partial recovery: TD3 / MRV-A line 2 detected without readable line 1
        if len(l_only) == 44 and re.match(r'^[A-Z0-9<]{9}[0-9OIQDLSGB<][A-Z0-9<]{3}[0-9OIQDLSGB]{6}', l_only):
            partial = _parse_td3_line2_only(l_only, only)
            return partial
        return {
            'detected': False,
            'format': None,
            'valid': False,
            'incomplete': True,
            'checks': [],
            'raw_lines': [only['raw']],
        }

    if len(candidates) == 0:
        return {
            'detected': False,
            'format': None,
            'valid': False,
            'checks': [],
            'raw_lines': [],
        }

    # Prefer 2-line TD3 (Passports, 44 chars) or Visa MRV-A/B
    for i in range(len(candidates) - 1):
        l1 = candidates[i]['normalized']
        l2 = candidates[i + 1]['normalized']

        # TD3 Passport (starts with P; line 1 trailing < fillers may be clipped/doubled by OCR)
        if l1.startswith('P') and (len(l1) >= 28 or ('<<' in l1 and len(l1) >= 18)) and len(l2) >= 28:
            p1 = _trim_excess_fillers(l1, 44)
            if 44 < len(l2) <= 46 and re.match(r'^<{10,}$', l2[28:-1]):
                l2 = l2[:43] + l2[-1]
            if len(l2) != 44:
                # Still expose line 1 name fields for secondary visual cross-validation while keeping valid=False
                partial_country = p1[2:5].replace('<', '').strip() if len(p1) >= 5 else ''
                partial_sur, partial_given, partial_full = _split_names(p1[5:44]) if len(p1) >= 12 and '<<' in p1[5:] else ('', '', '')
                return {
                    'detected': True,
                    'format': 'TD3',
                    'malformed': True,
                    'valid': False,
                    'issuing_country': partial_country,
                    'surname': partial_sur,
                    'given_names': partial_given,
                    'full_name': partial_full,
                    'checks': [
                        {
                            'field': 'line_length',
                            'expected': '44',
                            'actual': str(len(l2)),
                            'status': 'FAIL',
                        }
                    ],
                    'raw_lines': [candidates[i]['raw'], candidates[i + 1]['raw']],
                    'normalized_lines': [p1, l2],
                    'check_digits': {'all_valid': False},
                    'confidence': min(candidates[i].get('confidence') or 0.0, candidates[i + 1].get('confidence') or 0.0),
                    'page': candidates[i].get('page', 1),
                }
            return _parse_td3(p1, l2, candidates[i], candidates[i + 1])

        # Visa MRV-A (44) / MRV-B (36)
        if l1.startswith('V') and (len(l1) >= 28 or ('<<' in l1 and len(l1) >= 18)) and len(l2) >= 28:
            target_len = 44 if max(len(l1), len(l2)) > 38 else 36
            p1 = _trim_excess_fillers(l1, target_len)
            if len(l2) != target_len:
                return {
                    'detected': True,
                    'format': f'MRV-{"A" if target_len == 44 else "B"}',
                    'malformed': True,
                    'valid': False,
                    'checks': [
                        {
                            'field': 'line_length',
                            'expected': str(target_len),
                            'actual': str(len(l2)),
                            'status': 'FAIL',
                        }
                    ],
                    'raw_lines': [candidates[i]['raw'], candidates[i + 1]['raw']],
                    'normalized_lines': [p1, l2],
                    'check_digits': {'all_valid': False},
                }
            return _parse_td2_or_visa(
                p1,
                l2,
                f'MRV-{"A" if target_len == 44 else "B"}',
                candidates[i],
                candidates[i + 1],
            )

    # TD1 3-line ID cards (30 chars each)
    if len(candidates) >= 3:
        for i in range(len(candidates) - 2):
            l1 = candidates[i]['normalized']
            l2 = candidates[i + 1]['normalized']
            l3 = candidates[i + 2]['normalized']
            if 28 <= len(l1) <= 32 and 28 <= len(l2) <= 32 and 26 <= len(l3) <= 32:
                if len(l1) != 30 or len(l2) != 30:
                    return {
                        'detected': True,
                        'format': 'TD1',
                        'malformed': True,
                        'valid': False,
                        'checks': [
                            {
                                'field': 'line_length',
                                'expected': '30',
                                'actual': f'{len(l1)}/{len(l2)}',
                                'status': 'FAIL',
                            }
                        ],
                        'raw_lines': [l1, l2, l3],
                        'check_digits': {'all_valid': False},
                    }
                return _parse_td1(
                    l1,
                    l2,
                    l3.ljust(30, '<')[:30],
                    candidates[i],
                    candidates[i + 1],
                    candidates[i + 2],
                )

    return {
        'detected': True,
        'format': 'MALFORMED',
        'malformed': True,
        'valid': False,
        'checks': [
            {
                'field': 'mrz_structure',
                'expected': 'Valid ICAO TD1/TD2/TD3 lines',
                'actual': 'Malformed MRZ lines',
                'status': 'FAIL',
            }
        ],
        'raw_lines': [c['raw'] for c in candidates],
        'check_digits': {'all_valid': False},
    }


def _parse_td3_line2_only(l2: str, m2: dict) -> dict:
    """Partial recovery when only TD3 line 2 (44 chars) was readable; never marks valid=True."""
    doc_num_raw = l2[0:9]
    doc_num_cd = _norm_mrz_numeric(l2[9])
    nationality = _norm_mrz_alpha(l2[10:13].replace('<', ''))
    dob_raw = _norm_mrz_numeric(l2[13:19])
    dob_cd = _norm_mrz_numeric(l2[19])
    sex = _norm_mrz_alpha(l2[20])
    exp_raw = _norm_mrz_numeric(l2[21:27])
    exp_cd = _norm_mrz_numeric(l2[27])
    personal_num = l2[28:42]
    personal_cd = l2[42]
    composite_cd = _norm_mrz_numeric(l2[43])

    norm_l2 = doc_num_raw + doc_num_cd + l2[10:13] + dob_raw + dob_cd + sex + exp_raw + exp_cd + personal_num + personal_cd + composite_cd
    doc_num_expected = compute_mrz_check_digit(doc_num_raw)
    dob_expected = compute_mrz_check_digit(dob_raw)
    exp_expected = compute_mrz_check_digit(exp_raw)
    composite_expected = compute_mrz_check_digit(norm_l2[0:10] + norm_l2[13:20] + norm_l2[21:43])

    checks = [
        {'field': 'line_1_presence', 'expected': 'TD3 Line 1 (44 chars)', 'actual': 'Missing/unreadable', 'status': 'FAIL'},
        _make_check_entry('document_number', doc_num_expected, doc_num_cd),
        _make_check_entry('date_of_birth', dob_expected, dob_cd),
        _make_check_entry('expiry_date', exp_expected, exp_cd),
        _make_check_entry('composite', composite_expected, composite_cd),
    ]
    return {
        'detected': True,
        'format': 'TD3_PARTIAL',
        'malformed': True,
        'incomplete': True,
        'valid': False,
        'ocr_normalized': norm_l2 != l2,
        'checks': checks,
        'raw_lines': [m2['raw']],
        'normalized_lines': [norm_l2],
        'document_number': doc_num_raw.replace('<', ''),
        'nationality': nationality,
        'nationality_name': MRZ_COUNTRY_NATIONALITY_MAP.get(nationality, ''),
        'date_of_birth': _parse_mrz_date(dob_raw, is_expiry=False),
        'date_of_birth_raw': dob_raw,
        'sex': '' if sex == '<' else sex,
        'expiry_date': _parse_mrz_date(exp_raw, is_expiry=True),
        'expiry_date_raw': exp_raw,
        'confidence': round(float(m2['confidence']), 2),
        'page': m2['page'],
        'check_digits': {
            'document_number_valid': doc_num_expected == doc_num_cd,
            'dob_valid': dob_expected == dob_cd,
            'expiry_valid': exp_expected == exp_cd,
            'composite_valid': composite_expected == composite_cd,
            'all_valid': False,
        },
    }


def _parse_td3(l1: str, l2: str, m1: dict, m2: dict) -> dict:
    doc_code = _norm_mrz_alpha(l1[0:2].replace('<', ''))
    issuing_country = _norm_mrz_alpha(l1[2:5].replace('<', ''))
    surname, given_names, full_name = _split_names(_norm_mrz_alpha(l1[5:44]))

    doc_num_raw = l2[0:9]
    doc_num_cd = _norm_mrz_numeric(l2[9])
    nationality = _norm_mrz_alpha(l2[10:13].replace('<', ''))
    dob_raw = _norm_mrz_numeric(l2[13:19])
    dob_cd = _norm_mrz_numeric(l2[19])
    sex = _norm_mrz_alpha(l2[20])
    exp_raw = _norm_mrz_numeric(l2[21:27])
    exp_cd = _norm_mrz_numeric(l2[27])
    personal_num = l2[28:42]
    personal_cd = l2[42]
    composite_cd = _norm_mrz_numeric(l2[43])

    norm_l2 = doc_num_raw + doc_num_cd + l2[10:13] + dob_raw + dob_cd + sex + exp_raw + exp_cd + personal_num + personal_cd + composite_cd
    doc_num_expected = compute_mrz_check_digit(doc_num_raw)
    dob_expected = compute_mrz_check_digit(dob_raw)
    exp_expected = compute_mrz_check_digit(exp_raw)
    composite_input = norm_l2[0:10] + norm_l2[13:20] + norm_l2[21:43]
    composite_expected = compute_mrz_check_digit(composite_input)

    checks = [
        _make_check_entry('document_number', doc_num_expected, doc_num_cd),
        _make_check_entry('date_of_birth', dob_expected, dob_cd),
        _make_check_entry('expiry_date', exp_expected, exp_cd),
    ]

    personal_has_data = bool(personal_num.replace('<', ''))
    if personal_has_data or personal_cd != '<':
        personal_expected = compute_mrz_check_digit(personal_num)
        checks.append(_make_check_entry('optional_data', personal_expected, _norm_mrz_numeric(personal_cd)))
        personal_valid = personal_expected == _norm_mrz_numeric(personal_cd)
    else:
        personal_valid = True

    checks.append(_make_check_entry('composite', composite_expected, composite_cd))

    doc_num_valid = doc_num_expected == doc_num_cd
    dob_valid = dob_expected == dob_cd
    exp_valid = exp_expected == exp_cd
    composite_valid = composite_expected == composite_cd

    malformed = not (re.match(r'^\d{6}$', dob_raw) and re.match(r'^\d{6}$', exp_raw))
    all_valid = bool(not malformed and all(c['status'] == 'PASS' for c in checks))

    return {
        'detected': True,
        'format': 'TD3',
        'malformed': malformed,
        'valid': all_valid,
        'ocr_normalized': (norm_l2 != l2) or (l1 != m1['normalized']),
        'checks': checks,
        'raw_lines': [m1['raw'], m2['raw']],
        'normalized_lines': [l1, norm_l2],
        'document_code': doc_code,
        'issuing_country': issuing_country,
        'surname': surname,
        'given_names': given_names,
        'full_name': full_name,
        'document_number': doc_num_raw.replace('<', ''),
        'nationality': nationality,
        'nationality_name': MRZ_COUNTRY_NATIONALITY_MAP.get(nationality, ''),
        'date_of_birth': _parse_mrz_date(dob_raw, is_expiry=False),
        'date_of_birth_raw': dob_raw,
        'sex': '' if sex == '<' else sex,
        'expiry_date': _parse_mrz_date(exp_raw, is_expiry=True),
        'expiry_date_raw': exp_raw,
        'confidence': round((m1['confidence'] + m2['confidence']) / 2.0, 2),
        'page': m1['page'],
        'check_digits': {
            'document_number_valid': doc_num_valid,
            'dob_valid': dob_valid,
            'expiry_valid': exp_valid,
            'composite_valid': composite_valid,
            'personal_number_valid': personal_valid,
            'all_valid': all_valid,
        },
    }


def _parse_td2_or_visa(l1: str, l2: str, fmt: str, m1: dict, m2: dict) -> dict:
    doc_code = l1[0:2].replace('<', '')
    issuing_country = l1[2:5].replace('<', '')
    surname, given_names, full_name = _split_names(l1[5:])

    doc_num_raw = l2[0:9]
    doc_num_cd = l2[9]
    nationality = l2[10:13].replace('<', '')
    dob_raw = l2[13:19]
    dob_cd = l2[19]
    sex = l2[20]
    exp_raw = l2[21:27]
    exp_cd = l2[27]

    doc_num_expected = compute_mrz_check_digit(doc_num_raw)
    dob_expected = compute_mrz_check_digit(dob_raw)
    exp_expected = compute_mrz_check_digit(exp_raw)

    checks = [
        _make_check_entry('document_number', doc_num_expected, doc_num_cd),
        _make_check_entry('date_of_birth', dob_expected, dob_cd),
        _make_check_entry('expiry_date', exp_expected, exp_cd),
    ]
    malformed = not (re.match(r'^\d{6}$', dob_raw) and re.match(r'^\d{6}$', exp_raw))
    all_valid = bool(not malformed and all(c['status'] == 'PASS' for c in checks))

    return {
        'detected': True,
        'format': fmt,
        'malformed': malformed,
        'valid': all_valid,
        'checks': checks,
        'raw_lines': [l1, l2],
        'document_code': doc_code,
        'issuing_country': issuing_country,
        'surname': surname,
        'given_names': given_names,
        'full_name': full_name,
        'document_number': doc_num_raw.replace('<', ''),
        'nationality': nationality,
        'nationality_name': MRZ_COUNTRY_NATIONALITY_MAP.get(nationality, ''),
        'date_of_birth': _parse_mrz_date(dob_raw, is_expiry=False),
        'date_of_birth_raw': dob_raw,
        'sex': '' if sex == '<' else sex,
        'expiry_date': _parse_mrz_date(exp_raw, is_expiry=True),
        'expiry_date_raw': exp_raw,
        'confidence': round((m1['confidence'] + m2['confidence']) / 2.0, 2),
        'page': m1['page'],
        'check_digits': {
            'document_number_valid': doc_num_expected == doc_num_cd,
            'dob_valid': dob_expected == dob_cd,
            'expiry_valid': exp_expected == exp_cd,
            'all_valid': all_valid,
        },
    }


def _parse_td1(l1: str, l2: str, l3: str, m1: dict, m2: dict, m3: dict) -> dict:
    doc_code = l1[0:2].replace('<', '')
    issuing_country = l1[2:5].replace('<', '')
    doc_num_raw = l1[5:14]
    doc_num_cd = l1[14]

    dob_raw = l2[0:6]
    dob_cd = l2[6]
    sex = l2[7]
    exp_raw = l2[8:14]
    exp_cd = l2[14]
    nationality = l2[15:18].replace('<', '')
    composite_cd = l2[29]

    surname, given_names, full_name = _split_names(l3)

    doc_num_expected = compute_mrz_check_digit(doc_num_raw)
    dob_expected = compute_mrz_check_digit(dob_raw)
    exp_expected = compute_mrz_check_digit(exp_raw)
    composite_input = l1[5:30] + l2[0:7] + l2[8:15] + l2[18:29]
    composite_expected = compute_mrz_check_digit(composite_input)

    checks = [
        _make_check_entry('document_number', doc_num_expected, doc_num_cd),
        _make_check_entry('date_of_birth', dob_expected, dob_cd),
        _make_check_entry('expiry_date', exp_expected, exp_cd),
        _make_check_entry('composite', composite_expected, composite_cd),
    ]
    malformed = not (re.match(r'^\d{6}$', dob_raw) and re.match(r'^\d{6}$', exp_raw))
    all_valid = bool(not malformed and all(c['status'] == 'PASS' for c in checks))

    return {
        'detected': True,
        'format': 'TD1',
        'malformed': malformed,
        'valid': all_valid,
        'checks': checks,
        'raw_lines': [l1, l2, l3],
        'document_code': doc_code,
        'issuing_country': issuing_country,
        'surname': surname,
        'given_names': given_names,
        'full_name': full_name,
        'document_number': doc_num_raw.replace('<', ''),
        'nationality': nationality,
        'nationality_name': MRZ_COUNTRY_NATIONALITY_MAP.get(nationality, ''),
        'date_of_birth': _parse_mrz_date(dob_raw, is_expiry=False),
        'date_of_birth_raw': dob_raw,
        'sex': '' if sex == '<' else sex,
        'expiry_date': _parse_mrz_date(exp_raw, is_expiry=True),
        'expiry_date_raw': exp_raw,
        'confidence': round((m1['confidence'] + m2['confidence'] + m3['confidence']) / 3.0, 2),
        'page': m1['page'],
        'check_digits': {
            'document_number_valid': doc_num_expected == doc_num_cd,
            'dob_valid': dob_expected == dob_cd,
            'expiry_valid': exp_expected == exp_cd,
            'composite_valid': composite_expected == composite_cd,
            'all_valid': all_valid,
        },
    }
