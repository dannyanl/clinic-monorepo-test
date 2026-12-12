"""Strict validation for medical uploads.

Checks file structure, declared MIME type and extension. Legacy binary DOC files
are intentionally unsupported until a dedicated parser is introduced.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MIME_EXTENSIONS = {
    "application/pdf": {".pdf"},
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "image/webp": {".webp"},
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": {".docx"},
    "text/plain": {".txt"},
}


def validate_medical_upload(filename: str | None, mime_type: str, content: bytes) -> bool:
    """Return True only when extension, MIME and complete file structure agree."""
    suffix = Path((filename or "").replace("\\", "/")).suffix.lower()
    if not content or suffix not in MIME_EXTENSIONS.get(mime_type, set()):
        return False

    try:
        if mime_type == "application/pdf":
            if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-2048:]:
                return False
            eof = content.rfind(b"%%EOF")
            if content[eof + 5 :].strip(b"\r\n\t "):
                return False
            reader = PdfReader(io.BytesIO(content), strict=False)
            if reader.is_encrypted:
                return False
            _ = len(reader.pages)
            return True

        if mime_type.startswith("image/"):
            expected = {
                "image/jpeg": "JPEG",
                "image/png": "PNG",
                "image/webp": "WEBP",
            }[mime_type]
            with Image.open(io.BytesIO(content)) as image:
                if image.format != expected:
                    return False
                image.verify()
            if mime_type == "image/jpeg" and not content.endswith(b"\xff\xd9"):
                return False
            if mime_type == "image/png" and not content.endswith(bytes.fromhex("0000000049454e44ae426082")):
                return False
            if mime_type == "image/webp" and (
                len(content) < 12 or int.from_bytes(content[4:8], "little") + 8 != len(content)
            ):
                return False
            return True

        if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    return False
                if archive.testzip() is not None:
                    return False
                eocd = content.rfind(bytes.fromhex("504b0506"))
                if eocd < 0 or eocd + 22 > len(content):
                    return False
                comment_length = int.from_bytes(content[eocd + 20 : eocd + 22], "little")
                return eocd + 22 + comment_length == len(content)

        if mime_type == "text/plain":
            if b"\x00" in content:
                return False
            content.decode("utf-8")
            return True
    except (ValueError, OSError, UnidentifiedImageError, PdfReadError, zipfile.BadZipFile, UnicodeDecodeError):
        return False
    except Exception:
        return False
    return False
