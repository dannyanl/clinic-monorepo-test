# SaaS Phase 2 — Advanced multi-tenancy

Status: implemented and CI-verified on the isolated audit branch.

## Tenant isolation

- A request is scoped to exactly one resolved tenant. Active memberships in other clinics are not unioned into the same data scope.
- A secondary tenant context is granted only after checking an active `TenantMembership`.
- The effective tenant and role are applied to the request's SQLAlchemy identity with `set_committed_value`; those request-context values are not marked dirty and are not persisted to the global user row.
- Clinic-network grouping is organizational only and never grants PHI access by itself.
- Custom clinic roles are resolved against the active tenant. A custom role assigned by another tenant is rejected; existing home-clinic custom role assignments remain supported.
- Membership roles are limited to doctor, receptionist, nurse, and pharmacist. Clinic administrator and platform administrator roles cannot be delegated through memberships.

## Invitation lifecycle

- Clinic administrators can create a pending membership invitation for an existing staff identity.
- The invited user can list their own pending invitations through `GET /tenants/memberships/invitations`.
- The invited user accepts through `POST /tenants/memberships/{membership_id}/accept` while selecting the invitation's tenant.
- Pending invitations do not grant PHI access. The acceptance route is the only route that accepts a pending membership context.
- Administrators can revoke pending invitations or active memberships; members can revoke their own membership.
- Database constraints enforce allowed membership roles and lifecycle states. New rows default to `pending`.

## Relevant API

- `GET /tenants/memberships` — list memberships for the active clinic administrator.
- `POST /tenants/memberships` — create a pending invitation; accepts `user_id` and optional clinic-specific `role`.
- `GET /tenants/memberships/invitations` — list invitations for the authenticated identity.
- `POST /tenants/memberships/{membership_id}/accept` — accept the matching pending invitation.
- `DELETE /tenants/memberships/{membership_id}` — revoke a membership/invitation within the active clinic, or revoke one's own membership.

## Database

- `0026_tenant_memberships` creates the membership table and backfills legacy home-clinic staff records.
- `0027_membership_invites` removes redundant non-staff membership rows, changes the database default to pending, and adds role/status check constraints.

## Verification

The CI workflow for the final implementation commit passed all three required jobs:
- backend-tests
- postgres-2fa-integration (includes applying the full Alembic chain to PostgreSQL)
- frontend-checks

The test suite covers pending invitation access denial, acceptance by the invited identity only, revocation, clinic-specific roles across separate requests, non-persistence of effective request roles, network isolation, and rejection of administrator role delegation.

## Operational note

This work is on `audit/medical-files-consents` and remains in draft PR #1. It has not been merged or deployed. The production database must apply Alembic migrations through `0027_membership_invites` before using these changes.
