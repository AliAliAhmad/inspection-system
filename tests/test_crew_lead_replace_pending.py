"""Crew A, B, C (Ali, 2026-12-04).

A ★ make lead in one step — and ONE lead (setting is_lead never took it off the
  old lead, so a job could have two).
B ⇄ replace a man in one step; the new man keeps the old man's role.
C every waiting crew-change request in a week, for the board and Job Details.
"""
from app.extensions import db
from app.models import Notification, WorkPlanAssignment
from tests.test_crew_change import _ask, _h, _start, _team, world  # noqa: F401


def _url(w, tail):
    return f"/api/work-plans/{w['plan'].id}/jobs/{w['job'].id}/{tail}"


def test_make_lead_moves_the_star_and_leaves_one_lead(client, world):
    w = world
    r = client.post(_url(w, 'lead'), json={'user_id': w['karim'].id}, headers=_h(client, w['eng']))
    assert r.status_code == 200, r.get_json()
    assert _team(w['job'].id) == {w['hassan'].id: False, w['karim'].id: True}


def test_make_lead_refuses_a_man_not_on_the_job(client, world):
    w = world
    r = client.post(_url(w, 'lead'), json={'user_id': w['spare'].id}, headers=_h(client, w['eng']))
    assert r.status_code == 400
    assert _team(w['job'].id)[w['hassan'].id] is True


def test_replace_keeps_the_lead_role_and_tells_both_on_a_published_week(client, world):
    w = world
    r = client.post(_url(w, 'replace'), json={'remove_user_id': w['hassan'].id,
                    'add_user_id': w['spare'].id}, headers=_h(client, w['admin']))
    assert r.status_code == 200, r.get_json()
    assert _team(w['job'].id) == {w['spare'].id: True, w['karim'].id: False}
    assert Notification.query.filter_by(user_id=w['spare'].id).count() == 1
    assert Notification.query.filter_by(user_id=w['hassan'].id).count() == 1


def test_replace_and_lead_respect_a_started_job(client, world):
    w = world
    _start(w['job'])
    for tail, body in (('lead', {'user_id': w['karim'].id}),
                       ('replace', {'remove_user_id': w['karim'].id, 'add_user_id': w['spare'].id})):
        r = client.post(_url(w, tail), json=body, headers=_h(client, w['admin']))
        assert r.status_code == 403, tail
    assert _team(w['job'].id) == {w['hassan'].id: True, w['karim'].id: False}


def test_replace_refuses_nonsense(client, world):
    w = world
    h = _h(client, w['admin'])
    assert client.post(_url(w, 'replace'), json={'remove_user_id': w['karim'].id,
                       'add_user_id': w['karim'].id}, headers=h).status_code == 400
    assert client.post(_url(w, 'replace'), json={'remove_user_id': w['spare'].id,
                       'add_user_id': w['eng'].id}, headers=h).status_code == 400
    assert client.post(_url(w, 'replace'), json={'remove_user_id': w['karim'].id,
                       'add_user_id': w['hassan'].id}, headers=h).status_code == 400


def test_only_planners_may_use_them(client, world):
    w = world
    r = client.post(_url(w, 'lead'), json={'user_id': w['karim'].id}, headers=_h(client, w['sup']))
    assert r.status_code == 403


def test_the_week_lists_its_waiting_requests(client, world):
    w = world
    _ask(client, w, remove_user_id=w['karim'].id, add_user_id=w['spare'].id, reason='crane')
    r = client.get(f"/api/work-plans/{w['plan'].id}/crew-change-requests/pending",
                   headers=_h(client, w['eng']))
    assert r.status_code == 200
    [req] = r.get_json()['data']
    assert req['work_plan_job_id'] == w['job'].id and req['reason'] == 'crane'
    assert req['add_user']['name'] == 'Spare Man'
