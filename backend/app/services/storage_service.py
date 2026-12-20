"""Private S3-compatible storage for medical files, with legacy local-file support."""
import os
import shutil
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import boto3
from botocore.config import Config
from fastapi import UploadFile

from app.config.settings import settings


def s3_is_configured() -> bool:
    return all((
        settings.S3_ENDPOINT,
        settings.S3_BUCKET_NAME,
        settings.S3_REGION,
        settings.S3_ACCESS_KEY_ID,
        settings.S3_SECRET_ACCESS_KEY,
    ))


def _s3_client():
    if not s3_is_configured():
        raise RuntimeError("Private object storage is not configured")
    return boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT.rstrip("/"),
        region_name=settings.S3_REGION,
        aws_access_key_id=settings.S3_ACCESS_KEY_ID,
        aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 3, "mode": "standard"},
            connect_timeout=5,
            read_timeout=30,
        ),
    )


def check_s3_bucket() -> None:
    """Verify credentials and bucket access without exposing credentials."""
    _s3_client().head_bucket(Bucket=settings.S3_BUCKET_NAME)


def _safe_key(subdir: str, filename: str | None = None) -> str:
    safe_subdir = Path(subdir)
    if safe_subdir.is_absolute() or ".." in safe_subdir.parts:
        raise ValueError("Invalid storage subdirectory")
    ext = os.path.splitext(filename or "")[1].lower()
    if len(ext) > 10 or not ext[1:].isalnum():
        ext = ""
    return "/".join((*safe_subdir.parts, f"{uuid4().hex}{ext}"))


def save_bytes(content: bytes, *, subdir: str, filename: str | None = None,
               content_type: str | None = None) -> tuple[str, int]:
    if not content:
        raise ValueError("Cannot store an empty medical file")
    key = _safe_key(subdir, filename)
    if s3_is_configured():
        try:
            _s3_client().put_object(
                Bucket=settings.S3_BUCKET_NAME,
                Key=key,
                Body=content,
                ContentLength=len(content),
                ContentType=content_type or "application/octet-stream",
            )
        except Exception as exc:
            raise RuntimeError("Private object storage upload failed") from exc
        return f"s3://{settings.S3_BUCKET_NAME}/{key}", len(content)

    # Local storage is retained only for development/test compatibility.
    if settings.ENVIRONMENT.lower() in {"production", "prod", "staging"}:
        raise RuntimeError("Private S3 storage is required for medical uploads")
    root = Path(settings.UPLOAD_DIR).resolve()
    target_dir = root.joinpath(*Path(subdir).parts)
    target_dir.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(target_dir, root)
    target_dir = target_dir.resolve()
    target_dir.relative_to(root)
    target = target_dir / Path(key).name
    try:
        with target.open("xb") as out:
            out.write(content)
        return str(target), len(content)
    except BaseException:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def save_upload(file: UploadFile, *, subdir: str = "general") -> tuple[str, int]:
    if s3_is_configured():
        content = file.file.read()
        return save_bytes(
            content,
            subdir=subdir,
            filename=file.filename,
            content_type=file.content_type,
        )

    # Preserve the hardened streaming filesystem path for local development.
    safe_subdir = Path(subdir)
    if safe_subdir.is_absolute() or ".." in safe_subdir.parts:
        raise ValueError("Invalid storage subdirectory")
    root = Path(settings.UPLOAD_DIR).resolve()
    base = root.joinpath(*safe_subdir.parts)
    base.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(base, root)
    base = base.resolve()
    base.relative_to(root)
    ext = os.path.splitext(file.filename or "")[1].lower()
    if len(ext) > 10 or not ext[1:].isalnum():
        ext = ""
    target = base / f"{uuid4().hex}{ext}"
    try:
        with target.open("xb") as out:
            shutil.copyfileobj(file.file, out)
        return str(target), target.stat().st_size
    except BaseException:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise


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


def open_for_download(storage_path: str) -> Path:
    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = Path(os.path.abspath(storage_path))
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise PermissionError("Storage path escapes upload directory") from exc
    _reject_symlink_components(candidate, root)
    resolved = candidate.resolve(strict=True)
    resolved.relative_to(root)
    if not resolved.is_file():
        raise FileNotFoundError(storage_path)
    return resolved


def read_stored_file(storage_path: str) -> bytes:
    if storage_path.startswith("s3://"):
        parsed = urlparse(storage_path)
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        if bucket != settings.S3_BUCKET_NAME or not key:
            raise PermissionError("Object storage reference is invalid")
        try:
            result = _s3_client().get_object(Bucket=bucket, Key=key)
            return result["Body"].read()
        except Exception as exc:
            raise RuntimeError("Private object storage download failed") from exc
    return open_for_download(storage_path).read_bytes()


def delete_stored_file(storage_path: str) -> None:
    if storage_path.startswith("s3://"):
        parsed = urlparse(storage_path)
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        if bucket != settings.S3_BUCKET_NAME or not key:
            raise PermissionError("Object storage reference is invalid")
        try:
            _s3_client().delete_object(Bucket=bucket, Key=key)
        except Exception as exc:
            raise RuntimeError("Private object storage deletion failed") from exc
        return
    path = open_for_download(storage_path)
    path.unlink(missing_ok=True)
