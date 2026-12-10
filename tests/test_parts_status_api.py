"""Pool A (2026-12-04): GET /api/parts-status shows the nightly parts file."""
from datetime import datetime

from app.api.parts_status import summary
from tests.conftest import get_auth_header

DATA = {"available": True, "written_at": "2026-12-03T22:27:00",
        "files": {"ME5K": "2026-11-27T21:22:13", "ME5A": "2026-11-27T22:44:29",
                  "ME2L": "2026-11-27T22:44:32"},
        "by_order": {"700001": {"status": "waiting", "parts": [
            {"pr": "1000422780", "pr_item": "10", "po": None, "state": "requested"}]}}}


def test_old_files_are_flagged_stale_with_the_oldest_date():
    s = summary(DATA, now=datetime(2026, 12, 4))
    assert s["stale"] is True and s["oldest_file_at"].startswith("2026-11-27")
    assert s["by_order"]["700001"] == {"status": "waiting",
                                       "parts": [{"pr": "1000422780", "po": None, "state": "requested",
                                                  "arrived_on": None}]}


def test_fresh_files_are_not_stale():
    assert summary(DATA, now=datetime(2026, 11, 29))["stale"] is False


def test_a_missing_file_counts_as_stale():
    d = dict(DATA, files={"ME5K": None, "ME5A": "2026-11-27T22:44:29", "ME2L": "2026-11-27T22:44:32"})
    assert summary(d, now=datetime(2026, 11, 28))["stale"] is True


def test_planners_only(client, admin_user):
    r = client.get('/api/parts-status', headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert r.status_code == 200 and 'by_order' in r.get_json()['data']
