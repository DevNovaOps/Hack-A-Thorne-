"""End-to-end independent 1:1 face verification pipeline (zero Django/React dependencies).

Never persists or returns raw facial embeddings; embeddings live strictly in local memory
during the comparison call.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import numpy as np

from .configuration import FaceEngineConfig
from .detector import YuNetFaceDetector
from .embedding import SFaceEmbedder
from .exceptions import MultipleFacesError
from .liveness import MiniFASNetLivenessAssessor
from .preprocessing import decode_image_bytes_to_bgr
from .quality import assess_face_quality
from .similarity import cosine_similarity, evaluate_similarity_outcome


class FaceVerificationPipeline:
    """Thread-safe singleton-friendly orchestrator for detection, quality, alignment, embedding, similarity & PAD."""

    def __init__(self, cfg: FaceEngineConfig | None = None) -> None:
        self.cfg = cfg or FaceEngineConfig.from_env()
        self.detector = YuNetFaceDetector(self.cfg)
        self.embedder = SFaceEmbedder(self.cfg)
        self.liveness = MiniFASNetLivenessAssessor(self.cfg)

    def get_status(self) -> dict[str, Any]:
        return {
            'detector': self.detector.metadata(),
            'embedder': self.embedder.metadata(),
            'liveness': self.liveness.metadata(),
            'threshold_version': self.cfg.threshold_version,
            'threshold_calibrated': self.cfg.threshold_calibrated,
            'cosine_match_threshold': self.cfg.cosine_match_threshold,
            'cosine_no_match_threshold': self.cfg.cosine_no_match_threshold,
        }

    def _public_face_dict(self, face: dict[str, Any] | None, face_count: int) -> dict[str, Any]:
        if face is None:
            return {'detected': False, 'face_count': face_count, 'bbox': None, 'normalized_bbox': None, 'landmarks': None, 'detection_score': None}
        return {
            'detected': True,
            'face_count': face_count,
            'bbox': face['bbox'],
            'normalized_bbox': face['normalized_bbox'],
            'landmarks': face['landmarks'],
            'detection_score': face['detection_score'],
        }

    def verify_bytes(
        self,
        document_bytes: bytes,
        selfie_bytes: bytes,
        *,
        portrait_box_hint: dict[str, Any] | list[int] | None = None,
        capture_source: str = 'upload',
    ) -> dict[str, Any]:
        """Run full 1:1 verification pipeline on document image/portrait and selfie image bytes."""
        t0 = time.perf_counter()
        stages: list[dict[str, Any]] = []

        # Stage 1: Decode inputs (preserve higher native resolution for document scans containing small portraits)
        doc_max_dim = max(self.cfg.max_input_dim, self.cfg.max_document_input_dim)
        doc_bgr, doc_meta = decode_image_bytes_to_bgr(document_bytes, max_dim=doc_max_dim)
        selfie_bgr, selfie_meta = decode_image_bytes_to_bgr(selfie_bytes, max_dim=self.cfg.max_input_dim)

        # Stage 2: Optional crop around Phase 4 portrait region hint to reduce ghost-photo confusion
        doc_crop_offset = (0, 0)
        doc_search_bgr = doc_bgr
        if isinstance(portrait_box_hint, dict) and all(isinstance(portrait_box_hint.get(k), (int, float)) for k in ('nx1', 'ny1', 'nx2', 'ny2')):
            dh, dw = doc_bgr.shape[:2]
            pad_x = int(round((portrait_box_hint['nx2'] - portrait_box_hint['nx1']) * dw * 0.25))
            pad_y = int(round((portrait_box_hint['ny2'] - portrait_box_hint['ny1']) * dh * 0.25))
            x1 = max(0, int(round(portrait_box_hint['nx1'] * dw)) - pad_x)
            y1 = max(0, int(round(portrait_box_hint['ny1'] * dh)) - pad_y)
            x2 = min(dw, int(round(portrait_box_hint['nx2'] * dw)) + pad_x)
            y2 = min(dh, int(round(portrait_box_hint['ny2'] * dh)) + pad_y)
            if x2 - x1 >= 48 and y2 - y1 >= 48:
                doc_search_bgr = doc_bgr[y1:y2, x1:x2]
                doc_crop_offset = (x1, y1)

        # Stage 3: Face detection (document falls back to full page if cropped hint found 0 faces)
        doc_faces = self.detector.detect(doc_search_bgr)
        used_full_page_fallback = False
        if not doc_faces and doc_crop_offset != (0, 0):
            doc_faces = self.detector.detect(doc_bgr)
            doc_search_bgr = doc_bgr
            doc_crop_offset = (0, 0)
            used_full_page_fallback = True
        # Map document face box back to full document coordinates for accurate UI overlay
        if doc_faces and doc_crop_offset != (0, 0):
            ox, oy = doc_crop_offset
            dh, dw = doc_bgr.shape[:2]
            primary_local = doc_faces[0]
            bx1, by1, bx2, by2 = primary_local['bbox']
            mapped_doc_face = {
                **primary_local,
                'bbox': [bx1 + ox, by1 + oy, bx2 + ox, by2 + oy],
                'normalized_bbox': {
                    'nx1': round((bx1 + ox) / max(1, dw), 4),
                    'ny1': round((by1 + oy) / max(1, dh), 4),
                    'nx2': round((bx2 + ox) / max(1, dw), 4),
                    'ny2': round((by2 + oy) / max(1, dh), 4),
                    'image_width': int(dw),
                    'image_height': int(dh),
                },
                'landmarks': [[round(pt[0] + ox, 1), round(pt[1] + oy, 1)] for pt in primary_local['landmarks']],
            }
        else:
            mapped_doc_face = doc_faces[0] if doc_faces else None

        stages.append({
            'stage': 'document_portrait_detection',
            'status': 'COMPLETED' if doc_faces else 'NO_FACE_DETECTED',
            'face_count': len(doc_faces),
            'used_full_page_fallback': used_full_page_fallback,
        })

        selfie_faces = self.detector.detect(selfie_bgr)
        stages.append({
            'stage': 'selfie_face_detection',
            'status': 'MULTIPLE_FACES_DETECTED' if len(selfie_faces) > 1 else ('COMPLETED' if selfie_faces else 'NO_FACE_DETECTED'),
            'face_count': len(selfie_faces),
        })

        # Reject ambiguous multi-face selfie inputs explicitly
        if len(selfie_faces) > 1:
            raise MultipleFacesError(
                f'Ambiguous selfie: detected {len(selfie_faces)} faces. Please capture a photo with only one person visible.'
            )

        doc_face_local = doc_faces[0] if doc_faces else None
        selfie_face = selfie_faces[0] if selfie_faces else None

        # Stage 4: Quality checks (independent per source: GOOD / DEGRADED (usable) / UNUSABLE)
        doc_quality = assess_face_quality(doc_search_bgr, doc_face_local, cfg=self.cfg)
        selfie_quality = assess_face_quality(selfie_bgr, selfie_face, cfg=self.cfg)
        doc_tier = doc_quality.get('quality_tier', 'UNUSABLE')
        selfie_tier = selfie_quality.get('quality_tier', 'UNUSABLE')
        doc_q_stage = (
            'NO_FACE_DETECTED'
            if doc_face_local is None
            else ('COMPLETED' if doc_tier == 'GOOD' else ('DEGRADED_USABLE' if doc_tier == 'DEGRADED' else 'INSUFFICIENT_EVIDENCE'))
        )
        selfie_q_stage = (
            'NO_FACE_DETECTED'
            if selfie_face is None
            else ('COMPLETED' if selfie_tier == 'GOOD' else ('DEGRADED_USABLE' if selfie_tier == 'DEGRADED' else 'INSUFFICIENT_EVIDENCE'))
        )
        stages.append({
            'stage': 'document_image_quality_assessment',
            'status': doc_q_stage,
            'quality_status': doc_quality.get('overall_status', 'UNKNOWN'),
        })
        stages.append({
            'stage': 'selfie_image_quality_assessment',
            'status': selfie_q_stage,
            'quality_status': selfie_quality.get('overall_status', 'UNKNOWN'),
        })

        # Stage 5: Liveness / Presentation-Attack Assessment (independent of similarity!)
        liveness_result = self.liveness.assess(selfie_bgr, selfie_face, capture_source=capture_source)

        # Missing face -> honest INCONCLUSIVE without fake scores or falsely completed downstream stages
        if doc_face_local is None or selfie_face is None:
            stages.append({'stage': 'face_alignment', 'status': 'SKIPPED'})
            stages.append({'stage': 'embedding_generation', 'status': 'SKIPPED'})
            stages.append({'stage': 'similarity_analysis', 'status': 'INSUFFICIENT_EVIDENCE'})
            stages.append({'stage': 'liveness_assessment', 'status': liveness_result['status']})
            stages.append({'stage': 'officer_review', 'status': 'PENDING'})
            elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
            missing = []
            if doc_face_local is None:
                missing.append('document portrait')
            if selfie_face is None:
                missing.append('selfie')
            return {
                'verification_status': 'INCONCLUSIVE',
                'presentation_status': 'INSUFFICIENT EVIDENCE',
                'similarity_interpretation': 'NOT AVAILABLE',
                'calibration_status': 'CALIBRATED' if self.cfg.threshold_calibrated else 'UNCALIBRATED',
                'model_name': self.embedder.metadata()['name'],
                'model_version': self.embedder.metadata()['version'],
                'detector_model': self.detector.metadata()['name'],
                'similarity_metric': 'cosine',
                'similarity_score': None,
                'threshold_version': self.cfg.threshold_version,
                'threshold_calibrated': self.cfg.threshold_calibrated,
                'document_face': self._public_face_dict(mapped_doc_face, len(doc_faces)),
                'selfie_face': self._public_face_dict(selfie_face, len(selfie_faces)),
                'document_quality': doc_quality,
                'selfie_quality': selfie_quality,
                'liveness': liveness_result,
                'manual_review_required': True,
                'explanation': f'No face detected in: {", ".join(missing)}. Cannot perform 1:1 biometric comparison.',
                'probability_disclaimer': (
                    'No similarity score was computed because a face was missing in one or both inputs.'
                ),
                'document_image_meta': doc_meta,
                'selfie_image_meta': selfie_meta,
                'stages': stages,
                'processing_time_ms': elapsed_ms,
            }

        # Stage 6: Alignment + in-memory 128-D deep embeddings (discarded immediately on return!)
        _, doc_emb = self.embedder.extract_embedding(doc_search_bgr, doc_face_local)
        _, selfie_emb = self.embedder.extract_embedding(selfie_bgr, selfie_face)
        stages.append({'stage': 'face_alignment', 'status': 'COMPLETED'})
        stages.append({'stage': 'embedding_generation', 'status': 'COMPLETED', 'embedding_dim': int(doc_emb.size)})

        # Stage 7: Cosine similarity comparison
        raw_sim = cosine_similarity(doc_emb, selfie_emb)
        # Explicitly drop embedding references immediately after computing scalar similarity
        del doc_emb, selfie_emb
        sim_eval = evaluate_similarity_outcome(
            raw_sim,
            doc_quality=doc_quality,
            selfie_quality=selfie_quality,
            cfg=self.cfg,
        )
        stages.append({
            'stage': 'similarity_analysis',
            'status': sim_eval.get('similarity_stage_status') or sim_eval['presentation_status'].replace(' ', '_'),
        })
        liveness_stage_status = (
            'NOT_VERIFIED' if liveness_result['status'] == 'LIVENESS_NOT_VERIFIED' else liveness_result['status']
        )
        stages.append({'stage': 'liveness_assessment', 'status': liveness_stage_status})
        stages.append({'stage': 'officer_review', 'status': 'PENDING_REVIEW'})

        # Final status integrates liveness honestly without hiding identity similarity outcome
        l_status = liveness_result['status']
        if l_status in {'PRINT_ATTACK_SUSPECTED', 'SCREEN_REPLAY_SUSPECTED', 'LIVENESS_REVIEW'}:
            final_status = 'LIVENESS_REVIEW'
            presentation_status = sim_eval['presentation_status'] if sim_eval['outcome'] == 'MATCH' else 'REVIEW REQUIRED'
            manual_review = True
        elif l_status == 'LIVENESS_NOT_VERIFIED' and sim_eval['outcome'] == 'MATCH':
            final_status = 'LIVENESS_NOT_VERIFIED'
            presentation_status = sim_eval['presentation_status']
            manual_review = True
        else:
            final_status = sim_eval['outcome']
            presentation_status = sim_eval['presentation_status']
            manual_review = bool(sim_eval['manual_review_required']) or (l_status != 'LIVE_EVIDENCE')

        elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
        return {
            'verification_status': final_status,
            'presentation_status': presentation_status,
            'similarity_interpretation': sim_eval['similarity_interpretation'],
            'calibration_status': sim_eval['calibration_status'],
            'model_name': sim_eval['model_name'],
            'model_version': sim_eval['model_version'],
            'detector_model': self.detector.metadata()['name'],
            'similarity_metric': sim_eval['similarity_metric'],
            'similarity_score': sim_eval['similarity_score'],
            'threshold_version': sim_eval['threshold_version'],
            'threshold_calibrated': sim_eval['threshold_calibrated'],
            'match_threshold': sim_eval['match_threshold'],
            'no_match_threshold': sim_eval['no_match_threshold'],
            'document_face': self._public_face_dict(mapped_doc_face, len(doc_faces)),
            'selfie_face': self._public_face_dict(selfie_face, len(selfie_faces)),
            'document_quality': doc_quality,
            'selfie_quality': selfie_quality,
            'liveness': liveness_result,
            'manual_review_required': manual_review,
            'explanation': sim_eval['explanation'],
            'probability_disclaimer': sim_eval['probability_disclaimer'],
            'document_image_meta': doc_meta,
            'selfie_image_meta': selfie_meta,
            'stages': stages,
            'processing_time_ms': elapsed_ms,
        }


_PIPELINE_SINGLETON: FaceVerificationPipeline | None = None
_PIPELINE_LOCK = threading.Lock()


def get_face_pipeline() -> FaceVerificationPipeline:
    global _PIPELINE_SINGLETON
    if _PIPELINE_SINGLETON is None:
        with _PIPELINE_LOCK:
            if _PIPELINE_SINGLETON is None:
                _PIPELINE_SINGLETON = FaceVerificationPipeline()
    return _PIPELINE_SINGLETON
