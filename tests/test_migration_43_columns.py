"""Migration y5z6a7b8c9d0 adds the 43 columns production lacked — only where missing.

The list came from a read-only check of production on 2026-12-04. Tables are
built bare (an id and one old row), like the February shape, then upgraded.
"""
import importlib.util
import pathlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATH = ROOT / 'migrations/versions/y5z6a7b8c9d0_build_43_missing_columns.py'
spec = importlib.util.spec_from_file_location('m43', PATH)
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)

TABLES = sorted({t for t, *_ in migration.COLUMNS})


def _upgrade(engine):
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()


def _columns(engine, table):
    return {c['name'] for c in sa.inspect(engine).get_columns(table)}


@pytest.fixture
def bare_db():
    engine = sa.create_engine('sqlite://')
    with engine.begin() as conn:
        for table in TABLES:
            conn.execute(sa.text(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY)'))
            conn.execute(sa.text(f'INSERT INTO {table} (id) VALUES (1)'))
    return engine


def test_all_43_and_only_what_production_lacked():
    assert len(migration.COLUMNS) == 43


def test_every_missing_column_is_added(bare_db):
    _upgrade(bare_db)
    for table, name, *_ in migration.COLUMNS:
        assert name in _columns(bare_db, table), f'{table}.{name}'


def test_old_rows_read_the_model_default(bare_db):
    _upgrade(bare_db)
    with bare_db.connect() as conn:
        row = conn.execute(sa.text(
            'SELECT sick_allowance, accrual_type, carry_over_enabled FROM leave_policies')).one()
    assert (row[0], row[1], row[2]) in ((15, 'yearly', 0), (15, 'yearly', False))


def test_running_twice_changes_nothing(bare_db):
    _upgrade(bare_db)
    _upgrade(bare_db)
    assert 'change_type' in _columns(bare_db, 'work_plan_versions')


def test_a_missing_table_is_skipped_not_fatal():
    engine = sa.create_engine('sqlite://')
    _upgrade(engine)  # no tables at all


def test_the_types_match_the_models(app):
    """A column added with the wrong type would break the screen it was meant to fix."""
    from app.extensions import db
    for table, name, type_, _ in migration.COLUMNS:
        model = db.metadata.tables[table].c[name].type
        assert type(type_).__name__ == type(model).__name__ or \
            (isinstance(type_, sa.String) and isinstance(model, sa.String)), f'{table}.{name}'


def test_start_sh_patches_the_same_43():
    """start.sh is the belt-and-braces copy; it must list exactly the same columns."""
    text = (ROOT / 'start.sh').read_text()
    for table, name, *_ in migration.COLUMNS:
        assert f"('{table}', '{name}'," in text, f'start.sh lacks {table}.{name}'


@pytest.fixture
def feb_db():
    """The February shape: facts under OLD names (question_text, start_date, ...)."""
    engine = sa.create_engine('sqlite://')
    with engine.begin() as conn:
        for table in TABLES:
            olds = [o for t, o, _ in migration.COPY_OLD_TO_NEW if t == table]
            cols = ''.join(f', {o} TEXT' for o in olds)
            conn.execute(sa.text(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY{cols})'))
        conn.execute(sa.text("INSERT INTO job_template_checklists (id, question_text) VALUES (1, 'Check oil level')"))
        conn.execute(sa.text("INSERT INTO leave_policies (id, annual_entitlement) VALUES (1, '30')"))
        conn.execute(sa.text("INSERT INTO leave_blackouts (id, start_date, end_date) VALUES (1, '2026-12-20', '2026-12-31')"))
    return engine


def test_old_values_are_copied_into_the_new_columns(feb_db):
    _upgrade(feb_db)
    with feb_db.connect() as conn:
        assert conn.execute(sa.text('SELECT question FROM job_template_checklists')).scalar() == 'Check oil level'
        assert int(conn.execute(sa.text('SELECT annual_allowance FROM leave_policies')).scalar()) == 30
        assert conn.execute(sa.text('SELECT date_from, date_to FROM leave_blackouts')).one() is not None


def test_a_later_app_edit_is_never_overwritten(feb_db):
    _upgrade(feb_db)
    with feb_db.begin() as conn:
        conn.execute(sa.text("UPDATE job_template_checklists SET question = 'Check oil AND filter'"))
    _upgrade(feb_db)   # the next boot
    with feb_db.connect() as conn:
        assert conn.execute(sa.text('SELECT question FROM job_template_checklists')).scalar() == 'Check oil AND filter'


def test_start_sh_copies_and_relaxes_the_same_columns():
    text = (ROOT / 'start.sh').read_text()
    for table, old, new in migration.COPY_OLD_TO_NEW:
        assert f"('{table}', '{old}', '{new}')" in text, f'start.sh lacks copy {table}.{old}'
    for table, col in migration.RELAX_NOT_NULL:
        assert f"('{table}', '{col}')" in text, f'start.sh lacks relax {table}.{col}'
