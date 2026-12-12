"""Persist W3C trace context with maintenance notification jobs."""

from alembic import op
import sqlalchemy as sa


revision = "0072_maint_job_trace"
down_revision = "0071_telemetry_job_trace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "maintenance_notification_jobs",
        sa.Column("trace_context", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("maintenance_notification_jobs", "trace_context")
