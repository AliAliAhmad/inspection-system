"""AI Planner foundations: the Manual / AI switch, the run log, who locked a job

Ali, 2026-12-10: "a button that i make manul or ai". Plan: tasks/ai-planner.md.

  * table plan_agent_settings — one row, the standing switch and timetable
  * table plan_agent_runs     — one row per agent run, with its report
  * table plan_agent_actions  — every change a run made, before and after (Undo)
  * work_plan_jobs.lock_source — who locked a job (human | must_do | agent)

Everything is added only when missing, so a rerun (or start.sh having done it
first) changes nothing. No existing row is changed.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
"""

import logging

import sqlalchemy as sa
from alembic import op

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")


def upgrade():
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("plan_agent_settings"):
        op.create_table(
            "plan_agent_settings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("mode", sa.String(10), nullable=False, server_default="manual"),
            sa.Column(
                "auto_publish", sa.Boolean(), nullable=False, server_default=sa.true()
            ),
            sa.Column(
                "weekly_weekday", sa.Integer(), nullable=False, server_default="4"
            ),
            sa.Column("weekly_hour", sa.Integer(), nullable=False, server_default="18"),
            sa.Column("daily_hour", sa.Integer(), nullable=False, server_default="5"),
            sa.Column(
                "daily_minute", sa.Integer(), nullable=False, server_default="40"
            ),
            sa.Column("roster_level", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("changed_by_id", sa.Integer(), nullable=True),
            sa.Column("changed_at", sa.DateTime(), nullable=True),
        )
        logger.info("plan_agent_settings: CREATED")
    else:
        logger.info("plan_agent_settings: already present")

    if not inspector.has_table("plan_agent_runs"):
        op.create_table(
            "plan_agent_runs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("work_plan_id", sa.Integer(), nullable=True),
            sa.Column("kind", sa.String(10), nullable=False),
            sa.Column(
                "status", sa.String(10), nullable=False, server_default="running"
            ),
            sa.Column(
                "head_used", sa.Boolean(), nullable=False, server_default=sa.false()
            ),
            sa.Column("triggered_by_id", sa.Integer(), nullable=True),
            sa.Column(
                "started_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("ended_at", sa.DateTime(), nullable=True),
            sa.Column("report_en", sa.Text(), nullable=True),
            sa.Column("report_ar", sa.Text(), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
        )
        op.create_index(
            "ix_plan_agent_runs_work_plan_id", "plan_agent_runs", ["work_plan_id"]
        )
        logger.info("plan_agent_runs: CREATED")
    else:
        logger.info("plan_agent_runs: already present")

    if not inspector.has_table("plan_agent_actions"):
        op.create_table(
            "plan_agent_actions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "run_id",
                sa.Integer(),
                sa.ForeignKey("plan_agent_runs.id"),
                nullable=False,
            ),
            sa.Column("seq", sa.Integer(), nullable=False),
            sa.Column("tool", sa.String(40), nullable=False),
            sa.Column("job_id", sa.Integer(), nullable=True),
            sa.Column("sap_order_number", sa.String(50), nullable=True),
            sa.Column("before", sa.Text(), nullable=True),
            sa.Column("after", sa.Text(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("undone_at", sa.DateTime(), nullable=True),
        )
        op.create_index(
            "ix_plan_agent_actions_run_id", "plan_agent_actions", ["run_id"]
        )
        logger.info("plan_agent_actions: CREATED")
    else:
        logger.info("plan_agent_actions: already present")

    if inspector.has_table("work_plan_jobs"):
        present = {c["name"] for c in inspector.get_columns("work_plan_jobs")}
        if "lock_source" in present:
            logger.info("work_plan_jobs.lock_source: already present")
        else:
            op.add_column(
                "work_plan_jobs", sa.Column("lock_source", sa.String(10), nullable=True)
            )
            logger.info("work_plan_jobs.lock_source: ADDED")


def downgrade():
    # Deliberately empty: the run log is the record of what a machine did to a
    # live plan, and the switch is an admin's decision. Neither is dropped.
    pass
