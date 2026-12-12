import logging
import re
import sys
from collections.abc import Mapping

import structlog

from app.config.settings import settings


_SENSITIVE_KEY = re.compile(
    r"(?:password|passwd|secret|token|authorization|cookie|api[_-]?key|"
    r"patient|medical|diagnosis|prescription|date[_-]?of[_-]?birth|"
    r"phone|email|address|ssn|insurance|access[_-]?code)",
    re.IGNORECASE,
)
_REDACTED = "[REDACTED]"


def _redact(value):
    if isinstance(value, Mapping):
        return {
            key: (_REDACTED if _SENSITIVE_KEY.search(str(key)) else _redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact(item) for item in value)
    return value


def redact_sensitive_fields(_, __, event_dict):
    """Redact structured credentials and patient data before any log renderer."""
    return _redact(event_dict)


def configure_logging() -> None:
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=logging.INFO if settings.ENVIRONMENT == "production" else logging.DEBUG,
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            redact_sensitive_fields,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer()
            if settings.ENVIRONMENT == "production"
            else structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


log = structlog.get_logger("clinic")
