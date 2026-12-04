"""users.position / position_level / service_start_date

Ali, 2026-12-04: "a rule failing plan is to go based on the seniority position".
Filled from the courier's Engineering workbook (sheet Policy) after each
delivery; read by the crew picker when a rule's named lead is not free.
Added only when missing.

Revision ID: a7b8c9d0e1f2
Revises: z6a7b8c9d0e1
"""
import logging

import sqlalchemy as sa
from alembic import op

revision = 'a7b8c9d0e1f2'
down_revision = 'z6a7b8c9d0e1'
branch_labels = None
depends_on = None

logger = logging.getLogger('alembic.runtime.migration')

COLUMNS = (('position', sa.String(80)), ('position_level', sa.Integer()),
           ('service_start_date', sa.Date()))


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table('users'):
        return
    present = {c['name'] for c in inspector.get_columns('users')}
    for name, type_ in COLUMNS:
        if name in present:
            logger.info('users.%s: already present', name)
            continue
        op.add_column('users', sa.Column(name, type_, nullable=True))
        logger.info('users.%s: ADDED', name)


def downgrade():
    pass
