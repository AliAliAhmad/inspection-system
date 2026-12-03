"""users.home_berth — which berth a man belongs to

Ali, 2026-12-03: the team pool's East / West buttons should show the men of that
berth. Values: 'east', 'west', 'both' or NULL. NULL counts as both, so nobody
vanishes before an admin fills it in.

Added ONLY when missing: start.sh adds the same column on boot.

Revision ID: w3x4y5z6a7b8
Revises: v2w3x4y5z6a7
"""
import sqlalchemy as sa
from alembic import op

revision = 'w3x4y5z6a7b8'
down_revision = 'v2w3x4y5z6a7'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'home_berth' in {c['name'] for c in inspector.get_columns('users')}:
        return
    op.add_column('users', sa.Column('home_berth', sa.String(10), nullable=True))


def downgrade():
    # Empty on purpose: start.sh may have created the column before this ran.
    pass
