"""Typed exception hierarchy for the independent VeriShield AI forensic engine."""


class AIEngineError(Exception):
    """Base error for all AI forensic engine failures."""

    code = 'AI_ENGINE_ERROR'


class DependencyMissingError(AIEngineError):
    """Raised when required ML runtime packages (e.g., torch, timm, jpegio) are unavailable."""

    code = 'DEPENDENCY_MISSING'


class CheckpointMissingError(AIEngineError):
    """Raised when an expected local model checkpoint file does not exist."""

    code = 'CHECKPOINT_MISSING'


class CheckpointIntegrityError(AIEngineError):
    """Raised when a local model checkpoint fails checksum validation."""

    code = 'CHECKPOINT_INTEGRITY_FAILED'


class InvalidInputError(AIEngineError):
    """Raised when supplied image input is empty, corrupted, or malformed."""

    code = 'INVALID_INPUT'


class UnsupportedFormatError(AIEngineError):
    """Raised when an input format is not supported by the selected forensic model."""

    code = 'UNSUPPORTED_FORMAT'


class ModelUnavailableError(AIEngineError):
    """Raised when a model is disabled or blocked by upstream dependency/licensing constraints."""

    code = 'MODEL_UNAVAILABLE'


class InferenceExecutionError(AIEngineError):
    """Raised when model forward execution fails at runtime."""

    code = 'INFERENCE_FAILED'
