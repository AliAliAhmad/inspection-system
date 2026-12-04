"""Migration z6a7b8c9d0e1: must-do table + week supervisors, only where missing."""
import importlib.util
import pathlib

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    'm_must_do', ROOT / 'migrations/versions/z6a7b8c9d0e1_must_do_and_week_supervisors.py')
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


def _db():
    engine = sa.create_engine('sqlite://')
    with engine.begin() as conn:
        for t in ('work_plans', 'defects', 'users'):
            conn.execute(sa.text(f'CREATE TABLE {t} (id INTEGER PRIMARY KEY)'))
    return engine


def _upgrade(engine):
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()


def test_builds_table_and_columns_and_reruns_cleanly():
    engine = _db()
    _upgrade(engine)
    _upgrade(engine)
    insp = sa.inspect(engine)
    assert insp.has_table('work_plan_must_do')
    cols = {c['name'] for c in insp.get_columns('work_plans')}
    assert set(migration.SUPERVISOR_COLUMNS) <= cols


def test_start_sh_builds_the_same():
    text = (ROOT / 'start.sh').read_text()
    assert 'CREATE TABLE IF NOT EXISTS work_plan_must_do' in text
    for col in migration.SUPERVISOR_COLUMNS:
        assert f"'{col}'" in text
