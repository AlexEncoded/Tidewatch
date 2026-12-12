"""Persist W3C trace context with queued telemetry jobs."""

from alembic import op
import sqlalchemy as sa


revision = "0071_telemetry_job_trace"
down_revision = "0070_gnss_velocity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "telemetry_ingestion_jobs",
        sa.Column("trace_context", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("telemetry_ingestion_jobs", "trace_context")
