"""Lead by post (Ali, 2026-12-04): rule's named lead first; if none is free, the
highest post leads; equal posts -> the one longest in the company. Posts come
from the courier workbook's Policy sheet (synthetic workbook here)."""
import io
from datetime import date

import openpyxl
import pytest

from tests.conftest import get_auth_header
from app.extensions import db
from app.models import User, WorkPlanDay, WorkPlanJob
from app.services.staff_positions import apply_positions, level_for, read_policy
from tests.test_generator_assignment import MONDAY, _machine, _plan, _rule, _user


def _workbook(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Policy'
    ws.append(['SAP ID', 'BGT/NM', 'Name', 'Department', 'Position', 'Starting Date'])
    for r in rows:
        ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_the_ladder():
    assert level_for('Workshop Superintendent') == 1
    assert level_for('Maintenace  Supervisor') == 2          # the file's spelling
    assert level_for('Welding Foreman') == 3
    assert level_for('Mechanical Technician') == 4
    assert level_for('Junior Electrical Technician') == 5
    assert level_for('Shift Mechanical Engineer') is None     # supervisor, not crew
    assert level_for('Store Assistant') is None


def test_reads_and_applies_by_sap_id(db_session):
    u = User(email='a@t.iq', full_name='A', role='maintenance', role_id='X1', sap_id='10001', shift='day')
    u.set_password('x')
    db.session.add(u)
    db.session.commit()
    data = _workbook([[10001, 'NM', 'A', 'Eng', 'Mechanical  Foreman', date(2015, 3, 1)],
                      [99999, 'NM', 'B', 'Eng', 'Welder', date(2020, 1, 1)]])
    assert read_policy(data)['10001'][0] == 'Mechanical Foreman'
    report = apply_positions(data)
    assert (report['matched'], report['changed']) == (1, 1)
    assert (u.position, u.position_level, u.service_start_date) == ('Mechanical Foreman', 3, date(2015, 3, 1))


@pytest.fixture
def crew_job(db_session, admin_user):
    tech, foreman = _user(db_session, 'Tech'), _user(db_session, 'Foreman')
    tech.position_level, tech.service_start_date = 4, date(2010, 1, 1)
    foreman.position_level, foreman.service_start_date = 3, date(2022, 1, 1)
    _rule(db_session, 'west', 'regular_pm', [tech, foreman])       # no named lead
    plan = _plan(db_session, admin_user)
    day = WorkPlanDay(work_plan_id=plan.id, date=MONDAY)
    db.session.add(day)
    db.session.flush()
    job = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', berth='west', estimated_hours=4,
                      equipment_id=_machine(db_session, 'TT098', 'truck').id)
    db.session.add(job)
    db.session.commit()
    return dict(plan=plan, job=job, tech=tech, foreman=foreman)


def _auto(client, c):
    h = get_auth_header(client, 'admin@test.com', 'admin123')
    return client.post(f"/api/work-plans/{c['plan'].id}/jobs/{c['job'].id}/auto-crew", json={}, headers=h).get_json()


def test_no_named_lead_the_highest_post_leads(client, crew_job):
    crew = _auto(client, crew_job)['crew']
    assert [m['id'] for m in crew if m['is_lead']] == [crew_job['foreman'].id]


def test_equal_posts_the_longest_serving_leads(client, crew_job):
    crew_job['foreman'].position_level = 4                        # both technicians now
    db.session.commit()
    crew = _auto(client, crew_job)['crew']
    assert [m['id'] for m in crew if m['is_lead']] == [crew_job['tech'].id]   # since 2010


def test_nobody_with_a_post_means_no_lead(client, crew_job):
    crew_job['tech'].position_level = crew_job['foreman'].position_level = None
    db.session.commit()
    crew = _auto(client, crew_job)['crew']
    assert not any(m['is_lead'] for m in crew)
