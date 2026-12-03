"""Inspections C (2026-12-04): defects found by inspections since yesterday and
still open, for the board."""
from datetime import datetime, timedelta

from app.extensions import db
from tests.conftest import get_auth_header, make_equipment
from app.models import ChecklistTemplate, Defect, Inspection
from tests.test_job_details import _worker


def _inspection(db_session, eq, inspector, version):
    t = ChecklistTemplate(name='T', equipment_type='centrifugal_pump', version=version)
    db.session.add(t)
    db.session.flush()
    i = Inspection(equipment_id=eq.id, template_id=t.id, technician_id=inspector.id, status='submitted')
    db.session.add(i)
    db.session.flush()
    return i


def _found(insp, description='hydraulic leak', severity='high', status='open'):
    d = Defect(inspection_id=insp.id, description=description, severity=severity,
               category='mechanical', status=status,
               due_date=datetime.utcnow().date() + timedelta(days=6))
    db.session.add(d)
    db.session.commit()
    return d


def _get(client):
    return client.get('/api/work-plans/inspection-defects/new',
                      headers=get_auth_header(client, 'admin@test.com', 'admin123'))


def test_recent_open_findings_are_listed_worst_first(client, db_session, admin_user):
    eq = make_equipment(db_session, 'RS109', 'RS109')
    insp = _inspection(db_session, eq, _worker(db_session, 'mi@test.com', 'Mech Inspector'), 'n1')
    low = _found(insp, 'loose cover', severity='low')
    high = _found(insp, 'hydraulic leak')
    r = _get(client)
    assert r.status_code == 200
    rows = r.get_json()['data']
    assert [x['id'] for x in rows] == [high.id, low.id]
    assert rows[0]['equipment_name'] == 'RS109'


def test_old_or_closed_findings_are_not(client, db_session, admin_user):
    eq = make_equipment(db_session, 'RS110', 'RS110')
    insp = _inspection(db_session, eq, _worker(db_session, 'mi2@test.com', 'Mech Inspector 2'), 'n2')
    old = _found(insp)
    old.created_at = datetime.utcnow() - timedelta(days=5)
    _found(insp, status='resolved')
    db.session.commit()
    assert _get(client).get_json()['data'] == []


def test_planners_only(client, db_session):
    w = _worker(db_session, 'x@test.com', 'X')
    r = client.get('/api/work-plans/inspection-defects/new',
                   headers=get_auth_header(client, 'x@test.com', 'test123'))
    assert r.status_code == 403
