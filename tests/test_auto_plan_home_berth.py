"""The automatic plan keeps each man on his home berth (Ali, 2026-12-03).

"nothing assign normal, only the auto plan or the generate, will go through the
home berth; manual i can assign any one to any berth".
"""
from collections import defaultdict
from types import SimpleNamespace as NS

from app.services import work_plan_generator_service as gen
from app.utils.home_berth import home_berth_allows


def test_the_rule():
    assert home_berth_allows(NS(home_berth='east'), 'east')
    assert not home_berth_allows(NS(home_berth='east'), 'west')
    assert home_berth_allows(NS(home_berth='both'), 'west')
    assert home_berth_allows(NS(home_berth=None), 'west')      # not set yet = anywhere
    assert home_berth_allows(NS(home_berth='west'), 'both')    # a 'both' job takes anyone
    assert home_berth_allows(NS(home_berth='west'), None)


def _man(uid, home):
    return NS(id=uid, full_name=f'Man {uid}', home_berth=home, is_active=True,
              is_on_leave=False, specialization='mechanical')


def test_the_crew_picker_skips_a_man_from_the_other_berth(monkeypatch):
    monkeypatch.setattr(gen.db.session, 'add', lambda obj: None)
    workers = {1: _man(1, 'east'), 2: _man(2, 'west'), 3: _man(3, None)}
    rule = NS(id=1, mech_count=2, elec_count=0,
              primary_mech_lead_id=1, successor_mech_lead_id=None,
              candidate_mech_workers=[2, 3], primary_elec_lead_id=None,
              successor_elec_lead_id=None, candidate_elec_workers=[])
    job = NS(id=10, berth='east', equipment=None, job_type='pm')
    crew = gen._assign_from_rule(job, rule, workers, defaultdict(lambda: defaultdict(int)),
                                 defaultdict(int), day_id=5)
    picked = {uid for uid, _ in crew}
    assert 2 not in picked              # the West man stays off an East job
    assert picked == {1, 3}             # the East lead and the man with no berth set


def test_the_fallback_scoring_skips_him_too(monkeypatch):
    job = NS(id=10, berth='west', equipment=None, equipment_id=None, job_type='pm')
    best, _ = gen._score_workers_for_job(
        job=job, workers=[_man(1, 'east')], day_id=5,
        daily_load=defaultdict(lambda: defaultdict(int)), weekly_load=defaultdict(int),
        prev_assignments=set())
    assert best is None
