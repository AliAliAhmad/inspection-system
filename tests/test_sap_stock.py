"""mb52 -> SAP stock beside the typed stock (Ali, 2026-12-10, choice "a").

Courier sheets fill the pages, step 2. SAP's number is SHOWN, never written over
the app's own `current_stock`.
"""

import hashlib
import io
from datetime import datetime

import pandas as pd
import pytest

from app.models.material import Material
from app.services.sap_stock import current_stock
from tests.test_sap_pool_sync import KEY, robot_key  # noqa: F401

HEADER = [
    "Material",
    "Material Description",
    "Plant",
    "Storage Location",
    "Batch",
    "Base Unit of Measure",
    "Unrestricted",
    "Blocked",
]


def _mb52(rows):
    frame = pd.DataFrame(rows, columns=HEADER)
    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False)
    return buffer.getvalue()


def _send(client, payload, filename="mb52.XLSX", captured_at="2026-12-09T20:00:00"):
    r = client.post(
        "/api/sap-sync/upload",
        headers={"X-Robot-Key": KEY},
        content_type="multipart/form-data",
        data={
            "file": (io.BytesIO(payload), filename),
            "sheet_name": "OTHER",
            "source_filename": filename,
            "source_folder": "sap_import",
            "sha256": hashlib.sha256(payload).hexdigest(),
            "captured_at": captured_at,
        },
    )
    assert r.status_code in (200, 201), r.get_json()


ROWS = [
    ["CM01-E002-002", "Oil filter", "3700", "0001", None, "EA", 2, 0],
    ["CM01-E002-002", "Oil filter", "3700", "0002", None, "EA", "1,000", 5],
    ["9000017819", "Grease", "3700", "0001", "B1", "KG", 12.5, 0],
    [None, None, "3700", "0001", None, None, 99, 0],
]
NOW = datetime(2026, 12, 10, 8, 0)


@pytest.fixture(autouse=True)
def own_upload_folder(app, tmp_path):
    """A saved sap_stock.json from another test must never answer this one."""
    old = app.config.get("UPLOAD_FOLDER")
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    yield
    app.config["UPLOAD_FOLDER"] = old


def test_stock_is_added_up_over_every_storage_line(client, db_session):
    _send(client, _mb52(ROWS))
    data = current_stock(now=NOW)
    assert data["available"] is True and data["stale"] is False
    assert data["by_code"] == {
        "CM01-E002-002": [1002.0, "EA", 2],
        "9000017819": [12.5, "KG", 1],
    }


def test_the_typed_stock_is_never_changed(client, db_session):
    db_session.session.add(
        Material(
            code="CM01-E002-002",
            name="Oil filter",
            category="filter",
            unit="pcs",
            current_stock=5,
        )
    )
    db_session.session.commit()
    _send(client, _mb52(ROWS))
    data = current_stock(now=NOW)
    assert Material.query.one().current_stock == 5
    assert data["not_in_app"] == 1, "9000017819 is in SAP but not in the app"


def test_only_the_exact_file_is_read(client, db_session):
    _send(client, _mb52(ROWS), filename="mb52 ytd.XLSX")
    assert current_stock(now=NOW)["available"] is False


def test_a_newer_file_replaces_the_saved_copy(client, db_session):
    _send(client, _mb52(ROWS))
    assert current_stock(now=NOW)["by_code"]["9000017819"][0] == 12.5
    _send(
        client,
        _mb52([["9000017819", "Grease", "3700", "0001", None, "KG", 3, 0]]),
        captured_at="2026-12-10T06:00:00",
    )
    assert current_stock(now=NOW)["by_code"] == {"9000017819": [3.0, "KG", 1]}


def test_an_old_file_is_stale(client, db_session):
    _send(client, _mb52(ROWS), captured_at="2026-12-06T22:10:00")
    assert current_stock(now=NOW)["stale"] is True


def test_a_broken_file_never_breaks_the_page(client, db_session):
    _send(client, b"not a workbook")
    data = current_stock(now=NOW)
    assert data["available"] is False and "unreadable" in data["reason"]
    assert data["reason"].startswith("mb52 unreadable (") and "/" not in data["reason"], \
        "no server path or raw error text reaches the page"


def test_route_needs_a_login(client, db_session, admin_user):
    from tests.conftest import get_auth_header

    assert client.get("/api/sap-stock").status_code == 401
    r = client.get(
        "/api/sap-stock", headers=get_auth_header(client, "admin@test.com", "admin123")
    )
    assert r.status_code == 200 and r.get_json()["data"]["available"] is False
