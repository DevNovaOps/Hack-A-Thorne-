"""VeriShield AI independent face verification package (YuNet MIT + SFace Apache-2.0 + MiniFASNetV2 Apache-2.0)."""

from .configuration import FaceEngineConfig
from .exceptions import (
    FaceAlignmentError,
    FaceInvalidInputError,
    FaceModelUnavailableError,
    FaceNotDetectedError,
    FaceVerificationError,
    MultipleFacesError,
)
from .pipeline import FaceVerificationPipeline, get_face_pipeline

__all__ = [
    'FaceAlignmentError',
    'FaceEngineConfig',
    'FaceInvalidInputError',
    'FaceModelUnavailableError',
    'FaceNotDetectedError',
    'FaceVerificationError',
    'FaceVerificationPipeline',
    'MultipleFacesError',
    'get_face_pipeline',
]
