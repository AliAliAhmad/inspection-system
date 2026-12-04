"""Build the 43 model columns production never got

Found 2026-12-04 by a read-only check in the Render shell (model columns vs
information_schema). All come from tables a February migration built in an
older shape. Any read of the whole model fails on them: Split job (plan
version history), the leave settings screens, capacity rules, worker skills,
machine blocks, template checklists.

Each column is added ONLY when missing, always NULL-able, with the model's own
default as the server default so existing rows read what a new row would.
Running it twice, or on a database that already has them, changes nothing.

Old-named columns (earned_date, question_text, start_date, ...) are copied
into the new ones where empty, then made NULL-able: the app never fills them,
so a NOT NULL there would refuse every save.

Also: production's equipment_restrictions check allowed only the old types
(time_window, ...), so 'blackout' could never be saved. The check now allows
the old AND the model's types, so no existing row can break it.

Revision ID: y5z6a7b8c9d0
Revises: x4y5z6a7b8c9
"""
import logging

import sqlalchemy as sa
from alembic import op

revision = 'y5z6a7b8c9d0'
down_revision = 'x4y5z6a7b8c9'
branch_labels = None
depends_on = None

logger = logging.getLogger('alembic.runtime.migration')

F, I, D, DT, T, B, J = sa.Float, sa.Integer, sa.Date, sa.DateTime, sa.Text, sa.Boolean, sa.JSON

COLUMNS = (
    ('capacity_configs', 'break_after_hours', F(), '4'),
    ('capacity_configs', 'break_duration_minutes', I(), '60'),
    ('capacity_configs', 'concurrent_jobs_allowed', I(), '1'),
    ('capacity_configs', 'shift', sa.String(20), None),
    ('compensatory_leaves', 'comp_days_earned', F(), None),
    ('compensatory_leaves', 'expires_at', D(), None),
    ('compensatory_leaves', 'hours_worked', F(), None),
    ('compensatory_leaves', 'used_in_leave_id', I(), None),
    ('compensatory_leaves', 'work_date', D(), None),
    ('equipment_restrictions', 'value', J(), None),
    ('job_template_checklists', 'question', T(), None),
    ('leave_approval_levels', 'decision_at', DT(), None),
    ('leave_approval_levels', 'notes', T(), None),
    ('leave_balance_history', 'adjusted_by_id', I(), None),
    ('leave_balance_history', 'amount', F(), None),
    ('leave_balance_history', 'leave_id', I(), None),
    ('leave_blackouts', 'date_from', D(), None),
    ('leave_blackouts', 'date_to', D(), None),
    ('leave_blackouts', 'exception_user_ids', J(), None),
    ('leave_calendar', 'is_working_day', B(), sa.false()),
    ('leave_encashments', 'amount_per_day', F(), None),
    ('leave_encashments', 'days_encashed', F(), None),
    ('leave_encashments', 'notes', T(), None),
    ('leave_encashments', 'paid_at', DT(), None),
    ('leave_encashments', 'requested_at', DT(), None),  # the model sets it on save
    ('leave_policies', 'accrual_rate', F(), None),
    ('leave_policies', 'accrual_type', sa.String(20), 'yearly'),
    ('leave_policies', 'annual_allowance', I(), None),  # filled from annual_entitlement below
    ('leave_policies', 'carry_over_enabled', B(), sa.false()),
    ('leave_policies', 'carry_over_expiry_months', I(), '3'),
    ('leave_policies', 'carry_over_max_days', I(), '5'),
    ('leave_policies', 'emergency_allowance', I(), '5'),
    ('leave_policies', 'min_tenure_months', I(), '0'),
    ('leave_policies', 'negative_balance_allowed', B(), sa.false()),
    ('leave_policies', 'negative_balance_max', I(), '0'),
    ('leave_policies', 'probation_allowance', I(), '0'),
    ('leave_policies', 'probation_months', I(), '3'),
    ('leave_policies', 'sick_allowance', I(), '15'),
    ('leave_types', 'advance_notice_days', I(), '0'),
    ('leave_types', 'max_per_year', I(), None),
    ('work_plan_versions', 'change_type', sa.String(30), None),
    ('worker_skills', 'document_file_id', I(), None),
    ('worker_skills', 'is_verified', B(), sa.false()),
)

# The Feb tables keep the same facts under OLD names. Copy old -> new, only
# where the new one is still empty, so nothing is ever overwritten and a later
# edit in the app is never undone on the next boot.
COPY_OLD_TO_NEW = (
    ('compensatory_leaves', 'earned_date', 'work_date'),
    ('compensatory_leaves', 'earned_days', 'comp_days_earned'),
    ('compensatory_leaves', 'earned_hours', 'hours_worked'),
    ('job_template_checklists', 'question_text', 'question'),
    ('leave_balance_history', 'change_amount', 'amount'),
    ('leave_blackouts', 'start_date', 'date_from'),
    ('leave_blackouts', 'end_date', 'date_to'),
    ('leave_encashments', 'requested_days', 'days_encashed'),
    ('leave_policies', 'annual_entitlement', 'annual_allowance'),
)

# Old NOT NULL columns the app never fills: saving a new row would fail on them.
# Made NULL-able (data kept). Found by the same read-only shell check.
RELAX_NOT_NULL = (
    ('compensatory_leaves', 'earned_date'), ('compensatory_leaves', 'earned_days'),
    ('compensatory_leaves', 'earned_hours'), ('compensatory_leaves', 'remaining_days'),
    ('job_template_checklists', 'question_text'),
    ('leave_balance_history', 'change_amount'), ('leave_balance_history', 'year'),
    ('leave_blackouts', 'start_date'), ('leave_blackouts', 'end_date'),
    ('leave_encashments', 'requested_days'), ('leave_encashments', 'year'),
    ('leave_policies', 'annual_entitlement'), ('leave_policies', 'leave_type_id'),
)

RESTRICTION_TYPES = ('blackout', 'crew_size', 'skill_required', 'shift_only',  # the model's
                     'time_window', 'skill_requirement', 'capacity_limit',       # the Feb table's
                     'certification_required', 'safety', 'operational', 'other')


def _existing(table):
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return None
    return {column['name'] for column in inspector.get_columns(table)}


def upgrade():
    for table, name, type_, server_default in COLUMNS:
        present = _existing(table)
        if present is None:
            logger.info('%s: table missing, %s not added', table, name)
            continue
        if name in present:
            logger.info('%s.%s: already present', table, name)
            continue
        op.add_column(table, sa.Column(name, type_, nullable=True, server_default=server_default))
        logger.info('%s.%s: ADDED', table, name)

    for table, old, new in COPY_OLD_TO_NEW:
        present = _existing(table) or set()
        if old in present and new in present:
            op.execute(f'UPDATE {table} SET {new} = {old} WHERE {new} IS NULL AND {old} IS NOT NULL')
            logger.info('%s.%s: copied from %s where empty', table, new, old)

    if op.get_bind().dialect.name == 'postgresql':
        for table, col in RELAX_NOT_NULL:
            if col in (_existing(table) or set()):
                op.execute(f'ALTER TABLE {table} ALTER COLUMN {col} DROP NOT NULL')
                logger.info('%s.%s: may now be empty', table, col)

    if op.get_bind().dialect.name == 'postgresql' and _existing('equipment_restrictions') is not None:
        allowed = ', '.join(f"'{t}'" for t in RESTRICTION_TYPES)
        op.execute('ALTER TABLE equipment_restrictions DROP CONSTRAINT IF EXISTS check_equipment_restriction_type')
        op.execute('ALTER TABLE equipment_restrictions DROP CONSTRAINT IF EXISTS check_restriction_type')
        op.execute(f'ALTER TABLE equipment_restrictions ADD CONSTRAINT check_restriction_type '
                   f'CHECK (restriction_type IN ({allowed}))')
        logger.info('equipment_restrictions: type check now allows blackout')


def downgrade():
    # Deliberately empty: some columns may have existed before this migration,
    # and dropping them would destroy data this migration never created.
    pass
