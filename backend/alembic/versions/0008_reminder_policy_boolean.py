"""ReminderPolicy.enabled String -> Boolean

Revision ID: 0008_reminder_policy_boolean
Revises: 0007_medical_certificates
Create Date: 2026-09-04
"""
from alembic import op
from sqlalchemy import text

revision = "0008_reminder_policy_boolean"
down_revision = "0007_medical_certificates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # Convert existing string values to boolean
    conn.execute(text("""
        UPDATE reminder_policies SET enabled = TRUE WHERE enabled = 'true'
    """))
    conn.execute(text("""
        UPDATE reminder_policies SET enabled = FALSE WHERE enabled != 'true' OR enabled IS NULL
    """))

    # Drop the (string) column default so it doesn't block the cast to boolean
    conn.execute(text("""
        ALTER TABLE reminder_policies ALTER COLUMN enabled DROP DEFAULT
    """))

    # Change column type from VARCHAR(8) to BOOLEAN
    conn.execute(text("""
        ALTER TABLE reminder_policies
        ALTER COLUMN enabled TYPE BOOLEAN USING enabled::boolean
    """))

    # Set NOT NULL and default
    conn.execute(text("""
        ALTER TABLE reminder_policies
        ALTER COLUMN enabled SET NOT NULL,
        ALTER COLUMN enabled SET DEFAULT TRUE
    """))


def downgrade() -> None:
    conn = op.get_bind()

    conn.execute(text("""
        ALTER TABLE reminder_policies
        ALTER COLUMN enabled DROP DEFAULT
    """))
    conn.execute(text("""
        ALTER TABLE reminder_policies
        ALTER COLUMN enabled TYPE VARCHAR(8) USING CASE WHEN enabled THEN 'true' ELSE 'false' END
    """))
    conn.execute(text("""
        ALTER TABLE reminder_policies
        ALTER COLUMN enabled SET DEFAULT 'true'
    """))
