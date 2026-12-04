"""Every GET page answers an admin without crashing (2026-12-04).

A crawl found 18 GET routes that raised on open — wrong field names, a missing
import, joins that did not say which of two links to use. The live server had
already 500'd on the daily-review AI panels. Path ids come from real seeded rows,
so a 404 on a missing row cannot hide broken code behind it.
"""
import re

from tests.conftest import get_auth_header
from tests.test_daily_review_ai_routes import world  # noqa: F401  (seeds plan, jobs, review, ratings)

# Known, reported to Ali, NOT a crash a user can reach:
#  - materials export is an empty placeholder (`pass`), no screen calls it.
#  - the debug route expects a real date in the path.
KNOWN = {'/api/materials/reports/export', '/api/work-plans/debug/<week_start_str>'}


def test_no_get_route_crashes(app, client, world):
    from app.models import Equipment, WorkPlan, WorkPlanJob
    ids = {'plan_id': WorkPlan.query.first().id, 'job_id': WorkPlanJob.query.first().id,
           'equipment_id': Equipment.query.first().id, 'user_id': world['admin'].id,
           'engineer_id': world['admin'].id, 'review_id': world['review'].id}
    h = get_auth_header(client, 'admin@test.com', 'admin123')
    crashed = []
    for rule in app.url_map.iter_rules():
        if 'GET' not in rule.methods or rule.rule.startswith('/static') or rule.rule in KNOWN:
            continue
        url = re.sub(r'<(?:int:)?([a-z_]+)>', lambda m: str(ids.get(m.group(1), 1)), rule.rule)
        url = re.sub(r'<[^>]+>', 'x', url)
        try:
            code = client.get(url, headers=h).status_code
        except Exception as e:  # noqa: BLE001 — any raise is the finding
            code = repr(e)[:120]
        if not isinstance(code, int) or code >= 500:
            crashed.append(f'{rule.rule} -> {code}')
    assert crashed == [], '\n'.join(crashed)
