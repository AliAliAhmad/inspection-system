"""roster_entries.standby — the roster's SD / SN days

Ali, 2026-12-02: the courier's roster carries SD (stand by day) and SN (stand by
night). The man works that shift and gets jobs like anyone else; the board only
marks him as the backup. Existing rows read False (server default).

Added ONLY when missing: start.sh adds the same column on boot, because this
repo's 'flask db upgrade' is allowed to fail without stopping the boot.

Revision ID: v2w3x4y5z6a7
Revises: u1v2w3x4y5z6
"""
import sqlalchemy as sa
from alembic import op

revision = 'v2w3x4y5z6a7'
down_revision = 'u1v2w3x4y5z6'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table('roster_entries'):
        return
    if 'standby' in {c['name'] for c in inspector.get_columns('roster_entries')}:
        return
    op.add_column('roster_entries', sa.Column(
        'standby', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    # Empty on purpose: start.sh may have created the column before this ran.
    pass
