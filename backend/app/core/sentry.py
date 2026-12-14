import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from app.config.settings import settings

def init_sentry() -> None:
    if settings.SENTRY_DSN:
        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            environment=settings.ENVIRONMENT,
            integrations=[FastApiIntegration()],
            traces_sample_rate=max(0.0, min(settings.SENTRY_TRACES_SAMPLE_RATE, 1.0)),
            send_default_pii=False,
        )
