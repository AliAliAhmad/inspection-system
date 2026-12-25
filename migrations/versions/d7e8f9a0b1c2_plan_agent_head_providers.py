"""AI planner: which AIs the head may use, in order

Ali, 2026-12-12: "i need also to use ollama cloud models, gpt, gemini, claude",
and he chose to set the order himself in the AI drawer.

  * plan_agent_settings.head_providers — text like "claude,openai,gemini,ollama";
    NULL = that default order.

Added only when missing; no existing row is changed. Downgrade removes it.

Revision ID: d7e8f9a0b1c2
Revises: f4e3d2c1b0a9
"""

import logging

import sqlalchemy as sa
from alembic import op

revision = "d7e8f9a0b1c2"
down_revision = "f4e3d2c1b0a9"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("plan_agent_settings")}
    if "head_providers" in columns:
        logger.info("plan_agent_settings.head_providers: already present")
        return
    op.add_column("plan_agent_settings",
                  sa.Column("head_providers", sa.String(100), nullable=True))
    logger.info("plan_agent_settings.head_providers: ADDED")


def downgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("plan_agent_settings")}
    if "head_providers" in columns:
        op.drop_column("plan_agent_settings", "head_providers")
