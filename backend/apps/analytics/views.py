"""Real MySQL aggregation views for Officer Dashboard and Reports & Analytics."""

from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.documents.models import Document
from apps.ocr.models import OCRResult
from apps.screenings.models import Screening, ScreeningStatus
from apps.validation.models import DocumentValidationResult, ValidationStatus
from common.responses import success_response

DOC_TYPE_COLORS = {
    'PASSPORT': '#2589FF',
    'NATIONAL_ID': '#A855F7',
    'AADHAAR': '#F59E0B',
    'DRIVING_LICENSE': '#FF8A3D',
    'VISA': '#00D9FF',
    'PERMIT': '#22C985',
    'TRAVEL_AUTHORIZATION': '#EC4899',
    'OTHER': '#64748B',
}

DOC_TYPE_LABELS = {
    'PASSPORT': 'Passport',
    'NATIONAL_ID': 'National ID',
    'AADHAAR': 'Aadhaar Card',
    'DRIVING_LICENSE': 'Driving Licence',
    'VISA': 'Visa',
    'PERMIT': 'Permit',
    'TRAVEL_AUTHORIZATION': 'Travel Auth',
    'OTHER': 'Other',
}


def _parse_days(range_param: str | None, default_days: int = 7) -> int:
    if range_param == '30d':
        return 30
    if range_param == '7d':
        return 7
    return default_days


def _compute_real_metrics(user, days: int) -> dict:
    since = timezone.now() - timedelta(days=days)

    docs_qs = Document.objects.filter(user=user)
    screenings_qs = Screening.objects.filter(user=user)
    ocr_qs = OCRResult.objects.filter(document__user=user)
    val_qs = DocumentValidationResult.objects.filter(user=user)

    total_documents = docs_qs.count()
    total_screenings = screenings_qs.count()
    completed_screenings = screenings_qs.filter(screening_status=ScreeningStatus.COMPLETED).count()
    pending_screenings = screenings_qs.filter(
        screening_status__in=[
            ScreeningStatus.PENDING,
            ScreeningStatus.QUEUED,
            ScreeningStatus.PROCESSING,
        ]
    ).count()
    failed_screenings = screenings_qs.filter(screening_status=ScreeningStatus.FAILED).count()

    avg_conf_val = ocr_qs.aggregate(avg=Avg('average_confidence')).get('avg')
    avg_ocr_confidence = round(float(avg_conf_val), 1) if avg_conf_val is not None else None

    # Document type distribution from MySQL
    doc_counts_raw = docs_qs.values('document_type').annotate(count=Count('id')).order_by('-count')
    max_doc_count = max((row['count'] for row in doc_counts_raw), default=1) or 1
    doc_distribution = []
    for row in doc_counts_raw:
        dtype = row['document_type']
        cnt = row['count']
        pct = round((cnt / total_documents) * 100.0, 1) if total_documents else 0.0
        doc_distribution.append(
            {
                'type': DOC_TYPE_LABELS.get(dtype, dtype),
                'name': DOC_TYPE_LABELS.get(dtype, dtype),
                'code': dtype,
                'count': cnt,
                'value': cnt,
                'max': max_doc_count,
                'percent': f'{pct}%',
                'color': DOC_TYPE_COLORS.get(dtype, '#2589FF'),
            }
        )

    # Validation outcomes from MySQL
    val_counts_raw = val_qs.values('validation_status').annotate(count=Count('id'))
    val_map = {r['validation_status']: r['count'] for r in val_counts_raw}
    passed_cnt = val_map.get(ValidationStatus.PASS, 0)
    review_cnt = val_map.get(ValidationStatus.NEEDS_REVIEW, 0) + val_map.get(ValidationStatus.WARNING, 0)
    fail_cnt = val_map.get(ValidationStatus.FAIL, 0)
    val_total = passed_cnt + review_cnt + fail_cnt

    def _pct(v):
        return round((v / val_total) * 100.0, 1) if val_total else 0.0

    validation_distribution = [
        {'name': 'Passed', 'value': passed_cnt, 'percent': _pct(passed_cnt), 'color': '#22C985'},
        {'name': 'Needs Review', 'value': review_cnt, 'percent': _pct(review_cnt), 'color': '#FFB020'},
        {'name': 'Inconsistent / Failed', 'value': fail_cnt, 'percent': _pct(fail_cnt), 'color': '#FF4D5E'},
    ]

    # Top validation findings / issues
    issues_raw = (
        val_qs.filter(
            validation_status__in=[
                ValidationStatus.FAIL,
                ValidationStatus.NEEDS_REVIEW,
                ValidationStatus.WARNING,
            ]
        )
        .values('rule_label')
        .annotate(count=Count('id'))
        .order_by('-count')[:5]
    )
    total_issues = sum(r['count'] for r in issues_raw) or 1
    max_issue = max((r['count'] for r in issues_raw), default=1) or 1
    top_indicators = [
        {
            'rank': idx,
            'label': row['rule_label'],
            'issue': row['rule_label'],
            'count': row['count'],
            'cases': row['count'],
            'percent': f"{round((row['count'] / total_issues) * 100.0, 1)}%",
            'share': f"{round((row['count'] / max(total_screenings, 1)) * 100.0, 1)}%",
            'ratio': round((row['count'] / max_issue) * 100),
        }
        for idx, row in enumerate(issues_raw, start=1)
    ]

    # Time series from Screening table grouped by date
    daily_raw = (
        screenings_qs.filter(created_at__gte=since)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(
            total=Count('id'),
            completed=Count('id', filter=Q(screening_status=ScreeningStatus.COMPLETED)),
            pending=Count(
                'id',
                filter=Q(
                    screening_status__in=[
                        ScreeningStatus.PENDING,
                        ScreeningStatus.QUEUED,
                        ScreeningStatus.PROCESSING,
                    ]
                ),
            ),
            failed=Count('id', filter=Q(screening_status=ScreeningStatus.FAILED)),
        )
        .order_by('day')
    )
    activity = [
        {
            'day': row['day'].strftime('%d %b') if row['day'] else '—',
            'date': row['day'].strftime('%d %b') if row['day'] else '—',
            'screened': row['total'],
            'total': row['total'],
            'cleared': row['completed'],
            'flagged': row['pending'] + row['failed'],
            'highRisk': row['failed'],
        }
        for row in daily_raw
    ]

    return {
        'summary': {
            'total_documents': total_documents,
            'total_screenings': total_screenings,
            'completed_screenings': completed_screenings,
            'pending_screenings': pending_screenings,
            'failed_screenings': failed_screenings,
            'avg_ocr_confidence': avg_ocr_confidence,
        },
        'doc_distribution': doc_distribution,
        'validation_distribution': validation_distribution,
        'top_indicators': top_indicators,
        'activity': activity,
    }


class DashboardAnalyticsView(APIView):
    """Return real MySQL operational statistics for the Officer Dashboard."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        days = _parse_days(request.query_params.get('range'), default_days=7)
        metrics = _compute_real_metrics(request.user, days=days)
        s = metrics['summary']

        kpis = [
            {
                'id': 'documents',
                'label': 'Uploaded Documents',
                'displayValue': str(s['total_documents']),
                'trend': 'Private Storage',
                'tone': 'blue',
                'icon': 'ScanText',
            },
            {
                'id': 'completed',
                'label': 'Completed Screenings',
                'displayValue': str(s['completed_screenings']),
                'trend': f"of {s['total_screenings']} total",
                'tone': 'green',
                'icon': 'CheckCircle2',
            },
            {
                'id': 'pending',
                'label': 'Pending Screenings',
                'displayValue': str(s['pending_screenings']),
                'trend': 'Awaiting OCR / Review',
                'tone': 'amber',
                'icon': 'AlertTriangle',
            },
            {
                'id': 'failed',
                'label': 'Failed Screenings',
                'displayValue': str(s['failed_screenings']),
                'trend': (
                    f"Avg OCR {s['avg_ocr_confidence']}%"
                    if s['avg_ocr_confidence'] is not None
                    else 'No OCR runs yet'
                ),
                'tone': 'danger',
                'icon': 'Flag',
            },
        ]

        return success_response(
            data={
                'summary': s,
                'kpis': kpis,
                'activity': metrics['activity'],
                'riskDistribution': metrics['validation_distribution'],
                'documentTypes': metrics['doc_distribution'],
                'topIndicators': metrics['top_indicators'],
            },
            message='Dashboard metrics retrieved successfully',
        )


class ReportsAnalyticsView(APIView):
    """Return real MySQL aggregations for Reports & Analytics."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        days = _parse_days(request.query_params.get('range'), default_days=30)
        metrics = _compute_real_metrics(request.user, days=days)
        s = metrics['summary']

        kpis = [
            {'id': 'total', 'label': 'Uploaded Documents', 'value': str(s['total_documents']), 'delta': 'MySQL live', 'tone': 'blue'},
            {'id': 'cleared', 'label': 'Completed Screenings', 'value': str(s['completed_screenings']), 'delta': f"of {s['total_screenings']} cases", 'tone': 'green'},
            {'id': 'flagged', 'label': 'Pending Screenings', 'value': str(s['pending_screenings']), 'delta': 'In pipeline', 'tone': 'amber'},
            {'id': 'high', 'label': 'Failed Screenings', 'value': str(s['failed_screenings']), 'delta': 'Requires attention', 'tone': 'danger'},
            {
                'id': 'suspicious',
                'label': 'Avg OCR Confidence',
                'value': f"{s['avg_ocr_confidence']}%" if s['avg_ocr_confidence'] is not None else '—',
                'delta': 'Extracted fields',
                'tone': 'purple',
            },
        ]

        outcomes = [
            {
                'name': item['name'],
                'value': item['value'],
                'percent': f"{item['percent']}%",
                'color': item['color'],
            }
            for item in metrics['validation_distribution']
        ]

        insights = []
        if s['total_documents'] == 0:
            insights.append('No documents uploaded yet. Upload a document in New Screening to generate live metrics.')
        else:
            insights.append(f"{s['total_documents']} private document(s) stored and {s['total_screenings']} screening case(s) recorded.")
            if s['avg_ocr_confidence'] is not None:
                insights.append(f"Measured mean OCR confidence across processed documents is {s['avg_ocr_confidence']}%.")
            if metrics['top_indicators']:
                top = metrics['top_indicators'][0]
                insights.append(f"Most frequent validation finding: {top['label']} ({top['count']} occurrence(s)).")

        return success_response(
            data={
                'summary': s,
                'kpis': kpis,
                'trends': metrics['activity'],
                'outcomes': outcomes,
                'docDistribution': metrics['doc_distribution'],
                'topIssues': metrics['top_indicators'],
                'insights': insights,
            },
            message='Reports analytics retrieved successfully',
        )
