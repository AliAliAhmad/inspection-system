"""AI planner step 5: fleet availability history + fleet rules

Ali, 2026-12-10: the planner should know the minimum machines of each type that
must stay working and how important each type is ("AI works them out", he
corrects). Plan: tasks/ai-planner.md.

  * table fleet_availability_days — one row per machine type per day
  * table plan_agent_fleet_rules  — min available + importance per type

Both added only when missing; no existing row is changed.

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
"""

import logging

import sqlalchemy as sa
from alembic import op

revision = "c9d0e1f2a3b4"
down_revision = "b8c9d0e1f2a3"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")


def upgrade():
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("fleet_availability_days"):
        op.create_table(
            "fleet_availability_days",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("equipment_type", sa.String(50), nullable=False),
            sa.Column("total", sa.Integer(), nullable=False),
            sa.Column("available", sa.Integer(), nullable=False),
            sa.Column("mail_received_at", sa.DateTime(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.UniqueConstraint(
                "day", "equipment_type", name="uq_fleet_availability_day_type"
            ),
        )
        logger.info("fleet_availability_days: CREATED")
    else:
        logger.info("fleet_availability_days: already present")

    if not inspector.has_table("plan_agent_fleet_rules"):
        op.create_table(
            "plan_agent_fleet_rules",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("equipment_type", sa.String(50), nullable=False, unique=True),
            sa.Column("min_available", sa.Integer(), nullable=True),
            sa.Column("importance_rank", sa.Integer(), nullable=True),
            sa.Column("source", sa.String(10), nullable=False, server_default="ai"),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("updated_by_id", sa.Integer(), nullable=True),
            sa.Column(
                "updated_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
        )
        logger.info("plan_agent_fleet_rules: CREATED")
    else:
        logger.info("plan_agent_fleet_rules: already present")


def downgrade():
    # Deliberately empty: the history is the yard's record, and the rules are
    # a person's decisions.
    pass
