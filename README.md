# Clinix — Healthcare SaaS monorepo

Clinix is a multi-tenant clinic management platform for clinical teams, patients and healthcare organizations.

## Repository layout

- `backend/`: FastAPI, SQLAlchemy and Alembic.
- `frontend/`: React, TypeScript and Vite.
- `docs/`: architecture, security, operations and product documentation.
- `ops/`: PostgreSQL backup and restore utilities.

## Run with Docker Compose

Docker Engine and the Docker Compose v2 plugin are required.

1. Copy `.env.example` to `.env`.
2. Replace the database, Redis, application signing and bootstrap administrator secrets with unique values. Keep `.env` out of version control.
3. Build and start the complete stack:

   ```bash
   docker compose up --build -d
   ```

4. Follow initialization:

   ```bash
   docker compose ps
   docker compose logs -f migrate backend frontend
   ```

5. Open `http://localhost:8080`. The frontend calls the API directly using the `VITE_API_URL` build argument (Compose sets it to `http://localhost:8000/api/v1`). The frontend container serves only the static SPA; it does not depend on Docker service DNS. The initial superadmin and clinic administrator are bootstrapped from `SUPERADMIN_PASSWORD`, `FIRST_ADMIN_EMAIL` and `FIRST_ADMIN_PASSWORD`; change these credentials after first access.

Useful commands:

```bash
docker compose logs -f
docker compose exec backend alembic current
docker compose exec backend alembic upgrade head
docker compose down
```

To stop the stack without deleting persistent data, use `docker compose down`. **Do not use `docker compose down -v` unless you intentionally want to delete the PostgreSQL, Redis and uploaded-file volumes.**

PostgreSQL and Redis are internal-only services and are not published to the host. The backend API is published on port `8000` for local browser access; restrict or remove that host mapping when adapting Compose for a remote environment. Database data and uploaded files use named volumes. The frontend is exposed on port `CLINIX_HTTP_PORT` (default `8080`). For internet-facing staging/production, terminate TLS at a trusted reverse proxy/load balancer, set `ENVIRONMENT=staging` or `production`, and supply required HTTPS origins and unique secrets. Do not expose this development configuration directly to the public internet.

The API runs Alembic migrations as a one-shot dependency before startup. Runtime table auto-creation is restricted to development/test; Alembic is authoritative for deployed schemas.

## Local development without Docker

1. Configure backend environment variables from `backend/.env.example`.
2. Configure frontend environment variables from `frontend/.env.example`.
3. Start PostgreSQL and Redis using the development configuration.
4. Apply backend migrations with Alembic.
5. Install backend and frontend dependencies using their respective project manifests.
6. Start the API and frontend development servers.

Use isolated development/test databases and test credentials. Never point local development or CI at customer or production data.

## Commercial model

Clinix is designed as a B2B SaaS product sold to clinics and healthcare organizations through monthly or annual subscriptions. The platform subscription is separate from payments collected by clinics for medical services.

The initial catalog includes Starter (free), Professional, Business and Enterprise. Paid prices, plan limits and feature entitlements are configurable by platform administration. Paid online checkout must not be offered until the actual prices and Stripe SaaS webhook configuration have been reviewed and enabled.

## Product and launch readiness

See [Product Commercial Launch — Phase 12](docs/PRODUCT_COMMERCIAL_LAUNCH_PHASE_12.md) for positioning, sales workflow, onboarding, pricing controls, launch gates and claims policy.

## Final validation and demo operations

See [Phase 36 — Final validation and launch readiness](docs/PHASE_36_FINAL_VALIDATION_LAUNCH_READINESS.md) for release gates and known product boundaries, and [the demo operations runbook](docs/PHASE_36_DEMO_OPERATIONS_RUNBOOK.md) for safe synthetic-data demonstrations. Passing CI does not establish regulatory certification or production readiness.

## Security and compliance

Read `SECURITY_DEPLOYMENT.md` and the security, infrastructure and compliance documents under `docs/` before operating a deployment. Security controls do not by themselves establish HIPAA, GDPR, SOC 2 or ISO 27001 certification. Each customer deployment requires jurisdiction-specific legal, contractual and operational review.
