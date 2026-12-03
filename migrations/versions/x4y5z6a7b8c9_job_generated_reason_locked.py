"""work_plan_jobs.ai_confidence / plan_reason / locked

Ali, 2026-12-04 (Generation B + C, and the Reject fix). ai_confidence was
always read by the generator to know its own jobs but never created, so Reject
removed nothing. plan_reason = why Generate put the job there (JSON codes).
locked = Generate / Re-generate / Reject never touch it.

Added ONLY when missing: start.sh adds the same columns on boot.

Revision ID: x4y5z6a7b8c9
Revises: w3x4y5z6a7b8
"""
import sqlalchemy as sa
from alembic import op

revision = 'x4y5z6a7b8c9'
down_revision = 'w3x4y5z6a7b8'
branch_labels = None
depends_on = None


def upgrade():
    have = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('work_plan_jobs')}
    if 'ai_confidence' not in have:
        op.add_column('work_plan_jobs', sa.Column('ai_confidence', sa.Float(), nullable=True))
    if 'plan_reason' not in have:
        op.add_column('work_plan_jobs', sa.Column('plan_reason', sa.Text(), nullable=True))
    if 'locked' not in have:
        op.add_column('work_plan_jobs', sa.Column(
            'locked', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    # Empty on purpose: start.sh may have created the columns before this ran.
    pass
