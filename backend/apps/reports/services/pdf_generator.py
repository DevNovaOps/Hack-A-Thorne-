"""Enterprise-grade server-side PDF generator using ReportLab 4.x.

Consumes the EXACT same dictionary produced by `build_screening_report()` so the
web report, downloaded PDF, and JSON export remain 100% consistent.
Generates in memory (`BytesIO`) — never leaks private paths or writes persistent PII blobs.
"""

from __future__ import annotations

import io
import math
from typing import Any
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Path, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

# VeriShield AI Enterprise Palette (print-optimized light interior + navy executive accents)
NAVY = colors.HexColor('#0A1628')
NAVY_MID = colors.HexColor('#132542')
CYAN = colors.HexColor('#0096C7')
CYAN_LIGHT = colors.HexColor('#E0F7FC')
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


def _esc(val: Any) -> str:
    return escape(str(val if val is not None else ''))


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
    if s in ('PARTIALLY_COMPLETED', 'PARTIAL', 'WARNING', 'NEEDS_REVIEW', 'MODERATE', 'PENDING', 'ESCALATED', 'DEGRADED', 'DEGRADED (USABLE)', 'NOT VERIFIED — STATIC IMAGE', 'ABOVE MATCH THRESHOLD'):
        return WARN
    if s in ('FAILED', 'FAIL', 'HIGH', 'CRITICAL', 'REJECTED', 'POTENTIAL_ANOMALY', 'BELOW MATCH THRESHOLD'):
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
    # Orange check-accent line
    p = Path(strokeColor=ORANGE, strokeWidth=2.2, fillColor=None, strokeLineCap=1, strokeLineJoin=1)
    p.moveTo(size * 0.34, size * 0.50)
    p.lineTo(size * 0.46, size * 0.38)
    p.lineTo(size * 0.68, size * 0.62)
    d.add(p)
    return d


def _risk_gauge_drawing(risk_index: float | None, classification: str, width: float = 190, height: float = 108) -> Drawing:
    """Vector semicircular risk gauge drawing."""
    d = Drawing(width, height)
    cx, cy, r = width / 2.0, 18.0, 68.0
    fg, _ = _risk_colors(classification)

    # Track arc
    track = Path(strokeColor=colors.HexColor('#E2E8F0'), strokeWidth=13, fillColor=None, strokeLineCap=1)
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

    # Value arc
    if risk_index is not None:
        frac = max(0.0, min(1.0, float(risk_index) / 100.0))
        val_steps = max(1, int(round(steps * frac)))
        arc = Path(strokeColor=fg, strokeWidth=13, fillColor=None, strokeLineCap=1)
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

    d.add(String(cx, cy + 20, score_text, fontName='Helvetica-Bold', fontSize=24, fillColor=NAVY, textAnchor='middle'))
    d.add(String(cx, cy + 4, '/ 100 RISK INDEX' if risk_index is not None else 'NO ELIGIBLE DATA', fontName='Helvetica', fontSize=6.8, fillColor=MUTED, textAnchor='middle'))
    d.add(String(cx - r, cy - 16, '0', fontName='Helvetica', fontSize=7, fillColor=MUTED, textAnchor='middle'))
    d.add(String(cx + r, cy - 16, '100', fontName='Helvetica', fontSize=7, fillColor=MUTED, textAnchor='middle'))
    return d


def _coverage_bar_drawing(coverage_pct: float, width: float = 230, height: float = 24) -> Drawing:
    d = Drawing(width, height)
    frac = max(0.0, min(1.0, float(coverage_pct) / 100.0))
    d.add(Rect(0, 6, width, 10, rx=5, ry=5, fillColor=colors.HexColor('#E2E8F0'), strokeColor=None))
    if frac > 0:
        d.add(Rect(0, 6, max(10, width * frac), 10, rx=5, ry=5, fillColor=CYAN, strokeColor=None))
    d.add(Circle(max(5, min(width - 5, width * frac)), 11, 3.2, fillColor=ORANGE, strokeColor=WHITE, strokeWidth=0.6))
    return d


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
        # Cover page draws its own full-bleed branding
        if page_num == 1:
            self.setFont('Helvetica', 7.5)
            self.setFillColor(MUTED)
            self.drawCentredString(
                PAGE_W / 2,
                10 * mm,
                f"CONFIDENTIAL — {self._report_meta.get('confidentiality', 'AUTHORIZED PERSONNEL ONLY')}  |  Page 1 of {total_pages}",
            )
            return

        # Interior header
        self.saveState()
        self.setStrokeColor(CYAN)
        self.setLineWidth(1.2)
        self.line(MARGIN, PAGE_H - 13 * mm, PAGE_W - MARGIN, PAGE_H - 13 * mm)
        self.setFont('Helvetica-Bold', 8)
        self.setFillColor(NAVY)
        self.drawString(MARGIN, PAGE_H - 11.2 * mm, 'VERISHIELD AI')
        self.setFont('Helvetica', 7.5)
        self.setFillColor(MUTED)
        self.drawString(MARGIN + 26 * mm, PAGE_H - 11.2 * mm, 'Document & Identity Screening Report')
        self.drawRightString(
            PAGE_W - MARGIN,
            PAGE_H - 11.2 * mm,
            f"Case: {self._report_meta.get('case_number', '')}  |  {self._report_meta.get('report_id', '')}",
        )

        # Interior footer
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.5)
        self.line(MARGIN, 13 * mm, PAGE_W - MARGIN, 13 * mm)
        self.setFont('Helvetica', 7.2)
        self.setFillColor(MUTED)
        self.drawString(MARGIN, 9.5 * mm, 'RESTRICTED — AI-assisted screening aid; final authority rests with authorized officers.')
        self.drawRightString(PAGE_W - MARGIN, 9.5 * mm, f'Page {page_num} of {total_pages}')
        self.restoreState()


def _styles():
    base = getSampleStyleSheet()
    return {
        'h_section': ParagraphStyle('HSection', parent=base['Heading2'], fontName='Helvetica-Bold', fontSize=11.5, textColor=NAVY, spaceBefore=10, spaceAfter=5, leading=14),
        'sub': ParagraphStyle('Sub', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=8.5, textColor=CYAN, spaceBefore=4, spaceAfter=2),
        'body': ParagraphStyle('Body', parent=base['Normal'], fontName='Helvetica', fontSize=8.3, textColor=TEXT, leading=11.5),
        'small': ParagraphStyle('Small', parent=base['Normal'], fontName='Helvetica', fontSize=7.4, textColor=MUTED, leading=10),
        'th': ParagraphStyle('TH', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=7.4, textColor=WHITE, leading=9.5),
        'td': ParagraphStyle('TD', parent=base['Normal'], fontName='Helvetica', fontSize=7.5, textColor=TEXT, leading=9.8),
        'td_bold': ParagraphStyle('TDBold', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=7.5, textColor=NAVY, leading=9.8),
        'center': ParagraphStyle('Center', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=8, textColor=NAVY, alignment=TA_CENTER, leading=11),
        'kpi_label': ParagraphStyle('KpiLabel', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=7, textColor=MUTED, alignment=TA_CENTER, leading=10, spaceAfter=3),
        'kpi_hero': ParagraphStyle('KpiHero', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=21, textColor=NAVY, alignment=TA_CENTER, leading=25),
        'kpi_value': ParagraphStyle('KpiValue', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=12.5, textColor=NAVY, alignment=TA_CENTER, leading=16),
        'sev_label': ParagraphStyle('SevLabel', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=6.8, textColor=MUTED, alignment=TA_CENTER, leading=9, spaceAfter=2),
        'sev_value': ParagraphStyle('SevValue', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=14, textColor=NAVY, alignment=TA_CENTER, leading=18),
        'rec_label': ParagraphStyle('RecLabel', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=7, textColor=MUTED, leading=9, spaceAfter=2),
        'rec_title': ParagraphStyle('RecTitle', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=10.5, textColor=NAVY, leading=13.5),
        'right': ParagraphStyle('Right', parent=base['Normal'], fontName='Helvetica', fontSize=7.5, textColor=MUTED, alignment=TA_RIGHT),
        'cover_title': ParagraphStyle('CoverTitle', parent=base['Title'], fontName='Helvetica-Bold', fontSize=24, textColor=WHITE, leading=28, alignment=TA_LEFT),
        'cover_sub': ParagraphStyle('CoverSub', parent=base['Normal'], fontName='Helvetica', fontSize=11, textColor=colors.HexColor('#CBD5E1'), leading=15, alignment=TA_LEFT),
        'badge': ParagraphStyle('Badge', parent=base['Normal'], fontName='Helvetica-Bold', fontSize=7.5, textColor=NAVY, alignment=TA_CENTER),
    }


def _std_table(headers: list[str], rows: list[list[Any]], col_widths: list[float], st: dict) -> Table:
    data = [[Paragraph(_esc(h), st['th']) for h in headers]]
    for r in rows:
        data.append(r)
    tbl = Table(data, colWidths=col_widths, repeatRows=1, splitByRow=1)
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, SLATE_LIGHT]),
        ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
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
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    return t


def generate_screening_report_pdf(report: dict[str, Any]) -> bytes:
    """Render an enterprise multi-page PDF strictly from a `build_screening_report()` dict."""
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
        title=f"VeriShield Screening Report — {meta.get('case_number', '')}",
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
            [Spacer(1, 16 * mm)],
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
        ('TOPPADDING', (0, 0), (0, 0), 18 * mm),
        ('BOTTOMPADDING', (0, -1), (-1, -1), 18 * mm),
    ]))
    story.append(cover_banner)
    story.append(Spacer(1, 12 * mm))

    # Risk Hero Summary Strip on Cover (separate stacked Paragraphs prevent vertical overlap)
    r_idx = exec_sum.get('risk_index')
    r_cls = str(exec_sum.get('risk_classification') or 'INSUFFICIENT_EVIDENCE')
    r_fg, r_bg = _risk_colors(r_cls)
    score_str = f'{r_idx:.1f} / 100' if r_idx is not None else 'N/A'
    cover_risk = Table(
        [[
            [
                Paragraph('COMPOSITE RISK INDEX', st['kpi_label']),
                Paragraph(f'<font color="{r_fg.hexval()}">{_esc(score_str)}</font>', st['kpi_hero']),
            ],
            [
                Paragraph('RISK CATEGORY', st['kpi_label']),
                Paragraph(f'<font color="{r_fg.hexval()}">{_esc(r_cls.replace("_", " "))}</font>', st['kpi_value']),
            ],
            [
                Paragraph('EVIDENCE COVERAGE', st['kpi_label']),
                Paragraph(f'{float(exec_sum.get("evidence_coverage") or 0):.1f}%', st['kpi_value']),
            ],
        ]],
        colWidths=[CONTENT_W / 3] * 3,
    )
    cover_risk.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), r_bg),
        ('BOX', (0, 0), (-1, -1), 1, r_fg),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
    ]))
    story.append(cover_risk)
    story.append(Spacer(1, 12 * mm))

    # Cover Metadata Card
    cover_meta_rows = [
        [Paragraph('<b>Report ID</b>', st['td_bold']), Paragraph(_esc(meta.get('report_id')), st['td'])],
        [Paragraph('<b>Case Number</b>', st['td_bold']), Paragraph(_esc(meta.get('case_number')), st['td'])],
        [Paragraph('<b>Screening ID</b>', st['td_bold']), Paragraph(_esc(meta.get('screening_id')), st['td'])],
        [Paragraph('<b>Document Type</b>', st['td_bold']), Paragraph(_esc(meta.get('document_type')), st['td'])],
        [Paragraph('<b>Overall Status</b>', st['td_bold']), Paragraph(_esc(str(meta.get('overall_status', '')).replace('_', ' ')), st['td'])],
        [Paragraph('<b>Report Version</b>', st['td_bold']), Paragraph(f"v{meta.get('report_version', 1)}  (Schema: {_esc(meta.get('schema_version'))})", st['td'])],
        [Paragraph('<b>Generated At</b>', st['td_bold']), Paragraph(_esc(str(meta.get('generated_at', '')).replace('T', ' ')[:19] + ' UTC'), st['td'])],
        [Paragraph('<b>Classification</b>', st['td_bold']), Paragraph(f'<font color="#DC2626"><b>{_esc(meta.get("confidentiality"))}</b></font>', st['td'])],
    ]
    meta_tbl = Table(cover_meta_rows, colWidths=[45 * mm, CONTENT_W - 45 * mm])
    meta_tbl.setStyle(TableStyle([
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [SLATE_LIGHT, WHITE]),
        ('GRID', (0, 0), (-1, -1), 0.4, BORDER),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_tbl)

    # Switch to Interior template for Page 2+
    from reportlab.platypus import NextPageTemplate
    story.append(NextPageTemplate('Interior'))
    story.append(PageBreak())

    # ===================== PAGE 2: EXECUTIVE SUMMARY =====================
    story.append(_section_heading('01', 'Executive Summary', st))
    story.append(Spacer(1, 3 * mm))

    rec_text = exec_sum.get('recommendation') or 'INSUFFICIENT EVIDENCE'
    triggers = exec_sum.get('recommendation_triggers') or []
    trig_html = '<br/>'.join(f'• {_esc(t)}' for t in triggers[:4])
    right_exec = [
        Paragraph('OFFICER RECOMMENDATION', st['rec_label']),
        Paragraph(f'<font color="{r_fg.hexval()}">{_esc(rec_text)}</font>', st['rec_title']),
        Spacer(1, 2 * mm),
        Paragraph(_esc(exec_sum.get('recommendation_explanation', '')), st['small']),
        Spacer(1, 3 * mm),
        Paragraph('<font size="7" color="#64748B">EVIDENCE COVERAGE</font> &nbsp; ' + f'<b>{float(exec_sum.get("evidence_coverage") or 0):.1f}%</b>', st['body']),
        _coverage_bar_drawing(float(exec_sum.get('evidence_coverage') or 0), width=CONTENT_W * 0.52),
    ]
    if trig_html:
        right_exec.append(Spacer(1, 1.5 * mm))
        right_exec.append(Paragraph(f'<font size="6.8" color="#64748B">TRIGGERS:</font><br/>{trig_html}', st['small']))

    exec_top = Table(
        [[_risk_gauge_drawing(r_idx, r_cls), right_exec]],
        colWidths=[CONTENT_W * 0.41, CONTENT_W * 0.59],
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
    story.append(Spacer(1, 4 * mm))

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
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(sev_tbl)
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(_esc(exec_sum.get('narrative', '')), st['body']))
    story.append(Spacer(1, 4 * mm))

    # 8-Stage Pipeline Table
    story.append(_section_heading('02', 'Screening Pipeline Summary (All 8 Stages)', st))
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
    story.append(Spacer(1, 4 * mm))

    # Subject & Document Information (Masked)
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
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(stbl)

    story.append(PageBreak())

    # ===================== SECTION 4: OCR & IDENTITY EXTRACTION =====================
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
                Paragraph(_esc(f.get('value') or 'NOT DETECTED'), st['td']),
                Paragraph(_esc(conf), st['td']),
                Paragraph(_esc(f.get('extraction_status')), st['td']),
                Paragraph(_esc(f.get('validation_status')), st['td']),
            ])
        if o_rows:
            story.append(_std_table(['Field', 'Value (Masked)', 'Conf.', 'Extraction', 'Validation'], o_rows, [38 * mm, 64 * mm, 16 * mm, 30 * mm, CONTENT_W - 148 * mm], st))

    story.append(Spacer(1, 5 * mm))

    # ===================== SECTION 5: DOCUMENT VALIDATION =====================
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
                Paragraph(_esc(r.get('explanation')), st['td']),
            ])
        story.append(_std_table(['Rule', 'Status', 'Severity', 'Explanation'], v_rows, [44 * mm, 24 * mm, 18 * mm, CONTENT_W - 86 * mm], st))

    story.append(Spacer(1, 5 * mm))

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
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"<b>AI Localization Engine:</b> {_esc(ai_f.get('model_name'))} ({_esc(ai_f.get('model_version'))}) — "
                f"Assessment: <b>{_esc(ai_f.get('assessment'))}</b> (page {ai_f.get('page_num')}). {_esc(ai_f.get('raw_score_note'))}",
                st['small'],
            ))
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(f"<i>Disclaimer: {_esc(forensics.get('disclaimer'))}</i>", st['small']))

    story.append(PageBreak())

    # ===================== SECTION 7: BIOMETRIC VERIFICATION =====================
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
            [Paragraph('<b>Officer Review Decision</b>', st['td_bold']), Paragraph(f"<b>{_esc(bio.get('officer_decision_label'))}</b>" + (f" by {_esc(bio.get('reviewed_by_name'))}" if bio.get('reviewed_by_name') else ''), st['td'])],
        ]
        btbl = Table(b_rows, colWidths=[50 * mm, CONTENT_W - 50 * mm])
        btbl.setStyle(TableStyle([
            ('ROWBACKGROUNDS', (0, 0), (-1, -1), [SLATE_LIGHT, WHITE]),
            ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(btbl)
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(f"<i>{_esc(bio.get('probability_disclaimer'))}</i>", st['small']))

    story.append(Spacer(1, 5 * mm))

    # ===================== SECTION 8: COMPOSITE RISK BREAKDOWN =====================
    story.append(_section_heading('08', 'Composite Risk Assessment Breakdown', st))
    if not risk.get('available'):
        story.append(Paragraph('Composite risk assessment has not been calculated yet.', st['body']))
    else:
        story.append(Paragraph(
            f"Scoring Version: <b>{_esc(risk.get('scoring_version'))}</b> &nbsp;|&nbsp; "
            f"Formula: <i>{_esc(risk.get('formula'))}</i>",
            st['small'],
        ))
        story.append(Spacer(1, 2 * mm))
        c_rows = []
        for c in risk.get('component_breakdown') or []:
            score_s = f"{float(c['score']):.1f}" if c.get('score') is not None else 'N/A'
            contrib_s = f"+{float(c['weighted_contribution']):.1f}" if c.get('weighted_contribution') is not None else 'Excl.'
            c_rows.append([
                Paragraph(_esc(c.get('label')), st['td_bold']),
                Paragraph(f"{int(round(float(c.get('configured_weight') or 0) * 100))}%", st['td']),
                Paragraph(score_s, st['td']),
                Paragraph(contrib_s, st['td_bold']),
                Paragraph(_esc(str(c.get('evidence_completeness') or c.get('evidence_status')).replace('_', ' ')), st['td']),
                Paragraph(_esc(c.get('explanation')), st['td']),
            ])
        story.append(_std_table(['Component', 'Wt.', 'Score', 'Contrib.', 'Completeness', 'Explanation'], c_rows, [36 * mm, 12 * mm, 14 * mm, 16 * mm, 28 * mm, CONTENT_W - 106 * mm], st))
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
            story.append(_std_table(['Module', 'Sev.', 'Pts', 'Finding & Explanation'], rf_rows, [24 * mm, 16 * mm, 14 * mm, CONTENT_W - 54 * mm], st))

    story.append(PageBreak())

    # ===================== FINAL PAGE: DECISION, AUDIT TRAIL & DISCLAIMERS =====================
    story.append(_section_heading('09', 'Officer Decision & Audit Trail', st))
    dec_rows = [
        [Paragraph('<b>Final Decision</b>', st['td_bold']), Paragraph(f"<b>{_esc(decision.get('decision', 'PENDING'))}</b> (Source: {_esc(decision.get('source', 'NONE'))})", st['td'])],
        [Paragraph('<b>Reviewing Officer</b>', st['td_bold']), Paragraph(_esc(decision.get('reviewed_by_name') or 'Pending officer review'), st['td'])],
        [Paragraph('<b>Timestamp</b>', st['td_bold']), Paragraph(_esc(str(decision.get('timestamp') or '—').replace('T', ' ')[:19]), st['td'])],
        [Paragraph('<b>Review Notes</b>', st['td_bold']), Paragraph(_esc(decision.get('notes') or 'No officer notes recorded.'), st['td'])],
    ]
    dtbl = Table(dec_rows, colWidths=[42 * mm, CONTENT_W - 42 * mm])
    dtbl.setStyle(TableStyle([
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [SLATE_LIGHT, WHITE]),
        ('GRID', (0, 0), (-1, -1), 0.35, BORDER),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(dtbl)
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph('<b>Relevant Screening Audit Trail</b>', st['sub']))
    a_rows = []
    for ev in audit_trail[:25]:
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

    story.append(Spacer(1, 6 * mm))
    story.append(KeepTogether([
        _section_heading('10', 'Limitations & Legal Disclaimers', st),
        Table(
            [[Paragraph('<br/>'.join(f'• {_esc(item)}' for item in limitations), st['small'])]],
            colWidths=[CONTENT_W],
            style=TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), WARN_BG),
                ('BOX', (0, 0), (-1, -1), 0.6, WARN),
                ('PADDING', (0, 0), (-1, -1), 8),
            ]),
        ),
        Spacer(1, 4 * mm),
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
