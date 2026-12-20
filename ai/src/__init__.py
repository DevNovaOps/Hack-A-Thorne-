"""VeriShield AI — Independent Forensic Engine public API."""

from .base import BaseForensicModel, ForensicPrediction, ModelMetadata
from .errors import (
    AIEngineError,
    CheckpointIntegrityError,
    CheckpointMissingError,
    DependencyMissingError,
    InferenceExecutionError,
    InvalidInputError,
    ModelUnavailableError,
    UnsupportedFormatError,
)
from .inference.device import get_device_info, release_device_cache, resolve_device
from .registry import clear_model_cache, get_model, list_models, load_engine_config

__all__ = [
    'AIEngineError',
    'BaseForensicModel',
    'CheckpointIntegrityError',
    'CheckpointMissingError',
    'DependencyMissingError',
    'ForensicPrediction',
    'InferenceExecutionError',
    'InvalidInputError',
    'ModelMetadata',
    'ModelUnavailableError',
    'UnsupportedFormatError',
    'clear_model_cache',
    'get_device_info',
    'get_model',
    'list_models',
    'load_engine_config',
    'release_device_cache',
    'resolve_device',
]
