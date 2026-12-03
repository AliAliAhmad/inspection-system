"""A man's home berth (Ali, 2026-12-03).

The team pool's East / West buttons read users.home_berth. Admin sets it from
Edit User: 'east', 'west', 'both' or empty. Empty is stored as NULL (= both).
"""

import pytest

from tests.conftest import get_auth_header
from app.extensions import db
from app.models import User


@pytest.fixture
def worker(db_session):
    u = User(email='berth.man@test.com', username='berth.man', full_name='Berth Man',
             role='specialist', role_id='SPBRT1', shift='day')
    u.set_password('secret1')
    db.session.add(u)
    db.session.commit()
    return u


def _put(client, admin_user, user, body):
    return client.put(f'/api/users/{user.id}', json=body,
                      headers=get_auth_header(client, admin_user.email, 'admin123'))


def test_admin_sets_and_clears_it(client, admin_user, worker):
    assert _put(client, admin_user, worker, {'home_berth': 'East'}).status_code == 200
    db.session.refresh(worker)
    assert worker.home_berth == 'east'
    assert _put(client, admin_user, worker, {'home_berth': ''}).status_code == 200
    db.session.refresh(worker)
    assert worker.home_berth is None


def test_a_wrong_value_is_refused_and_changes_nothing(client, admin_user, worker):
    _put(client, admin_user, worker, {'home_berth': 'west'})
    assert _put(client, admin_user, worker, {'home_berth': 'north'}).status_code == 400
    db.session.refresh(worker)
    assert worker.home_berth == 'west'


def test_the_team_pool_list_carries_it(client, admin_user, worker):
    _put(client, admin_user, worker, {'home_berth': 'both'})
    r = client.get('/api/users/for-assignment',
                   headers=get_auth_header(client, admin_user.email, 'admin123'))
    row = next(u for u in r.get_json()['data'] if u['id'] == worker.id)
    assert row['home_berth'] == 'both'


def test_only_an_admin_can_set_it(client, db_session, worker):
    eng = User(email='eng.berth@test.com', full_name='Eng', role='engineer', role_id='ENGBR1', shift='day')
    eng.set_password('test123')
    db.session.add(eng)
    db.session.commit()
    r = client.put(f'/api/users/{worker.id}', json={'home_berth': 'east'},
                   headers=get_auth_header(client, 'eng.berth@test.com', 'test123'))
    assert r.status_code == 403
    db.session.refresh(worker)
    assert worker.home_berth is None
