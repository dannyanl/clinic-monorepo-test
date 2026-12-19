# Production security deployment checklist

This checklist applies to the isolated audit branch. It does not authorize a production deployment.

## Required environment configuration

- Set `ENVIRONMENT=production` (or `staging`).
- Generate independent random values for `SECRET_KEY` and `SIGNED_LINK_SECRET`; never reuse either value in another environment.
- Set unique bootstrap passwords for `FIRST_ADMIN_PASSWORD` and `SUPERADMIN_PASSWORD`. Rotate/remove bootstrap credentials after initial account provisioning according to the deployment process.
- Set `TOTP_ENCRYPTION_KEY` to a valid Fernet key. Back it up securely: losing it makes stored authenticator secrets unrecoverable.
- Set `PUBLIC_FRONTEND_URL` and every `BACKEND_CORS_ORIGINS` entry to the exact HTTPS frontend origin(s). Do not use wildcard origins.
- Set `REDIS_URL` to a valid shared Redis service reachable by every API worker. Use TLS (`rediss://`) when Redis traffic crosses an untrusted network. Production startup intentionally fails if Redis is missing or malformed because per-process memory limits are not shared.
- Set `UPLOAD_DIR` to an absolute path on private persistent storage and set `UPLOAD_STORAGE_DURABLE=true` only after the mount/object store and its restore procedure have been verified. The application now refuses production startup when this explicit durability declaration is missing.
- Keep database, SMTP, payment, SMS, and observability credentials in the hosting provider's secret store, not in source control, image layers, or logs.

## Edge proxy and transport

- Terminate TLS at a maintained reverse proxy/load balancer and redirect all HTTP traffic to HTTPS.
- Configure Uvicorn proxy-header handling only for the actual trusted proxy addresses (for example, its `--forwarded-allow-ips` setting). Never trust arbitrary client-supplied `X-Forwarded-For` headers; rate-limit keys must use the real client address supplied by a trusted proxy.
- Expose the API only through the intended proxy. Restrict direct access to the application port.
- Keep the production CORS allowlist narrow. CORS is not an authorization mechanism.
- The API authenticates with explicit bearer headers rather than ambient authentication cookies; if cookie-based authentication is introduced, add CSRF tokens and SameSite/Secure/HttpOnly cookie controls before enabling it.

## Medical file storage

- Keep `UPLOAD_DIR` outside the web root and on private persistent storage. Do not expose the upload directory through static hosting.
- Do not treat a container filesystem or ephemeral disk as durable medical storage. A successful database backup does not protect uploaded files.
- Restrict filesystem permissions to the application service account. Use encrypted disks/object storage and encrypted backups; apply retention and access controls appropriate for medical records.
- Preserve the upload size limit and content/signature validation. Do not enable executable or legacy document formats without a safe parser and dedicated tests.
- For multi-instance deployments, use a shared private object store or a deliberately shared encrypted volume; a container-local directory is not durable or shared.
- Test file backup restoration separately from PostgreSQL restoration before setting `UPLOAD_STORAGE_DURABLE=true`.

## Abuse protection and observability

- Keep route-level limits on login, registration, refresh, password reset, verification, and other expensive/public endpoints.
- Monitor Redis availability and rate-limit failures. Do not silently fall back to per-process memory in production.
- Keep application logs structured and free of passwords, bearer tokens, reset links, patient identifiers, and medical content. Log redaction covers sensitive field names and common free-text token/email patterns; it is defense-in-depth, not permission to log PHI.
- Keep PHI access records in the dedicated append-only audit tables, not general application logs.
- Keep Sentry `send_default_pii=False`; review any manually attached event context before enabling additional integrations.

## Database operations

- Run Alembic migrations as a controlled release step and verify the target revision before serving traffic.
- Take encrypted, access-restricted backups and periodically perform a restore drill in an isolated environment. A successful backup job alone does not prove recoverability.
- Do not use destructive migration downgrades as the normal rollback strategy for patient or audit data. Prefer a tested forward-fix or a verified database restore plan.

## Release verification

- Verify HTTPS redirect, HSTS, CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store`.
- Verify allowed and disallowed CORS preflights, login lockout, shared Redis rate limiting across workers, malformed/oversized upload rejection, and absence of secrets/PHI in logs.
- Verify database backup restoration and file-storage restoration separately before production approval.
