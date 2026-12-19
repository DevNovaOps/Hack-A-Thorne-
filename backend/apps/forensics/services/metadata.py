"""Image and PDF metadata forensic inspection service."""

import io
import json
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import pymupdf
from django.conf import settings
from PIL import ExifTags, Image

from apps.forensics.models import ForensicDetectionType, ForensicFindingStatus, ForensicSeverity

from .evidence import make_finding

KNOWN_EDITOR_PATTERNS = re.compile(
    r'\b(adobe\s*photoshop|photoshop|gimp|photopea|affinity\s*photo|canva|paint\.net|'
    r'pixelmator|snapseed|picsart|lightroom|coreldraw|illustrator|inkscape|fotor|facetune|meitu)\b',
    re.IGNORECASE,
)

_PDF_DATE_RE = re.compile(r'D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?')


def _parse_exif_datetime(val: str) -> datetime | None:
    if not val:
        return None
    cleaned = str(val).strip()
    for fmt in ('%Y:%m:%d %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y:%m:%d %H:%M:%S%z', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(cleaned[:19], fmt[:len(cleaned[:19])])
        except ValueError:
            continue
    return None


def _parse_pdf_datetime(val: str) -> datetime | None:
    if not val:
        return None
    m = _PDF_DATE_RE.search(str(val))
    if not m:
        return None
    try:
        year = int(m.group(1))
        month = int(m.group(2) or 1)
        day = int(m.group(3) or 1)
        hour = int(m.group(4) or 0)
        minute = int(m.group(5) or 0)
        sec = int(m.group(6) or 0)
        return datetime(year, month, day, hour, minute, sec)
    except ValueError:
        return None


def _run_exiftool_if_available(raw_bytes: bytes, suffix: str) -> tuple[dict, bool]:
    exiftool_cmd = str(getattr(settings, 'FORENSICS_EXIFTOOL_CMD', '') or '').strip()
    if not exiftool_cmd or not Path(exiftool_cmd).exists():
        return {}, False
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tf:
            tf.write(raw_bytes)
            tmp_path = tf.name
        proc = subprocess.run(
            [exiftool_cmd, '-json', '-n', tmp_path],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parsed = json.loads(proc.stdout)
            if isinstance(parsed, list) and parsed:
                return {k: str(v)[:180] for k, v in parsed[0].items() if k not in {'SourceFile', 'Directory'}}, True
    except Exception:
        return {}, False
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)
    return {}, False


def _sanitize_meta_value(value) -> str:
    if isinstance(value, bytes):
        return f'<{len(value)} bytes>'
    return str(value)[:180]


def analyze_metadata(raw_bytes: bytes, mime_type: str, original_filename: str = '') -> list[dict]:
    """Inspect image or PDF metadata without treating stripped metadata as proof of tampering."""
    suffix = Path(original_filename or '').suffix.lower() or (
        '.pdf' if mime_type == 'application/pdf' else '.jpg' if mime_type == 'image/jpeg' else '.png'
    )
    exiftool_data, exiftool_used = _run_exiftool_if_available(raw_bytes, suffix)

    if mime_type == 'application/pdf':
        return _analyze_pdf_metadata(raw_bytes, exiftool_data, exiftool_used)
    return _analyze_image_metadata(raw_bytes, mime_type, exiftool_data, exiftool_used)


def _analyze_image_metadata(raw_bytes: bytes, mime_type: str, exiftool_data: dict, exiftool_used: bool) -> list[dict]:
    exif_dict: dict[str, str] = {}
    info_dict: dict[str, str] = {}
    dimensions = {}
    has_icc = False
    mode = ''
    fmt = ''

    with Image.open(io.BytesIO(raw_bytes)) as img:
        fmt = img.format or ''
        mode = img.mode or ''
        dimensions = {'width': int(img.width), 'height': int(img.height)}
        has_icc = bool(img.info.get('icc_profile'))
        for key, val in (img.info or {}).items():
            if key in {'icc_profile', 'exif'}:
                continue
            info_dict[str(key)] = _sanitize_meta_value(val)

        exif_obj = img.getexif()
        if exif_obj:
            for tag_id, val in exif_obj.items():
                tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                exif_dict[str(tag_name)] = _sanitize_meta_value(val)

    software_candidates = [
        exif_dict.get('Software', ''),
        info_dict.get('Software', ''),
        exiftool_data.get('Software', ''),
        exiftool_data.get('CreatorTool', ''),
    ]
    software_combined = ' | '.join(s for s in software_candidates if s).strip()
    create_raw = exif_dict.get('DateTimeOriginal') or exif_dict.get('CreateDate') or exiftool_data.get('DateTimeOriginal') or ''
    mod_raw = exif_dict.get('DateTime') or exif_dict.get('ModifyDate') or exiftool_data.get('ModifyDate') or ''

    create_dt = _parse_exif_datetime(create_raw)
    mod_dt = _parse_exif_datetime(mod_raw)

    summary_payload = {
        'format': fmt,
        'mime_type': mime_type,
        'mode': mode,
        'dimensions': dimensions,
        'has_icc_profile': has_icc,
        'exif_tag_count': len(exif_dict),
        'info_tag_count': len(info_dict),
        'exiftool_used': exiftool_used,
        'metadata_status': 'PRESENT' if (exif_dict or info_dict or exiftool_data) else 'UNKNOWN',
        'software': software_combined or None,
        'created_timestamp': create_raw or None,
        'modified_timestamp': mod_raw or None,
        'exif_fields': {k: v for k, v in list(exif_dict.items())[:20]},
    }

    findings = []
    editor_match = KNOWN_EDITOR_PATTERNS.search(software_combined) if software_combined else None
    if editor_match:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.METADATA,
                status=ForensicFindingStatus.POTENTIAL_ANOMALY,
                severity=ForensicSeverity.MEDIUM,
                title=f'Image Editing Software Signature ({editor_match.group(1)})',
                description=(
                    f'Embedded metadata references editing software "{software_combined}". '
                    'Legitimate users sometimes crop or scan with image editors, so this indicator '
                    'warrants manual verification rather than an automatic fraud verdict.'
                ),
                algorithm_output=summary_payload,
                evidence_reference='metadata:Software',
            )
        )

    if create_dt and mod_dt and mod_dt < create_dt:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.METADATA,
                status=ForensicFindingStatus.POTENTIAL_ANOMALY,
                severity=ForensicSeverity.MEDIUM,
                title='Inconsistent Creation vs. Modification Timestamp',
                description=(
                    f'Modification timestamp ({mod_raw}) precedes original creation timestamp ({create_raw}). '
                    'Clock skew or metadata rewriting can cause this; inspect alongside visual evidence.'
                ),
                algorithm_output=summary_payload,
                evidence_reference='metadata:DateTime',
            )
        )

    if not findings:
        if not exif_dict and not exiftool_data:
            findings.append(
                make_finding(
                    detection_type=ForensicDetectionType.METADATA,
                    status=ForensicFindingStatus.NEEDS_REVIEW,
                    severity=ForensicSeverity.INFO,
                    title='Metadata Absent (UNKNOWN)',
                    description=(
                        'No EXIF metadata was embedded in this image. Missing metadata is treated as UNKNOWN '
                        '(not suspicious by itself), because scanners, browsers, and messaging apps routinely '
                        'strip EXIF tags. ExifTool status: '
                        f'{"used" if exiftool_used else "not installed"}.'
                    ),
                    algorithm_output=summary_payload,
                    evidence_reference='metadata:EXIF',
                )
            )
        else:
            findings.append(
                make_finding(
                    detection_type=ForensicDetectionType.METADATA,
                    status=ForensicFindingStatus.NO_ANOMALY_DETECTED,
                    severity=ForensicSeverity.INFO,
                    title='No Metadata Editing Indicators Found',
                    description=(
                        f'Inspected {len(exif_dict)} EXIF tag(s) and {len(info_dict)} container field(s) '
                        'with no known editing software signatures or reversed timestamps. '
                        'Metadata alone never proves document authenticity.'
                    ),
                    algorithm_output=summary_payload,
                    evidence_reference='metadata:EXIF',
                )
            )

    return findings


def _analyze_pdf_metadata(raw_bytes: bytes, exiftool_data: dict, exiftool_used: bool) -> list[dict]:
    eof_count = raw_bytes.count(b'%%EOF')
    with pymupdf.open(stream=raw_bytes, filetype='pdf') as doc:
        meta = doc.metadata or {}
        page_count = doc.page_count
        embedded_images = sum(len(doc[i].get_images()) for i in range(min(page_count, 10)))
        annot_count = sum(len(list(doc[i].annots() or [])) for i in range(min(page_count, 10)))

    creator = str(meta.get('creator') or '').strip()
    producer = str(meta.get('producer') or '').strip()
    create_raw = str(meta.get('creationDate') or '').strip()
    mod_raw = str(meta.get('modDate') or '').strip()
    create_dt = _parse_pdf_datetime(create_raw)
    mod_dt = _parse_pdf_datetime(mod_raw)

    software_combined = ' | '.join(s for s in (creator, producer, exiftool_data.get('Producer', '')) if s).strip()
    payload = {
        'mime_type': 'application/pdf',
        'page_count': int(page_count),
        'eof_marker_count': int(eof_count),
        'embedded_image_count': int(embedded_images),
        'annotation_count': int(annot_count),
        'exiftool_used': exiftool_used,
        'creator': creator or None,
        'producer': producer or None,
        'created_timestamp': create_raw or None,
        'modified_timestamp': mod_raw or None,
        'metadata_status': 'PRESENT' if any((creator, producer, create_raw, mod_raw)) else 'UNKNOWN',
    }

    findings = []
    editor_match = KNOWN_EDITOR_PATTERNS.search(software_combined) if software_combined else None
    if editor_match:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.METADATA,
                status=ForensicFindingStatus.POTENTIAL_ANOMALY,
                severity=ForensicSeverity.MEDIUM,
                title=f'PDF Editing Software Signature ({editor_match.group(1)})',
                description=(
                    f'PDF metadata references "{software_combined}". '
                    'While legitimate exports can use graphics tools, review document integrity visually.'
                ),
                algorithm_output=payload,
                evidence_reference='metadata:PDF',
            )
        )

    if eof_count > 1:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.METADATA,
                status=ForensicFindingStatus.NEEDS_REVIEW,
                severity=ForensicSeverity.LOW,
                title=f'Incremental PDF Updates Detected ({eof_count} revisions)',
                description=(
                    f'The PDF contains {eof_count} %%EOF markers, indicating one or more incremental saves '
                    '(common for e-signatures, form fills, or post-creation edits). Verify revision history manually.'
                ),
                algorithm_output=payload,
                evidence_reference='metadata:PDF_EOF',
            )
        )

    if create_dt and mod_dt and mod_dt < create_dt:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.METADATA,
                status=ForensicFindingStatus.POTENTIAL_ANOMALY,
                severity=ForensicSeverity.MEDIUM,
                title='Inconsistent PDF Timestamps',
                description=(
                    f'PDF modDate ({mod_raw}) precedes creationDate ({create_raw}). '
                    'Requires manual verification.'
                ),
                algorithm_output=payload,
                evidence_reference='metadata:PDF_DATES',
            )
        )

    if not findings:
        if payload['metadata_status'] == 'UNKNOWN':
            findings.append(
                make_finding(
                    detection_type=ForensicDetectionType.METADATA,
                    status=ForensicFindingStatus.NEEDS_REVIEW,
                    severity=ForensicSeverity.INFO,
                    title='PDF Metadata Absent (UNKNOWN)',
                    description='PDF metadata fields are empty. Missing metadata is treated as UNKNOWN, not suspicious by default.',
                    algorithm_output=payload,
                    evidence_reference='metadata:PDF',
                )
            )
        else:
            findings.append(
                make_finding(
                    detection_type=ForensicDetectionType.METADATA,
                    status=ForensicFindingStatus.NO_ANOMALY_DETECTED,
                    severity=ForensicSeverity.INFO,
                    title='No PDF Metadata Anomalies Found',
                    description=(
                        f'PDF metadata inspected ({page_count} page(s), {embedded_images} embedded image(s), '
                        f'{eof_count} revision marker(s)) with no editor signatures or reversed dates.'
                    ),
                    algorithm_output=payload,
                    evidence_reference='metadata:PDF',
                )
            )

    return findings
