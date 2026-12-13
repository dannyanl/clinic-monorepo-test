"""Add structured clinical observations to medical records.

Revision ID: 0030_clinical_vitals
Revises: 0029_saas_billing
"""
from alembic import op
import sqlalchemy as sa

revision = "0030_clinical_vitals"
down_revision = "0029_saas_billing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("medical_records", sa.Column("systolic_bp_mm_hg", sa.Integer(), nullable=True))
    op.add_column("medical_records", sa.Column("diastolic_bp_mm_hg", sa.Integer(), nullable=True))
    op.add_column("medical_records", sa.Column("heart_rate_bpm", sa.Integer(), nullable=True))
    op.add_column("medical_records", sa.Column("respiratory_rate_min", sa.Integer(), nullable=True))
    op.add_column("medical_records", sa.Column("temperature_celsius", sa.Float(), nullable=True))
    op.add_column("medical_records", sa.Column("oxygen_saturation_pct", sa.Float(), nullable=True))
    op.add_column("medical_records", sa.Column("weight_kg", sa.Float(), nullable=True))
    op.add_column("medical_records", sa.Column("height_cm", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("medical_records", "height_cm")
    op.drop_column("medical_records", "weight_kg")
    op.drop_column("medical_records", "oxygen_saturation_pct")
    op.drop_column("medical_records", "temperature_celsius")
    op.drop_column("medical_records", "respiratory_rate_min")
    op.drop_column("medical_records", "heart_rate_bpm")
    op.drop_column("medical_records", "diastolic_bp_mm_hg")
    op.drop_column("medical_records", "systolic_bp_mm_hg")
