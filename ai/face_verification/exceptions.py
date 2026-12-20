"""Typed exception hierarchy for the independent VeriShield AI face verification engine."""


class FaceVerificationError(Exception):
    """Base error for face verification engine failures."""

    code = 'FACE_VERIFICATION_ERROR'


class FaceModelUnavailableError(FaceVerificationError):
    """Raised when required face detection, embedding, or liveness weights are missing/corrupt."""

    code = 'MODEL_UNAVAILABLE'


class FaceInvalidInputError(FaceVerificationError):
    """Raised when an input image is empty, corrupted, or has an unsupported format."""

    code = 'INVALID_INPUT'


class FaceNotDetectedError(FaceVerificationError):
    """Raised when no face is found in a required input image."""

    code = 'NO_FACE_DETECTED'


class MultipleFacesError(FaceVerificationError):
    """Raised when an ambiguous multi-face selfie is submitted for 1:1 verification."""

    code = 'MULTIPLE_FACES_DETECTED'


class FaceAlignmentError(FaceVerificationError):
    """Raised when facial landmark alignment fails."""

    code = 'ALIGNMENT_FAILED'
