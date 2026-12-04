"""⭐ must-do marks on a week (Ali, 2026-12-04): "I choose what I will do this week so you add"."""
from datetime import date, timedelta

import pytest

from tests.conftest import get_auth_header
from app.extensions import db
from app.models import User, WorkPlan, WorkPlanMustDo


@pytest.fixture
def plan(db_session, admin_user):
    p = WorkPlan(week_start=date.today(), week_end=date.today() + timedelta(days=6),
                 status='draft', created_by_id=admin_user.id)
    db.session.add(p)
    db.session.commit()
    return p


def _h(client):
    return get_auth_header(client, 'admin@test.com', 'admin123')


def test_star_unstar_and_list(client, plan):
    url = f'/api/work-plans/{plan.id}/must-do'
    r = client.post(url, json={'sap_order_number': '700001234567'}, headers=_h(client))
    assert r.status_code == 200 and r.get_json()['order_numbers'] == ['700001234567']
    # twice is not an error and not a duplicate
    r = client.post(url, json={'sap_order_number': '700001234567'}, headers=_h(client))
    assert r.get_json()['order_numbers'] == ['700001234567']
    assert client.get(url, headers=_h(client)).get_json()['order_numbers'] == ['700001234567']
    r = client.delete(url, json={'sap_order_number': '700001234567'}, headers=_h(client))
    assert r.get_json()['order_numbers'] == []


def test_exactly_one_target(client, plan):
    url = f'/api/work-plans/{plan.id}/must-do'
    assert client.post(url, json={}, headers=_h(client)).status_code == 400
    assert client.post(url, json={'sap_order_number': '7', 'defect_id': 1},
                       headers=_h(client)).status_code == 400
    assert client.post(url, json={'defect_id': 999999}, headers=_h(client)).status_code == 404


def test_only_planners(client, plan):
    worker = User(email='w@test.com', full_name='Worker', role='specialist', role_id='W1', shift='day')
    worker.set_password('test123')
    db.session.add(worker)
    db.session.commit()
    h = get_auth_header(client, 'w@test.com', 'test123')
    url = f'/api/work-plans/{plan.id}/must-do'
    assert client.post(url, json={'sap_order_number': '7'}, headers=h).status_code == 403
    assert client.get(url, headers=h).status_code == 403


def test_marks_go_with_the_week(client, plan):
    db.session.add(WorkPlanMustDo(work_plan_id=plan.id, sap_order_number='7', created_by_id=plan.created_by_id))
    db.session.commit()
    assert client.delete(f'/api/work-plans/{plan.id}', headers=_h(client)).status_code < 300
    assert WorkPlanMustDo.query.count() == 0
