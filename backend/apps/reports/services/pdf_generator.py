"""Enterprise-grade server-side PDF generator using ReportLab 4.x.

Consumes the EXACT same dictionary produced by `build_screening_report()` so the
web report, downloaded PDF, and JSON export remain 100% consistent.
Generates in memory (`BytesIO`) — never leaks private paths or writes persistent PII blobs.
"""

from __future__ import annotations

import io
import math
import re
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.graphics.shapes import Circle, Drawing, Path as RLPath, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image as RLImage,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

# Optional RTL shaping support (installed in requirements.txt)
try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display
except Exception:  # pragma: no cover
    arabic_reshaper = None
    bidi_get_display = None

# VeriShield AI Enterprise Palette (print-optimized light interior + navy executive accents)
NAVY = colors.HexColor('#0A1628')
CYAN = colors.HexColor('#0096C7')
ORANGE = colors.HexColor('#F97316')
SLATE = colors.HexColor('#475569')
SLATE_LIGHT = colors.HexColor('#F1F5F9')
BORDER = colors.HexColor('#CBD5E1')
TEXT = colors.HexColor('#0F172A')
MUTED = colors.HexColor('#64748B')
SUCCESS = colors.HexColor('#059669')
SUCCESS_BG = colors.HexColor('#ECFDF5')
WARN = colors.HexColor('#D97706')
WARN_BG = colors.HexColor('#FFFBEB')
DANGER = colors.HexColor('#DC2626')
DANGER_BG = colors.HexColor('#FEF2F2')
WHITE = colors.white

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
CONTENT_W = PAGE_W - 2 * MARGIN

# Unicode font registration state (cached per process)
_FONTS_INITIALIZED = False
_INDIC_FONT: str | None = None
_GUJARATI_FONT: str | None = None
_ARABIC_FONT: str | None = None

_ARABIC_RE = re.compile(r'([\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+(?:\s+[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+)*)')
_DEVANAGARI_RE = re.compile(r'([\u0900-\u097F]+)')
_GUJARATI_RE = re.compile(r'([\u0A80-\u0AFF]+)')


def _register_unicode_fonts() -> None:
    """Register host Unicode TTF/TTC fonts once per process for multilingual OCR values."""
    global _FONTS_INITIALIZED, _INDIC_FONT, _GUJARATI_FONT, _ARABIC_FONT
    if _FONTS_INITIALIZED:
        return
    _FONTS_INITIALIZED = True

    indic_candidates = [
        (r'C:\Windows\Fonts\Nirmala.ttc', 0, 'NirmalaUI'),
        ('/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf', None, 'NotoDeva'),
        ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', None, 'DejaVuSans'),
    ]
    for path_str, sub_idx, name in indic_candidates:
        if Path(path_str).is_file():
            try:
                if sub_idx is not None:
                    pdfmetrics.registerFont(TTFont(name, path_str, subfontIndex=sub_idx))
                else:
                    pdfmetrics.registerFont(TTFont(name, path_str))
                _INDIC_FONT = name
                if name == 'NirmalaUI':
                    _GUJARATI_FONT = name
                break
            except Exception:
                continue

    if _GUJARATI_FONT is None:
        guj_candidates = [
            (r'C:\Windows\Fonts\shruti.ttf', 'Shruti'),
            ('/usr/share/fonts/truetype/noto/NotoSansGujarati-Regular.ttf', 'NotoGujarati'),
        ]
        for path_str, name in guj_candidates:
            if Path(path_str).is_file():
                try:
                    pdfmetrics.registerFont(TTFont(name, path_str))
                    _GUJARATI_FONT = name
                    break
                except Exception:
                    continue

    arabic_candidates = [
        (r'C:\Windows\Fonts\arial.ttf', 'ArialUni'),
        (r'C:\Windows\Fonts\tahoma.ttf', 'TahomaUni'),
        ('/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf', 'NotoArabic'),
        ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 'DejaVuSansAra'),
    ]
    for path_str, name in arabic_candidates:
        if Path(path_str).is_file():
            try:
                pdfmetrics.registerFont(TTFont(name, path_str))
                _ARABIC_FONT = name
                break
            except Exception:
                continue


def get_registered_unicode_fonts() -> dict[str, str | None]:
    """Return currently active Unicode font names (useful for diagnostics and tests)."""
    _register_unicode_fonts()
    return {
        'indic_devanagari': _INDIC_FONT,
        'gujarati': _GUJARATI_FONT,
        'arabic_latin': _ARABIC_FONT,
    }


def _esc(val: Any) -> str:
    return escape(str(val if val is not None else ''))


def _reshape_arabic(segment: str) -> str:
    if arabic_reshaper is not None and bidi_get_display is not None:
        try:
            return bidi_get_display(arabic_reshaper.reshape(segment))
        except Exception:
            return segment
    return segment


def _esc_unicode(val: Any) -> str:
    """Safely XML-escape text and wrap Devanagari, Gujarati, and RTL Arabic runs in Unicode fonts."""
    _register_unicode_fonts()
    raw = str(val if val is not None else '')
    if not raw or all(ord(ch) < 128 for ch in raw):
        return escape(raw)

    # Split into script chunks so mixed English + Hindi/Gujarati/Arabic phrases render cleanly
    token_re = re.compile(
        r'([\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+(?:\s+[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+)*|'
        r'[\u0900-\u097F]+|'
        r'[\u0A80-\u0AFF]+)'
    )
    out: list[str] = []
    for part in token_re.split(raw):
        if not part:
            continue
        if _ARABIC_RE.fullmatch(part) and _ARABIC_FONT:
            shaped = _reshape_arabic(part)
            out.append(f'<font name="{_ARABIC_FONT}">{escape(shaped)}</font>')
        elif _DEVANAGARI_RE.fullmatch(part) and _INDIC_FONT:
            out.append(f'<font name="{_INDIC_FONT}">{escape(part)}</font>')
        elif _GUJARATI_RE.fullmatch(part) and _GUJARATI_FONT:
            out.append(f'<font name="{_GUJARATI_FONT}">{escape(part)}</font>')
        elif any(ord(ch) >= 128 for ch in part) and _ARABIC_FONT:
            out.append(f'<font name="{_ARABIC_FONT}">{escape(part)}</font>')
        else:
            out.append(escape(part))
    return ''.join(out)


def _risk_colors(classification: str) -> tuple[colors.Color, colors.Color]:
    c = str(classification or '').upper()
    if c == 'LOW':
        return SUCCESS, SUCCESS_BG
    if c == 'MODERATE':
        return WARN, WARN_BG
    if c == 'HIGH':
        return ORANGE, colors.HexColor('#FFF7ED')
    if c == 'CRITICAL':
        return DANGER, DANGER_BG
    return SLATE, SLATE_LIGHT


def _status_fg(status: str) -> colors.Color:
    s = str(status or '').upper()
    if s in ('COMPLETED', 'PASS', 'PASSED', 'LOW', 'APPROVED', 'NO_ANOMALY_DETECTED', 'GOOD'):
        return SUCCESS
    if s in (
        'PARTIALLY_COMPLETED', 'PARTIAL', 'WARNING', 'NEEDS_REVIEW', 'MODERATE',
        'PENDING', 'ESCALATED', 'DEGRADED', 'DEGRADED (USABLE)', 'UNCALIBRATED',
        'NOT VERIFIED — STATIC IMAGE', 'NOT_VERIFIED', 'ADVISORY',
        'COMPLETED_WITH_WARNING', 'ABOVE MATCH THRESHOLD',
    ):
        return WARN
    if s in ('FAILED', 'FAIL', 'HIGH', 'CRITICAL', 'REJECTED', 'POTENTIAL_ANOMALY', 'BELOW MATCH THRESHOLD', 'MISSING'):
        return DANGER
    return SLATE


def _shield_logo(size: float = 34) -> Drawing:
    """Clean vector VeriShield AI shield emblem for cover page."""
    d = Drawing(size, size)
    pts = [
        size * 0.50, size * 0.96,
        size * 0.90, size * 0.80,
        size * 0.84, size * 0.34,
        size * 0.50, size * 0.04,
        size * 0.16, size * 0.34,
        size * 0.10, size * 0.80,
    ]
    d.add(Polygon(pts, fillColor=CYAN, strokeColor=WHITE, strokeWidth=1.4))
    inner = [
        size * 0.50, size * 0.84,
        size * 0.78, size * 0.72,
        size * 0.73, size * 0.38,
        size * 0.50, size * 0.16,
        size * 0.27, size * 0.38,
        size * 0.22, size * 0.72,
    ]
    d.add(Polygon(inner, fillColor=NAVY, strokeColor=CYAN, strokeWidth=0.6))
    p = RLPath(strokeColor=ORANGE, strokeWidth=2.2, fillColor=None, strokeLineCap=1, strokeLineJoin=1)
    p.moveTo(size * 0.34, size * 0.50)
    p.lineTo(size * 0.46, size * 0.38)
    p.lineTo(size * 0.68, size * 0.62)
    d.add(p)
    return d


def _risk_gauge_drawing(risk_index: float | None, classification: str, width: float = 190, height: float = 108) -> Drawing:
    """Vector semicircular risk gauge drawing."""
    d = Drawing(width, height)
    cx, cy, r = width / 2.0, 22.0, 66.0
    fg, _ = _risk_colors(classification)

    track = RLPath(strokeColor=colors.HexColor('#E2E8F0'), strokeWidth=13, fillColor=None, strokeLineCap=1)
    steps = 40
    for i in range(steps + 1):
        ang = math.pi - (math.pi * i / steps)
        x = cx + r * math.cos(ang)
        y = cy + r * math.sin(ang)
        if i == 0:
            track.moveTo(x, y)
        else:
            track.lineTo(x, y)
    d.add(track)

    if risk_index is not None:
        frac = max(0.0, min(1.0, float(risk_index) / 100.0))
        val_steps = max(1, int(round(steps * frac)))
        arc = RLPath(strokeColor=fg, strokeWidth=13, fillColor=None, strokeLineCap=1)
        for i in range(val_steps + 1):
            ang = math.pi - (math.pi * (frac * i / val_steps))
            x = cx + r * math.cos(ang)
            y = cy + r * math.sin(ang)
            if i == 0:
                arc.moveTo(x, y)
            else:
                arc.lineTo(x, y)
        d.add(arc)
        score_text = f'{float(risk_index):.1f}'
    else:
        score_text = 'N/A'

    d.add(String(cx, cy + 20, score_text, fontName='Helvetica-Bold', fontSize=23, fillColor=NAVY, textAnchor='middle'))
    d.add(String(cx, cy + 4, '/ 100 RISK INDEX' if risk_index is not None else 'NO ELIGIBLE DATA', fontName='Helvetica', fontSize=6.6, fillColor=MUTED, textAnchor='middle'))
    d.add(String(cx - r, cy - 16, '0', fontName='Helvetica', fontSize=7, fillColor=MUTED, textAnchor='middle'))
    d.add(String(cx + r, cy - 16, '100', fontName='Helvetica', fontSize=7, fillColor=MUTED, textAnchor='middle'))
    return d


def _coverage_bar_drawing(coverage_pct: float, width: float = 230, height: float = 22) -> Drawing:
    d = Drawing(width, height)
    frac = max(0.0, min(1.0, float(coverage_pct) / 100.0))
    d.add(Rect(0, 6, width, 10, rx=5, ry=5, fillColor=colors.HexColor('#E2E8F0'), strokeColor=None))
    if frac > 0:
        d.add(Rect(0, 6, max(10, width * frac), 10, rx=5, ry=5, fillColor=CYAN, strokeColor=None))
    d.add(Circle(max(5, min(width - 5, width * frac)), 11, 3.2, fillColor=ORANGE, strokeColor=WHITE, strokeWidth=0.6))
    return d


def _module_completeness_chart(pipeline: list[dict[str, Any]], width: float = CONTENT_W, height: float = 42) -> Drawing:
    """Compact grayscale-readable 8-stage pipeline status strip with short status labels."""
    d = Drawing(width, height)
    n = max(1, len(pipeline))
    gap = 4.0
    box_w = (width - gap * (n - 1)) / n
    code_map = {
        'COMPLETED': ('DONE', SUCCESS, SUCCESS_BG),
        'PARTIALLY_COMPLETED': ('PART', WARN, WARN_BG),
        'PENDING': ('PEND', WARN, WARN_BG),
        'FAILED': ('FAIL', DANGER, DANGER_BG),
        'INSUFFICIENT_EVIDENCE': ('INSF', SLATE, SLATE_LIGHT),
        'NOT_STARTED': ('N/R', SLATE, SLATE_LIGHT),
    }
    for i, stg in enumerate(pipeline):
        x = i * (box_w + gap)
        raw_status = str(stg.get('status') or 'NOT_STARTED').upper()
        short_lbl, fg, bg = code_map.get(raw_status, ('N/R', SLATE, SLATE_LIGHT))
        d.add(Rect(x, 6, box_w, 30, rx=3, ry=3, fillColor=bg, strokeColor=fg, strokeWidth=0.9))
        d.add(String(x + box_w / 2, 24, f"S{stg.get('stage', i + 1)}", fontName='Helvetica-Bold', fontSize=7, fillColor=NAVY, textAnchor='middle'))
        d.add(String(x + box_w / 2, 13, short_lbl, fontName='Helvetica-Bold', fontSize=6.8, fillColor=fg, textAnchor='middle'))
    d.add(String(0, 0, 'Legend: DONE = Completed  |  PART = Partial / Warnings  |  PEND = Pending  |  FAIL = Failed  |  INSF = Insufficient  |  N/R = Not Run', fontName='Helvetica', fontSize=6.0, fillColor=MUTED))
    return d


def _component_contribution_chart(components: list[dict[str, Any]], width: float = CONTENT_W, height: float = 108) -> Drawing:
    """Horizontal bar chart showing actual component risk score (0–100) and weighted contribution."""
    d = Drawing(width, height)
    if not components:
        d.add(String(width / 2, height / 2, 'No component breakdown available', fontName='Helvetica', fontSize=8, fillColor=MUTED, textAnchor='middle'))
        return d

    label_w = 152.0
    value_w = 110.0
    bar_x = label_w
    bar_max_w = max(80.0, width - label_w - value_w)
    row_h = 20.0
    top_y = height - 18.0

    # Title on left, Legend right-aligned to prevent any horizontal collision
    d.add(String(0, height - 10, 'COMPONENT SCORE (0–100) & CONTRIBUTION', fontName='Helvetica-Bold', fontSize=7.0, fillColor=NAVY))
    leg_x = width - 134.0
    d.add(Rect(leg_x, height - 11, 8, 6, fillColor=CYAN, strokeColor=None))
    d.add(String(leg_x + 11, height - 10, 'Raw Score', fontName='Helvetica', fontSize=6.2, fillColor=MUTED))
    d.add(Rect(leg_x + 56, height - 11, 8, 6, fillColor=ORANGE, strokeColor=None))
    d.add(String(leg_x + 67, height - 10, 'Weighted Contrib.', fontName='Helvetica', fontSize=6.2, fillColor=MUTED))

    for i, c in enumerate(components[:4]):
        y = top_y - (i + 1) * row_h + 4
        lbl = str(c.get('label') or c.get('component') or '')[:30]
        wt = int(round(float(c.get('configured_weight') or 0) * 100))
        eligible = bool(c.get('eligible'))
        score = float(c.get('score') or 0) if eligible and c.get('score') is not None else 0.0
        contrib = float(c.get('weighted_contribution') or 0) if eligible and c.get('weighted_contribution') is not None else 0.0
        state = str(c.get('coverage_state') or '').upper()

        d.add(String(0, y + 3, f'{lbl} ({wt}%)', fontName='Helvetica-Bold', fontSize=6.8, fillColor=NAVY))
        d.add(Rect(bar_x, y + 1, bar_max_w, 9, rx=2, ry=2, fillColor=colors.HexColor('#E2E8F0'), strokeColor=BORDER, strokeWidth=0.35))
        if eligible:
            sw = max(0.0, min(bar_max_w, bar_max_w * (score / 100.0)))
            cw = max(0.0, min(bar_max_w, bar_max_w * (contrib / 100.0)))
            if sw > 0:
                d.add(Rect(bar_x, y + 1, max(3.0, sw), 9, rx=1.5, ry=1.5, fillColor=CYAN, strokeColor=None))
            if cw > 0:
                d.add(Rect(bar_x, y + 1, max(3.0, cw), 4.2, rx=1.0, ry=1.0, fillColor=ORANGE, strokeColor=None))
            tag = 'PARTIAL' if state == 'PARTIAL' else 'FULL'
            d.add(String(bar_x + bar_max_w + 6, y + 3, f'{score:.1f}  |  +{contrib:.1f}  [{tag}]', fontName='Helvetica', fontSize=6.5, fillColor=TEXT))
        else:
            d.add(String(bar_x + bar_max_w + 6, y + 3, 'N/A  |  EXCLUDED', fontName='Helvetica', fontSize=6.5, fillColor=MUTED))

    # 0 / 50 / 100 axis ticks
    axis_y = 6.0
    for tick in (0, 50, 100):
        tx = bar_x + bar_max_w * (tick / 100.0)
        d.add(String(tx, axis_y, str(tick), fontName='Helvetica', fontSize=6, fillColor=MUTED, textAnchor='middle'))
    return d


def _build_thumbnail_grid(thumbnails: list[dict[str, Any]], st: dict) -> Table | None:
    """Safely render private forensic overlay thumbnails in a clean 2-column grid (preserving aspect ratio)."""
    if not thumbnails:
        return None
    max_w_pt = (CONTENT_W / 2.0) - 10 * mm
    max_h_pt = 46 * mm
    cells: list[Any] = []
    for item in thumbnails[:4]:
        raw = item.get('bytes')
        label = item.get('label', 'Forensic Overlay')
        if not raw:
            continue
        try:
            with PILImage.open(io.BytesIO(raw)) as pil_im:
                iw, ih = pil_im.size
                if iw <= 0 or ih <= 0:
                    continue
                # Downscale to compact RGB PNG in memory if very large so PDF stays fast and crisp
                if max(iw, ih) > 900:
                    pil_im = pil_im.convert('RGB')
                    pil_im.thumbnail((900, 900))
                    iw, ih = pil_im.size
                    out_buf = io.BytesIO()
                    pil_im.save(out_buf, format='JPEG', quality=85)
                    img_buf = io.BytesIO(out_buf.getvalue())
                else:
                    img_buf = io.BytesIO(raw)
            scale = min(max_w_pt / float(iw), max_h_pt / float(ih))
            draw_w = iw * scale
            draw_h = ih * scale
            rl_img = RLImage(img_buf, width=draw_w, height=draw_h)
            cells.append([rl_img, Spacer(1, 1.5 * mm), Paragraph(_esc(label), st['thumb_cap'])])
        except Exception:
            continue

    if not cells:
        return None
    rows: list[list[Any]] = []
    for i in range(0, len(cells), 2):
        left = cells[i]
        right = cells[i + 1] if i + 1 < len(cells) else ''
        rows.append([left, right])

    grid = Table(rows, colWidths=[CONTENT_W / 2.0, CONTENT_W / 2.0])
    grid.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
        ('BACKGROUND', (0, 0), (-1, -1), SLATE_LIGHT),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]))
    return grid


class _NumberedCanvas(canvas.Canvas):
    """Two-pass canvas emitting running `Page X of Y` footers on interior pages."""

    def __init__(self, *args, report_meta: dict[str, Any] | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._report_meta = report_meta or {}

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int):
        page_num = self._pageNumber
        if page_num == 1:
            self.setFont('Helvetica', 7.2)
            self.setFillColor(MUTED)
            self.drawCentredString(
                PAGE_W / 2,
                10 * mm,
                f"CONFIDENTIAL — {self._report_meta.get('confidentiality', 'AUTHORIZED PERSONNEL ONLY')}  |  v{self._report_meta.get('report_version', 1)}  |  Page 1 of {total_pages}",
            )
            return

        self.saveState()
        self.setStrokeColor(CYAN)
        self.setLineWidth(1.2)
        self.line(MARGIN, PAGE_H - 13 * mm, PAGE_W - MARGIN, PAGE_H - 13 * mm)
        self.setFont('Helvetica-Bold', 8)
        self.setFillColor(NAVY)
        self.drawString(MARGIN, PAGE_H - 11.2 * mm, 'VERISHIELD AI')
        self.setFont('Helvetica', 7.3)
        self.setFillColor(MUTED)
        self.drawString(MARGIN + 26 * mm, PAGE_H - 11.2 * mm, 'Document & Identity Screening Report')
        self.drawRightString(
            PAGE_W - MARGIN,
            PAGE_H - 11.2 * mm,
            f"Case: {self._report_meta.get('case_number', '')}  |  {self._report_meta.get('report_id', '')}  |  v{self._report_meta.get('report_version', 1)}",
        )

        self.setStrokeColor(BORDER)
        self.setLineWidth(0.5)
        self.line(MARGIN, 13 * mm, PAGE_W - MARGIN, 13 * mm)
        self.setFont('Helvetica', 7.0)
        self.setFillColor(MUTED)
        self.drawString(MARGIN, 9.5 * mm, 'RESTRICTED — Explainable screening aid; final authority rests with authorized officers.')
        self.drawRightString(PAGE_W - MARGIN, 9.5 * mm, f'Page {page_num} of {total_pages}')
        self.restoreState()


def _styles():
    base = getSampleStyleSheet()
    return {
        'h_section': ParagraphStyle('HSection', parent=base['Heading2'], fontName='Helvetica-Bold', fontSize=11.2, textColor=NAVY, spaceBefore=8, spaceAfter=4, leading=14),
        'sub': ParagraphStyle('Sub', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=8.2, textColor=CYAN, spaceBefore=4, spaceAfter=2, leading=11, keepWithNext=True),
        'body': ParagraphStyle('Body', parent=base['Normal'], fontName='Helvetica', fontSize=8.1, textColor=TEXT, leading=11.2),
        'small': ParagraphStyle('Small', parent=base['Normal'], fontName='Helvetica', fontSize=7.2, textColor=MUTED, leading=9.8),
        'th': ParagraphStyle('TH', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=7.2, textColor=WHITE, leading=9.4),
        'td': ParagraphStyle('TD', parent=base['Normal'], fontName='Helvetica', fontSize=7.3, textColor=TEXT, leading=9.8),
        'td_bold': ParagraphStyle('TDBold', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=7.3, textColor=NAVY, leading=9.8),
        'kpi_label': ParagraphStyle('KpiLabel', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=6.8, textColor=MUTED, alignment=TA_CENTER, leading=9.5, spaceAfter=3),
        'kpi_hero': ParagraphStyle('KpiHero', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=20, textColor=NAVY, alignment=TA_CENTER, leading=24),
        'kpi_value': ParagraphStyle('KpiValue', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=12, textColor=NAVY, alignment=TA_CENTER, leading=15.5),
        'sev_label': ParagraphStyle('SevLabel', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=6.6, textColor=MUTED, alignment=TA_CENTER, leading=8.5, spaceAfter=2),
        'sev_value': ParagraphStyle('SevValue', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=13.5, textColor=NAVY, alignment=TA_CENTER, leading=17),
        'rec_label': ParagraphStyle('RecLabel', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=6.7, textColor=MUTED, leading=8.8, spaceAfter=1.5),
        'rec_title': ParagraphStyle('RecTitle', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=10.2, textColor=NAVY, leading=13),
        'right': ParagraphStyle('Right', parent=base['Normal'], fontName='Helvetica', fontSize=7.1, textColor=MUTED, alignment=TA_RIGHT, leading=9.5),
        'cover_title': ParagraphStyle('CoverTitle', parent=base['Title'], fontName='Helvetica-Bold', fontSize=24, textColor=WHITE, leading=28, alignment=TA_LEFT),
        'cover_sub': ParagraphStyle('CoverSub', parent=base['Normal'], fontName='Helvetica', fontSize=10.5, textColor=colors.HexColor('#CBD5E1'), leading=14.5, alignment=TA_LEFT),
        'thumb_cap': ParagraphStyle('ThumbCap', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=6.7, textColor=NAVY, alignment=TA_CENTER, leading=8.8),
        'warn_box': ParagraphStyle('WarnBox', parent=base['Normal'], fontName='Helvetica', fontSize=7.2, textColor=colors.HexColor('#92400E'), leading=9.8),
    }


def _std_table(headers: list[str], rows: list[list[Any]], col_widths: list[float], st: dict) -> Table:
    data = [[Paragraph(_esc(h), st['th']) for h in headers]]
    data.extend(rows)
    tbl = Table(data, colWidths=col_widths, repeatRows=1, splitByRow=1)
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, SLATE_LIGHT]),
        ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4.5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4.5),
        ('TOPPADDING', (0, 0), (-1, -1), 3.6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3.6),
    ]))
    return tbl


def _section_heading(num: str, title: str, st: dict) -> Table:
    t = Table(
        [[Paragraph(f'<font color="#0096C7">{_esc(num)}</font>&nbsp;&nbsp;{_esc(title.upper())}', st['h_section'])]],
        colWidths=[CONTENT_W],
    )
    t.setStyle(TableStyle([
        ('LINEBELOW', (0, 0), (-1, -1), 1.0, CYAN),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
    ]))
    return t


def generate_screening_report_pdf(
    report: dict[str, Any],
    *,
    forensic_thumbnails: list[dict[str, Any]] | None = None,
) -> bytes:
    """Render an enterprise multi-page PDF strictly from a `build_screening_report()` dict."""
    _register_unicode_fonts()

    meta = report.get('metadata') or {}
    exec_sum = report.get('executive_summary') or {}
    subj = report.get('subject_document') or {}
    pipeline = report.get('pipeline') or []
    ocr = report.get('ocr') or {}
    val = report.get('validation') or {}
    forensics = report.get('forensics') or {}
    bio = report.get('biometrics') or {}
    risk = report.get('risk_assessment') or {}
    decision = report.get('officer_decision') or {}
    audit_trail = report.get('audit_trail') or []
    limitations = report.get('limitations') or []

    st = _styles()
    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=18 * mm,
        bottomMargin=17 * mm,
        title=f"VeriShield Screening Report — {meta.get('case_number', '')} v{meta.get('report_version', 1)}",
        author='VeriShield AI',
        subject='Document & Identity Screening Report',
    )
    cover_frame = Frame(MARGIN, 18 * mm, CONTENT_W, PAGE_H - 32 * mm, id='cover', leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    body_frame = Frame(MARGIN, 17 * mm, CONTENT_W, PAGE_H - 36 * mm, id='body', leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([
        PageTemplate(id='Cover', frames=[cover_frame]),
        PageTemplate(id='Interior', frames=[body_frame]),
    ])

    story: list[Any] = []

    # ===================== PAGE 1: COVER PAGE =====================
    hero_tbl = Table(
        [[_shield_logo(48), Paragraph('<b>VERISHIELD AI</b><br/><font size="8.5" color="#7DD3FC">AI-BASED FAKE IDENTITY &amp; DOCUMENT SCREENING</font>', st['cover_sub'])]],
        colWidths=[22 * mm, CONTENT_W - 22 * mm],
    )
    hero_tbl.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
    ]))

    cover_banner = Table(
        [
            [hero_tbl],
            [Spacer(1, 14 * mm)],
            [Paragraph('SCREENING<br/>ASSESSMENT REPORT', st['cover_title'])],
            [Spacer(1, 4 * mm)],
            [Paragraph('Multi-module explainable document verification, forensic tampering analysis, biometric comparison, and composite risk summary.', st['cover_sub'])],
        ],
        colWidths=[CONTENT_W],
    )
    cover_banner.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), NAVY),
        ('LINEBELOW', (0, -1), (-1, -1), 4, ORANGE),
        ('LEFTPADDING', (0, 0), (-1, -1), 14 * mm),
        ('RIGHTPADDING', (0, 0), (-1, -1), 14 * mm),
        ('TOPPADDING', (0, 0), (0, 0), 16 * mm),
        ('BOTTOMPADDING', (0, -1), (-1, -1), 16 * mm),
    ]))
    story.append(cover_banner)
    story.append(Spacer(1, 10 * mm))

    r_idx = exec_sum.get('risk_index')
    r_cls = str(exec_sum.get('numerical_risk_category') or exec_sum.get('risk_classification') or 'INSUFFICIENT_EVIDENCE')
    r_fg, r_bg = _risk_colors(r_cls)
    score_str = f'{r_idx:.1f} / 100' if r_idx is not None else 'N/A'
    cover_risk = Table(
        [[
            [Paragraph('COMPOSITE RISK INDEX', st['kpi_label']), Paragraph(f'<font color="{r_fg.hexval()}">{_esc(score_str)}</font>', st['kpi_hero'])],
            [Paragraph('NUMERICAL RISK CATEGORY', st['kpi_label']), Paragraph(f'<font color="{r_fg.hexval()}">{_esc(r_cls.replace("_", " "))}</font>', st['kpi_value'])],
            [Paragraph('EVIDENCE COVERAGE', st['kpi_label']), Paragraph(f'{float(exec_sum.get("evidence_coverage") or 0):.1f}%', st['kpi_value'])],
        ]],
        colWidths=[CONTENT_W / 3] * 3,
    )
    cover_risk.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), r_bg),
        ('BOX', (0, 0), (-1, -1), 1, r_fg),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 11),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 11),
    ]))
    story.append(cover_risk)

    if meta.get('is_stale'):
        story.append(Spacer(1, 4 * mm))
        stale_txt = '<br/>'.join(f'• {_esc(rsn)}' for rsn in (meta.get('stale_reasons') or ['Underlying evidence or scoring methodology changed since this assessment.']))
        story.append(Table(
            [[Paragraph(f'<b>OUTDATED / STALE REPORT NOTICE</b><br/>{stale_txt}', st['warn_box'])]],
            colWidths=[CONTENT_W],
            style=TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), WARN_BG),
                ('BOX', (0, 0), (-1, -1), 0.8, WARN),
                ('PADDING', (0, 0), (-1, -1), 7),
            ]),
        ))

    story.append(Spacer(1, 5.5 * mm))

    content_hash = str(meta.get('content_sha256') or '')
    cover_meta_rows = [
        [Paragraph('<b>Report ID</b>', st['td_bold']), Paragraph(_esc(meta.get('report_id')), st['td'])],
        [Paragraph('<b>Case Number</b>', st['td_bold']), Paragraph(_esc(meta.get('case_number')), st['td'])],
        [Paragraph('<b>Screening ID</b>', st['td_bold']), Paragraph(_esc(meta.get('screening_id')), st['td'])],
        [Paragraph('<b>Document Type</b>', st['td_bold']), Paragraph(_esc(meta.get('document_type')), st['td'])],
        [Paragraph('<b>Report Generation Status</b>', st['td_bold']), Paragraph(_esc(str(meta.get('report_generation_status') or 'GENERATED').replace('_', ' ')), st['td'])],
        [Paragraph('<b>Screening Assessment Status</b>', st['td_bold']), Paragraph(_esc(str(meta.get('screening_assessment_status') or meta.get('overall_status', '')).replace('_', ' ')), st['td'])],
        [Paragraph('<b>Risk Calculation Status</b>', st['td_bold']), Paragraph(_esc(str(meta.get('risk_calculation_status') or '—').replace('_', ' ')), st['td'])],
        [Paragraph('<b>Officer Decision Status</b>', st['td_bold']), Paragraph(_esc(str(meta.get('officer_decision_status') or decision.get('decision', 'PENDING')).replace('_', ' ')), st['td'])],
        [Paragraph('<b>Report Version &amp; File</b>', st['td_bold']), Paragraph(f"v{meta.get('report_version', 1)}  ({_esc(meta.get('pdf_filename') or 'screening_report.pdf')})", st['td'])],
        [Paragraph('<b>Scoring Version</b>', st['td_bold']), Paragraph(_esc(meta.get('scoring_version') or meta.get('current_scoring_version') or '—'), st['td'])],
        [Paragraph('<b>Generated At</b>', st['td_bold']), Paragraph(_esc(str(meta.get('generated_at', '')).replace('T', ' ')[:19] + ' UTC'), st['td'])],
        [Paragraph('<b>Payload SHA-256</b>', st['td_bold']), Paragraph(f'<font size="6.5">{_esc(content_hash[:48] + ("…" if len(content_hash) > 48 else ""))}</font>', st['td'])],
        [Paragraph('<b>Classification</b>', st['td_bold']), Paragraph(f'<font color="#DC2626"><b>{_esc(meta.get("confidentiality"))}</b></font>', st['td'])],
    ]
    meta_tbl = Table(cover_meta_rows, colWidths=[48 * mm, CONTENT_W - 48 * mm])
    meta_tbl.setStyle(TableStyle([
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [SLATE_LIGHT, WHITE]),
        ('GRID', (0, 0), (-1, -1), 0.4, BORDER),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 3.8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3.8),
    ]))
    story.append(meta_tbl)

    story.append(NextPageTemplate('Interior'))
    story.append(PageBreak())

    # ===================== PAGE 2: EXECUTIVE SUMMARY & PIPELINE =====================
    story.append(_section_heading('01', 'Executive Summary', st))
    story.append(Spacer(1, 3 * mm))

    rec_text = exec_sum.get('final_recommendation') or exec_sum.get('recommendation') or 'INSUFFICIENT EVIDENCE — FURTHER VERIFICATION REQUIRED'
    triggers = exec_sum.get('mandatory_review_triggers') or exec_sum.get('recommendation_triggers') or []
    trig_html = '<br/>'.join(f'• {_esc(t)}' for t in triggers[:5])
    rec_fg = DANGER if 'SECONDARY INSPECTION' in rec_text else (WARN if rec_text != 'STANDARD REVIEW' else SUCCESS)

    right_exec = [
        Paragraph('1. NUMERICAL RISK CATEGORY', st['rec_label']),
        Paragraph(f'<font color="{r_fg.hexval()}"><b>{_esc(r_cls.replace("_", " "))}</b></font>  <font size="7.2" color="#64748B">({score_str})</font>', st['body']),
        Spacer(1, 1.5 * mm),
        Paragraph('2. MANDATORY REVIEW TRIGGERS', st['rec_label']),
        Paragraph(trig_html if trig_html else '• None triggered across evaluated modules.', st['small']),
        Spacer(1, 1.5 * mm),
        Paragraph('3. FINAL OFFICER RECOMMENDATION', st['rec_label']),
        Paragraph(f'<font color="{rec_fg.hexval()}">{_esc(rec_text)}</font>', st['rec_title']),
        Spacer(1, 1 * mm),
        Paragraph(_esc(exec_sum.get('recommendation_explanation', '')), st['small']),
        Spacer(1, 2.5 * mm),
        Paragraph('<font size="6.8" color="#64748B">EVIDENCE COVERAGE</font> &nbsp; ' + f'<b>{float(exec_sum.get("evidence_coverage") or 0):.1f}%</b>', st['body']),
        _coverage_bar_drawing(float(exec_sum.get('evidence_coverage') or 0), width=CONTENT_W * 0.52),
    ]

    exec_top = Table(
        [[_risk_gauge_drawing(r_idx, r_cls), right_exec]],
        colWidths=[CONTENT_W * 0.40, CONTENT_W * 0.60],
    )
    exec_top.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.6, BORDER),
        ('BACKGROUND', (0, 0), (-1, -1), SLATE_LIGHT),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(exec_top)
    story.append(Spacer(1, 3.5 * mm))

    sev = exec_sum.get('severity_breakdown') or {}
    sev_tbl = Table(
        [[
            [Paragraph('CRITICAL', st['sev_label']), Paragraph(f'<font color="#DC2626">{sev.get("CRITICAL", 0)}</font>', st['sev_value'])],
            [Paragraph('HIGH', st['sev_label']), Paragraph(f'<font color="#F97316">{sev.get("HIGH", 0)}</font>', st['sev_value'])],
            [Paragraph('MEDIUM', st['sev_label']), Paragraph(f'<font color="#D97706">{sev.get("MEDIUM", 0)}</font>', st['sev_value'])],
            [Paragraph('LOW', st['sev_label']), Paragraph(f'<font color="#0096C7">{sev.get("LOW", 0)}</font>', st['sev_value'])],
            [Paragraph('TOTAL', st['sev_label']), Paragraph(f'<font color="#0A1628">{exec_sum.get("total_findings", 0)}</font>', st['sev_value'])],
        ]],
        colWidths=[CONTENT_W / 5] * 5,
    )
    sev_tbl.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.4, BORDER),
        ('BACKGROUND', (0, 0), (-1, -1), WHITE),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(sev_tbl)

    why_cov = exec_sum.get('coverage_why_partial') or []
    if why_cov:
        story.append(Spacer(1, 2.5 * mm))
        story.append(Paragraph('<b>Why Evidence Coverage Is Below 100%:</b> ' + _esc(' | '.join(why_cov)), st['small']))

    story.append(Spacer(1, 2.5 * mm))
    story.append(Paragraph(_esc(exec_sum.get('narrative', '')), st['body']))
    story.append(Spacer(1, 3 * mm))

    story.append(_section_heading('02', 'Screening Pipeline Summary (All 8 Stages)', st))
    story.append(Spacer(1, 1.5 * mm))
    story.append(_module_completeness_chart(pipeline))
    story.append(Spacer(1, 2 * mm))
    p_rows = []
    for p in pipeline:
        p_color = _status_fg(p.get('status', '')).hexval()
        p_rows.append([
            Paragraph(f"<b>{p.get('stage')}</b>", st['td_bold']),
            Paragraph(_esc(p.get('label')), st['td_bold']),
            Paragraph(f'<font color="{p_color}"><b>{_esc(str(p.get("status", "")).replace("_", " "))}</b></font>', st['td']),
            Paragraph(_esc(p.get('output')), st['td']),
            Paragraph(_esc(str(p.get('findings_count', 0))), st['td']),
        ])
    story.append(_std_table(['#', 'Stage', 'Status', 'Measured Output', 'Flags'], p_rows, [8 * mm, 44 * mm, 33 * mm, CONTENT_W - 97 * mm, 12 * mm], st))
    story.append(Spacer(1, 3 * mm))

    story.append(_section_heading('03', 'Subject & Document Summary (Sensitive Values Masked)', st))
    s_rows = [
        [Paragraph('<b>Document Type</b>', st['td_bold']), Paragraph(_esc(subj.get('document_type')), st['td']),
         Paragraph('<b>Masked Identifier</b>', st['td_bold']), Paragraph(_esc(subj.get('masked_document_number')), st['td'])],
        [Paragraph('<b>Issuing Country</b>', st['td_bold']), Paragraph(_esc(subj.get('issuing_country')), st['td']),
         Paragraph('<b>Expiry Date</b>', st['td_bold']), Paragraph(_esc(subj.get('expiry_date')), st['td'])],
        [Paragraph('<b>Classification</b>', st['td_bold']), Paragraph(_esc(subj.get('classification_status')), st['td']),
         Paragraph('<b>OCR Status</b>', st['td_bold']), Paragraph(_esc(subj.get('ocr_status')), st['td'])],
    ]
    stbl = Table(s_rows, colWidths=[34 * mm, CONTENT_W / 2 - 34 * mm, 34 * mm, CONTENT_W / 2 - 34 * mm])
    stbl.setStyle(TableStyle([
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [SLATE_LIGHT, WHITE]),
        ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
        ('PADDING', (0, 0), (-1, -1), 4.5),
    ]))
    story.append(stbl)

    story.append(PageBreak())

    # ===================== SECTION 4 & 5: OCR & DOCUMENT VALIDATION =====================
    story.append(_section_heading('04', 'OCR & Identity Extraction', st))
    if not ocr.get('available'):
        story.append(Paragraph('OCR extraction has not produced persisted results for this screening case.', st['body']))
    else:
        story.append(Paragraph(
            f"Engine: <b>{_esc(ocr.get('engine_name') or 'Hybrid OCR')}</b> &nbsp;|&nbsp; "
            f"Language: <b>{_esc(ocr.get('detected_language') or 'Unknown')}</b> &nbsp;|&nbsp; "
            f"Script: <b>{_esc(ocr.get('detected_script') or 'Unknown')}</b> &nbsp;|&nbsp; "
            f"Avg OCR Confidence: <b>{('%.1f%%' % ocr['average_confidence']) if ocr.get('average_confidence') is not None else 'N/A'}</b>",
            st['small'],
        ))
        story.append(Spacer(1, 2 * mm))
        o_rows = []
        for f in ocr.get('fields') or []:
            conf = f"{f['confidence']:.1f}%" if f.get('confidence') is not None else '—'
            o_rows.append([
                Paragraph(_esc(f.get('field_label')), st['td_bold']),
                Paragraph(_esc_unicode(f.get('value') or 'NOT DETECTED'), st['td']),
                Paragraph(_esc(conf), st['td']),
                Paragraph(_esc(f.get('extraction_status')), st['td']),
                Paragraph(_esc(f.get('validation_status')), st['td']),
            ])
        if o_rows:
            story.append(_std_table(['Field', 'Value (Masked / Original Script)', 'Conf.', 'Extraction', 'Validation'], o_rows, [38 * mm, 64 * mm, 16 * mm, 30 * mm, CONTENT_W - 148 * mm], st))
        story.append(Spacer(1, 1.5 * mm))
        story.append(Paragraph('<i>Original non-Latin OCR values (Hindi, Gujarati, Arabic) are preserved verbatim with embedded Unicode fonts.</i>', st['small']))

    story.append(Spacer(1, 5 * mm))

    story.append(_section_heading('05', 'Document Validation Results', st))
    rules = val.get('rules') or []
    if not rules:
        story.append(Paragraph('No document validation rules have been executed yet.', st['body']))
    else:
        story.append(Paragraph(
            f"Total Rules: <b>{val.get('total_rules', 0)}</b> &nbsp;|&nbsp; "
            f"Passed: <font color='#059669'><b>{val.get('passed', 0)}</b></font> &nbsp;|&nbsp; "
            f"Failed: <font color='#DC2626'><b>{val.get('failed', 0)}</b></font> &nbsp;|&nbsp; "
            f"Needs Review: <font color='#D97706'><b>{val.get('needs_review', 0)}</b></font> &nbsp;|&nbsp; "
            f"Warnings: <b>{val.get('warnings', 0)}</b>",
            st['small'],
        ))
        story.append(Spacer(1, 2 * mm))
        v_rows = []
        for r in rules:
            rc = _status_fg(r.get('validation_status', '')).hexval()
            v_rows.append([
                Paragraph(_esc(r.get('rule_label')), st['td_bold']),
                Paragraph(f'<font color="{rc}"><b>{_esc(r.get("validation_status"))}</b></font>', st['td']),
                Paragraph(_esc(r.get('severity')), st['td']),
                Paragraph(_esc_unicode(r.get('explanation')), st['td']),
            ])
        story.append(_std_table(['Rule', 'Status', 'Severity', 'Explanation'], v_rows, [44 * mm, 24 * mm, 18 * mm, CONTENT_W - 86 * mm], st))

    story.append(PageBreak())

    # ===================== SECTION 6: FORENSIC TAMPERING ANALYSIS =====================
    story.append(_section_heading('06', 'Forensic Tampering Analysis', st))
    if not forensics.get('available'):
        story.append(Paragraph('Forensic tampering analysis has not been executed or produced usable evidence yet.', st['body']))
    else:
        story.append(Paragraph(
            f"Engine: <b>{_esc(forensics.get('engine_version') or 'verishield-forensics')}</b> &nbsp;|&nbsp; "
            f"Status: <b>{_esc(forensics.get('status'))}</b>"
            + (f" &nbsp;|&nbsp; Analyzed Page: <b>{forensics.get('analyzed_page')}</b>" if forensics.get('analyzed_page') else ''),
            st['small'],
        ))
        story.append(Spacer(1, 2 * mm))
        f_rows = []
        for t in forensics.get('techniques') or []:
            tc = _status_fg(t.get('status', '')).hexval()
            f_rows.append([
                Paragraph(_esc(str(t.get('detection_type', '')).replace('_', ' ')), st['td_bold']),
                Paragraph(f'<font color="{tc}"><b>{_esc(str(t.get("status", "")).replace("_", " "))}</b></font>', st['td']),
                Paragraph(_esc(t.get('severity')), st['td']),
                Paragraph(_esc(t.get('description')), st['td']),
            ])
        if f_rows:
            story.append(_std_table(['Technique', 'Status', 'Severity', 'Observation'], f_rows, [32 * mm, 32 * mm, 16 * mm, CONTENT_W - 80 * mm], st))

        ai_f = forensics.get('ai_forensic')
        if ai_f:
            story.append(Spacer(1, 2.5 * mm))
            story.append(Paragraph(
                f"<b>AI Localization Engine:</b> {_esc(ai_f.get('model_name'))} ({_esc(ai_f.get('model_version'))}) — "
                f"Assessment: <b>{_esc(ai_f.get('assessment'))}</b> (page {ai_f.get('page_num')}). {_esc(ai_f.get('raw_score_note'))}",
                st['small'],
            ))

        phys = forensics.get('physical_damage') or {}
        if isinstance(phys, dict) and phys.get('has_physical_damage'):
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                '<b>Physical Damage Context:</b> Creases, tears, blur, glare, or stains were noted separately from digital manipulation evidence. Physical damage is NOT proof of forgery.',
                st['small'],
            ))

        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph('<b>Evidence Overlay Thumbnails (Private Storage Snapshot)</b>', st['sub']))
        thumb_grid = _build_thumbnail_grid(forensic_thumbnails or [], st)
        if thumb_grid is not None:
            story.append(thumb_grid)
        else:
            story.append(Paragraph('No private forensic overlay images are stored for this screening case.', st['small']))

        story.append(Spacer(1, 2.5 * mm))
        story.append(Paragraph(f"<i>Disclaimer: {_esc(forensics.get('disclaimer'))}</i>", st['small']))

    story.append(PageBreak())

    # ===================== SECTION 7 & 8: BIOMETRICS & COMPOSITE RISK =====================
    story.append(_section_heading('07', 'Biometric Face Verification (Four Independent Checks)', st))
    if not bio.get('available'):
        story.append(Paragraph('Face verification has not been executed for this screening case.', st['body']))
    else:
        b_rows = [
            [Paragraph('<b>Model &amp; Detector</b>', st['td_bold']), Paragraph(f"{_esc(bio.get('model_name'))} / {_esc(bio.get('detector_model'))}", st['td'])],
            [Paragraph('<b>Face Detection</b>', st['td_bold']), Paragraph(f"Document: {bio.get('document_face_count', 0)} face(s) &nbsp;|&nbsp; Selfie: {bio.get('selfie_face_count', 0)} face(s)", st['td'])],
            [Paragraph('<b>Raw Cosine Similarity</b>', st['td_bold']), Paragraph(f"{('%.4f' % bio['similarity_score']) if bio.get('similarity_score') is not None else 'N/A'}  (Threshold Calibration: {_esc(bio.get('calibration_status'))})", st['td'])],
            [Paragraph('<b>Similarity Interpretation</b>', st['td_bold']), Paragraph(f"<b>{_esc(bio.get('similarity_interpretation'))}</b>", st['td'])],
            [Paragraph('<b>Image Quality</b>', st['td_bold']), Paragraph(f"Document: {_esc(bio.get('document_quality_label'))} &nbsp;|&nbsp; Selfie: {_esc(bio.get('selfie_quality_label'))}", st['td'])],
            [Paragraph('<b>Liveness / Anti-Spoofing</b>', st['td_bold']), Paragraph(f"<b>{_esc(bio.get('liveness_display_status'))}</b> — {_esc(bio.get('liveness_explanation'))}", st['td'])],
            [Paragraph('<b>Biometric Officer Review Decision</b>', st['td_bold']), Paragraph(f"<b>{_esc(bio.get('officer_decision_label'))}</b>" + (f" by {_esc(bio.get('reviewed_by_name'))}" if bio.get('reviewed_by_name') else ''), st['td'])],
        ]
        btbl = Table(b_rows, colWidths=[50 * mm, CONTENT_W - 50 * mm])
        btbl.setStyle(TableStyle([
            ('ROWBACKGROUNDS', (0, 0), (-1, -1), [SLATE_LIGHT, WHITE]),
            ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
            ('PADDING', (0, 0), (-1, -1), 4.5),
        ]))
        story.append(btbl)

        checks = bio.get('check_breakdown') or []
        if checks:
            story.append(Spacer(1, 2.5 * mm))
            story.append(Paragraph('<b>Check-Level Biometric Completeness</b>', st['sub']))
            ch_rows = []
            for ch in checks:
                cc = _status_fg(ch.get('status', '')).hexval()
                ch_rows.append([
                    Paragraph(_esc(ch.get('label')), st['td_bold']),
                    Paragraph(f'<font color="{cc}"><b>{_esc(str(ch.get("status", "")).replace("_", " "))}</b></font>', st['td']),
                    Paragraph(_esc(ch.get('note')), st['td']),
                ])
            story.append(_std_table(['Check', 'Status', 'Detail'], ch_rows, [62 * mm, 36 * mm, CONTENT_W - 98 * mm], st))

        story.append(Spacer(1, 1.5 * mm))
        story.append(Paragraph(f"<i>{_esc(bio.get('probability_disclaimer'))}</i>", st['small']))

    story.append(Spacer(1, 5 * mm))

    story.append(_section_heading('08', 'Composite Risk Assessment Breakdown', st))
    if not risk.get('available'):
        story.append(Paragraph('Composite risk assessment has not been calculated yet.', st['body']))
    else:
        story.append(Paragraph(
            f"Scoring Version: <b>{_esc(risk.get('scoring_version'))}</b> &nbsp;|&nbsp; "
            f"Coverage: <b>{float(risk.get('evidence_coverage') or 0):.1f}%</b>"
            + (f" ({risk['coverage_numerator']:.2f}/{risk['coverage_denominator']:.2f})" if risk.get('coverage_numerator') is not None else ''),
            st['small'],
        ))
        story.append(Paragraph(f"Formula: <i>{_esc(risk.get('formula'))}</i>", st['small']))
        story.append(Spacer(1, 2 * mm))
        story.append(_component_contribution_chart(risk.get('component_breakdown') or []))
        story.append(Spacer(1, 2 * mm))
        c_rows = []
        for c in risk.get('component_breakdown') or []:
            score_s = f"{float(c['score']):.1f}" if c.get('score') is not None else 'N/A'
            raw_c = f"{float(c['raw_weighted_contribution']):.1f}" if c.get('raw_weighted_contribution') is not None else '—'
            contrib_s = f"+{float(c['weighted_contribution']):.1f}" if c.get('weighted_contribution') is not None else 'Excl.'
            c_rows.append([
                Paragraph(_esc(c.get('label')), st['td_bold']),
                Paragraph(f"{int(round(float(c.get('configured_weight') or 0) * 100))}%", st['td']),
                Paragraph(score_s, st['td']),
                Paragraph(raw_c, st['td']),
                Paragraph(contrib_s, st['td_bold']),
                Paragraph(_esc(str(c.get('evidence_completeness') or c.get('evidence_status')).replace('_', ' ')), st['td']),
                Paragraph(_esc(c.get('explanation')), st['td']),
            ])
        story.append(_std_table(
            ['Component', 'Wt.', 'Score', 'Raw Wt.', 'Eff. Contrib.', 'Completeness', 'Explanation'],
            c_rows,
            [32 * mm, 10 * mm, 12 * mm, 13 * mm, 16 * mm, 24 * mm, CONTENT_W - 107 * mm],
            st,
        ))

        rf = risk.get('findings') or []
        if rf:
            story.append(Spacer(1, 3 * mm))
            story.append(Paragraph('<b>Risk-Contributing Findings</b>', st['sub']))
            rf_rows = []
            for f in rf:
                sc = _status_fg(f.get('severity', '')).hexval()
                rf_rows.append([
                    Paragraph(_esc(f.get('source_module')), st['td_bold']),
                    Paragraph(f'<font color="{sc}"><b>{_esc(f.get("severity"))}</b></font>', st['td']),
                    Paragraph(f"+{float(f.get('risk_contribution') or 0):.1f}", st['td']),
                    Paragraph(f"<b>{_esc(f.get('title'))}</b><br/>{_esc(f.get('explanation'))}", st['td']),
                ])
            story.append(_std_table(['Module', 'Sev.', 'Pts', 'Finding & Explanation'], rf_rows, [23 * mm, 15 * mm, 13 * mm, CONTENT_W - 51 * mm], st))

    story.append(PageBreak())

    # ===================== FINAL PAGE(S): DECISION, AUDIT TRAIL & DISCLAIMERS =====================
    story.append(_section_heading('09', 'Officer Decision & Audit Trail', st))
    bio_rev = decision.get('biometric_review') or {}
    bio_rev_dec = bio_rev.get('decision') or 'NOT_STARTED'
    bio_rev_actor = f" by {bio_rev.get('reviewed_by_name')}" if bio_rev.get('reviewed_by_name') else ''
    overall_dec_txt = decision.get('overall_decision') or decision.get('decision') or 'PENDING HUMAN REVIEW'
    overall_src_txt = f" (Source: {decision.get('source', 'NONE')})" if decision.get('overall_decision_recorded') else ' (No case-level officer decision recorded)'
    dec_rows = [
        [Paragraph('<b>Overall Screening Decision</b>', st['td_bold']), Paragraph(f"<b>{_esc(overall_dec_txt)}</b>{_esc(overall_src_txt)}", st['td'])],
        [Paragraph('<b>Biometric Officer Review Decision</b>', st['td_bold']), Paragraph(f"<b>{_esc(bio_rev_dec)}</b>{_esc(bio_rev_actor)}" + (f" — {_esc_unicode(bio_rev.get('notes'))}" if bio_rev.get('notes') else ''), st['td'])],
        [Paragraph('<b>Case Reviewing Officer</b>', st['td_bold']), Paragraph(_esc(decision.get('reviewed_by_name') or 'Pending human review'), st['td'])],
        [Paragraph('<b>Case Decision Timestamp</b>', st['td_bold']), Paragraph(_esc(str(decision.get('timestamp') or '—').replace('T', ' ')[:19]), st['td'])],
        [Paragraph('<b>Case Review Notes</b>', st['td_bold']), Paragraph(_esc_unicode(decision.get('notes') or 'No case-level officer notes recorded.'), st['td'])],
    ]
    dtbl = Table(dec_rows, colWidths=[56 * mm, CONTENT_W - 56 * mm])
    dtbl.setStyle(TableStyle([
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [SLATE_LIGHT, WHITE]),
        ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
        ('PADDING', (0, 0), (-1, -1), 4.0),
    ]))
    story.append(dtbl)
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph('<b>Relevant Screening Audit Trail</b>', st['sub']))
    a_rows = []
    for ev in audit_trail:
        a_rows.append([
            Paragraph(_esc(str(ev.get('timestamp') or '').replace('T', ' ')[:19]), st['td']),
            Paragraph(_esc(ev.get('event_type')), st['td_bold']),
            Paragraph(_esc(ev.get('actor')), st['td']),
            Paragraph(_esc(ev.get('entity_type')), st['td']),
        ])
    if a_rows:
        story.append(_std_table(['Timestamp (UTC)', 'Event', 'Actor', 'Entity'], a_rows, [34 * mm, 64 * mm, 44 * mm, CONTENT_W - 142 * mm], st))
    else:
        story.append(Paragraph('No audit events recorded for this screening case.', st['small']))

    story.append(Spacer(1, 5 * mm))
    story.append(KeepTogether([
        _section_heading('10', 'Limitations, Integrity & Legal Disclaimers', st),
        Table(
            [[Paragraph(
                f"<b>Composite Risk Disclaimer:</b> {_esc(risk.get('disclaimer') or 'Composite risk index is an explainable screening aid derived from available evidence. It is not a probability of fraud, proof of document forgery, or a final identity determination.')}<br/><br/>"
                + '<br/>'.join(f'• {_esc(item)}' for item in limitations),
                st['small'],
            )]],
            colWidths=[CONTENT_W],
            style=TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), WARN_BG),
                ('BOX', (0, 0), (-1, -1), 0.6, WARN),
                ('PADDING', (0, 0), (-1, -1), 8),
            ]),
        ),
        Spacer(1, 3 * mm),
        Paragraph(
            f"<b>Report Integrity (Payload SHA-256):</b> <font size='6.4'>{_esc(content_hash)}</font><br/>"
            '<i>Note: The SHA-256 digest (and X-Report-SHA256 HTTP header for the exact PDF file bytes) verifies generated report integrity only — it does not prove document authenticity.</i>',
            st['small'],
        ),
        Spacer(1, 2.5 * mm),
        Paragraph(
            f"Report ID: <b>{_esc(meta.get('report_id'))}</b> &nbsp;|&nbsp; Version: <b>v{meta.get('report_version', 1)}</b> &nbsp;|&nbsp; "
            f"Schema: {_esc(meta.get('schema_version'))} &nbsp;|&nbsp; Weighting: {_esc(risk.get('weighting_limitation') or 'Provisional defaults')}",
            st['right'],
        ),
    ]))

    def _make_canvas(*args, **kwargs):
        return _NumberedCanvas(*args, report_meta=meta, **kwargs)

    doc.build(story, canvasmaker=_make_canvas)
    return buf.getvalue()
