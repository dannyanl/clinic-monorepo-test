import os
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.config.settings import settings


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _reject_symlink_components(path: Path, root: Path) -> None:
    """Reject symlinks in every existing path component below the storage root."""
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise ValueError("Storage path escapes upload directory") from exc
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Symbolic links are not allowed in medical storage paths")


def save_upload(file: UploadFile, *, subdir: str = "general") -> tuple[str, int]:
    # Never allow caller-controlled path components in the storage directory.
    safe_subdir = Path(subdir)
    if safe_subdir.is_absolute() or ".." in safe_subdir.parts:
        raise ValueError("Invalid storage subdirectory")
    root = Path(settings.UPLOAD_DIR).resolve()
    base = root / safe_subdir
    _ensure_dir(base)
    _reject_symlink_components(base, root)
    base = base.resolve()
    try:
        base.relative_to(root)
    except ValueError as exc:
        raise ValueError("Storage subdirectory escapes upload directory") from exc
    ext = os.path.splitext(file.filename or "")[1].lower()
    if len(ext) > 10 or not ext[1:].isalnum():
        ext = ""
    target = base / f"{uuid4().hex}{ext}"
    try:
        with target.open("xb") as out:
            shutil.copyfileobj(file.file, out)
        return str(target), target.stat().st_size
    except BaseException:
        # A failed or interrupted copy must never leave an orphaned partial PHI file.
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def open_for_download(storage_path: str) -> Path:
    root = Path(settings.UPLOAD_DIR).resolve()
    # abspath normalizes traversal without following symlinks. Check the lexical
    # path first, then reject symlinks before resolving the final target.
    candidate = Path(os.path.abspath(storage_path))
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise PermissionError("Storage path escapes upload directory") from exc
    _reject_symlink_components(candidate, root)
    resolved = candidate.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PermissionError("Storage path escapes upload directory") from exc
    if not resolved.is_file():
        raise FileNotFoundError(storage_path)
    return resolved
