"""Must-do marks per week + the week's supervisors

Ali, 2026-12-04: "I choose what I will do this week so you add" (⭐ must-do jobs go
first in Generate) and "one supervisor per berth for day, the night is one for
both, and it is changeable" (set per week on the board).

  * table work_plan_must_do — one row per marked pool item (order number OR defect)
  * work_plans.supervisor_east_id / supervisor_west_id / supervisor_night_id

Everything is added only when missing, so a rerun (or start.sh having done it
first) changes nothing.

Revision ID: z6a7b8c9d0e1
Revises: y5z6a7b8c9d0
"""
import logging

import sqlalchemy as sa
from alembic import op

revision = 'z6a7b8c9d0e1'
down_revision = 'y5z6a7b8c9d0'
branch_labels = None
depends_on = None

logger = logging.getLogger('alembic.runtime.migration')

SUPERVISOR_COLUMNS = ('supervisor_east_id', 'supervisor_west_id', 'supervisor_night_id')


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table('work_plan_must_do'):
        op.create_table(
            'work_plan_must_do',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('work_plan_id', sa.Integer(), sa.ForeignKey('work_plans.id'), nullable=False),
            sa.Column('sap_order_number', sa.String(50), nullable=True),
            sa.Column('defect_id', sa.Integer(), sa.ForeignKey('defects.id'), nullable=True),
            sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False,
                      server_default=sa.text('CURRENT_TIMESTAMP')),
            sa.UniqueConstraint('work_plan_id', 'sap_order_number', name='uq_must_do_order'),
            sa.UniqueConstraint('work_plan_id', 'defect_id', name='uq_must_do_defect'),
            sa.CheckConstraint(
                '(sap_order_number IS NOT NULL AND defect_id IS NULL) OR '
                '(sap_order_number IS NULL AND defect_id IS NOT NULL)',
                name='check_must_do_one_target'),
        )
        op.create_index('ix_work_plan_must_do_work_plan_id', 'work_plan_must_do', ['work_plan_id'])
        logger.info('work_plan_must_do: CREATED')
    else:
        logger.info('work_plan_must_do: already present')

    if inspector.has_table('work_plans'):
        present = {c['name'] for c in inspector.get_columns('work_plans')}
        for name in SUPERVISOR_COLUMNS:
            if name in present:
                logger.info('work_plans.%s: already present', name)
                continue
            op.add_column('work_plans', sa.Column(name, sa.Integer(), nullable=True))
            logger.info('work_plans.%s: ADDED', name)


def downgrade():
    # Deliberately empty: marks and supervisor choices are planners' data.
    pass
