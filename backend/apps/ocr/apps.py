import logging
import sys
import threading

from django.apps import AppConfig

logger = logging.getLogger(__name__)
_WARMUP_STARTED = False


def _warmup_ocr_models():
    """Pre-load primary RapidOCR PP-OCRv5 EN & Lingua detector on runserver boot so first upload is fast."""
    try:
        from apps.ocr.services.engine import get_rapidocr_v3
        from apps.ocr.services.language import get_language_detector

        get_language_detector()
        get_rapidocr_v3()
        logger.info('OCR primary models warmed in memory.')
    except Exception as exc:
        logger.debug('OCR background warmup skipped: %s', exc)


class OcrConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.ocr'
    verbose_name = 'OCR & Extraction'

    def ready(self):
        global _WARMUP_STARTED
        # Warm models only for the live HTTP server, never during test/migrate/check commands
        if not _WARMUP_STARTED and 'runserver' in sys.argv:
            _WARMUP_STARTED = True
            t = threading.Thread(target=_warmup_ocr_models, name='ocr-warmup', daemon=True)
            t.start()
