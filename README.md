# Clinix — Healthcare SaaS monorepo

Clinix is a multi-tenant clinic management platform for clinical teams, patients and healthcare organizations.

## Repository layout

- `backend/`: FastAPI, SQLAlchemy and Alembic.
- `frontend/`: React, TypeScript and Vite.
- `docs/`: architecture, security, operations and product documentation.
- `ops/`: PostgreSQL backup and restore utilities.

## Local development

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

## Security and compliance

Read `SECURITY_DEPLOYMENT.md` and the security, infrastructure and compliance documents under `docs/` before operating a deployment. Security controls do not by themselves establish HIPAA, GDPR, SOC 2 or ISO 27001 certification. Each customer deployment requires jurisdiction-specific legal, contractual and operational review.
