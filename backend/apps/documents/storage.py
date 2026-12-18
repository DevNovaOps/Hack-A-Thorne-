"""Private document storage abstraction with path-traversal protection."""

import os
import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.utils import timezone


class PrivateDocumentStorage:
    """Encapsulate private local file storage (swappable for cloud object storage in later phases)."""

    def __init__(self, base_location: Path | str | None = None):
        self._explicit_location = Path(base_location).resolve() if base_location else None

    @property
    def base_location(self) -> Path:
        root = self._explicit_location or Path(settings.PRIVATE_MEDIA_ROOT).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    @property
    def _storage(self) -> FileSystemStorage:
        return FileSystemStorage(location=str(self.base_location))

    def build_relative_path(self, user_id, extension: str) -> tuple[str, str]:
        """Generate a randomized UUID storage filename and partitioned relative path."""
        now = timezone.now()
        stored_filename = f'{uuid.uuid4().hex}{extension}'
        rel_path = f'documents/{user_id}/{now:%Y}/{now:%m}/{stored_filename}'
        return stored_filename, rel_path

    def _safe_resolve(self, relative_path: str) -> Path:
        """Ensure resolved path never escapes PRIVATE_MEDIA_ROOT."""
        normalized = str(relative_path or '').lstrip('/\\')
        root = self.base_location
        candidate = (root / normalized).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValidationError('Invalid storage path.') from exc
        return candidate

    def save_file(self, uploaded_file, user_id, extension: str) -> tuple[str, str]:
        """Persist uploaded file under a randomized private path."""
        stored_filename, rel_path = self.build_relative_path(user_id, extension)
        self._safe_resolve(rel_path)
        uploaded_file.seek(0)
        saved_path = self._storage.save(rel_path, uploaded_file)
        return os.path.basename(saved_path), saved_path.replace('\\', '/')

    def open_file(self, relative_path: str):
        """Open a private document file safely for authenticated streaming."""
        full_path = self._safe_resolve(relative_path)
        if not full_path.is_file():
            raise FileNotFoundError(f'Private document not found: {relative_path}')
        return open(full_path, 'rb')

    def exists(self, relative_path: str) -> bool:
        """Check whether a private stored file exists."""
        full_path = self._safe_resolve(relative_path)
        return full_path.is_file()

    def delete_file(self, relative_path: str) -> None:
        """Delete a private stored file if present."""
        if not relative_path:
            return
        full_path = self._safe_resolve(relative_path)
        if full_path.is_file():
            full_path.unlink()


private_document_storage = PrivateDocumentStorage()
