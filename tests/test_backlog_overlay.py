"""sap_import/Backlog.XLSX as a spare key for a late IW39 (Ali, 2026-12-01).

The rule he approved: a NEWER backlog adds and refreshes OPEN orders; it never
closes or removes anything, and IW39 stays the boss.
"""

import hashlib
import io

import pandas as pd

from app.models import Equipment, SAPWorkOrder
from app.services.backlog_overlay import overlay_open_orders
from app.services.sap_order_parser import IW39_COLUMNS
from app.services.sap_pool_sync import sync_pool_from_delivered_files
from tests.test_sap_pool_sync import KEY, _iw39, _open_order, robot_key  # noqa: F401

IW39_AT = "2026-11-26T06:00:00"
NEWER = "2026-11-29T20:00:00"
OLDER = "2026-11-20T20:00:00"


def _send(client, payload, filename, sheet, captured_at, folder="sap_import"):
    response = client.post(
        "/api/sap-sync/upload",
        headers={"X-Robot-Key": KEY},
        content_type="multipart/form-data",
        data={
            "file": (io.BytesIO(payload), filename),
            "sheet_name": sheet,
            "source_filename": filename,
            "source_folder": folder,
            "sha256": hashlib.sha256(payload).hexdigest(),
            "captured_at": captured_at,
        },
    )
    assert response.status_code in (200, 201), response.get_json()


def _machine(db_session):
    db_session.session.add(
        Equipment(name="TT001", serial_number="SN-TT001", equipment_type="tractor")
    )
    db_session.session.commit()


def _deliver_pair(
    client,
    iw39_rows,
    backlog_rows,
    backlog_at=NEWER,
    backlog_folder="sap_import",
    backlog_payload=None,
):
    _send(client, _iw39(iw39_rows), "IW39 YTD.XLSX", "IW39", IW39_AT)
    _send(
        client,
        backlog_payload or _iw39(backlog_rows),
        "Backlog.XLSX",
        "OTHER",
        backlog_at,
        folder=backlog_folder,
    )


def _numbers():
    return {o.order_number for o in SAPWorkOrder.query.all()}


class TestANewerBacklogHelps:
    def test_a_new_order_is_added(self, client, db_session):
        _machine(db_session)
        _deliver_pair(
            client, [_open_order("700000000001")], [_open_order("700000000002")]
        )

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert _numbers() == {"700000000001", "700000000002"}
        assert report["backlog"]["used"] is True
        assert report["backlog"]["orders_added"] == 1

    def test_crtd_becomes_rel(self, client, db_session):
        _machine(db_session)
        _deliver_pair(
            client,
            [_open_order("700000000001", status="CRTD NMAT PRC")],
            [_open_order("700000000001", status="REL  CSER NMAT PRC")],
        )

        sync_pool_from_delivered_files(today="2026-11-30")

        order = SAPWorkOrder.query.one()
        assert order.system_status.split()[0] == "REL"
        assert order.has_started() is True


class TestFinishedOrdersAreHandledLikeIW39:
    def test_a_finished_backlog_row_takes_the_order_out_of_the_pool(self, client, db_session):
        """Ali, 2026-12-01: CNF orders must not stay — treat them as IW39 does."""
        _machine(db_session)
        iw39_rows = [_open_order('700000000001', status='CRTD NMAT PRC'),
                     _open_order('700000000002')]
        # Day 1: IW39 alone puts both in the pool.
        _send(client, _iw39(iw39_rows), 'IW39 YTD.XLSX', 'IW39', IW39_AT)
        sync_pool_from_delivered_files(today='2026-11-30')
        assert _numbers() == {'700000000001', '700000000002'}

        # Day 2: IW39 is late; a newer backlog says 001 is finished.
        _deliver_pair(client, iw39_rows,
                      [_open_order('700000000001', status='REL  CNF  CSER PRC  SETC')])
        report = sync_pool_from_delivered_files(today='2026-11-30')

        assert _numbers() == {'700000000002'}
        assert report['removed_from_pool'] == 1
        assert report['backlog']['finished_rows_applied'] == 1

    def test_the_removal_rules_see_the_backlog_status(self):
        """The same index IW39 feeds the removal rules is built from the merged rows."""
        from app.services.sap_order_parser import build_order_status_index
        iw39 = pd.DataFrame([{**{c: None for c in IW39_COLUMNS},
                              **_open_order('9', status='REL  PRC')}],
                            columns=list(IW39_COLUMNS))
        backlog = iw39.copy()
        backlog['System status'] = 'TECO CNF PRC'
        merged, _ = overlay_open_orders(iw39, backlog)
        assert build_order_status_index(merged)['9']['state'] == 'done'

    def test_an_order_missing_from_the_backlog_stays(self, client, db_session):
        _machine(db_session)
        _deliver_pair(
            client,
            [_open_order("700000000001"), _open_order("700000000002")],
            [_open_order("700000000002")],
        )

        sync_pool_from_delivered_files(today="2026-11-30")

        assert _numbers() == {"700000000001", "700000000002"}

    def test_pure_overlay_keeps_iw39_rows_it_does_not_mention(self):
        def frame(rows):
            return pd.DataFrame(
                [{**{c: None for c in IW39_COLUMNS}, **r} for r in rows],
                columns=list(IW39_COLUMNS),
            )

        iw39 = frame([_open_order("1"), _open_order("2")])
        backlog = frame(
            [
                _open_order("2", status="REL  PRC"),
                _open_order("3"),
            ]
        )

        merged, counts = overlay_open_orders(iw39, backlog)

        by_order = dict(zip(merged["Order"], merged["System status"]))
        assert by_order == {
            "1": "CRTD CSER NMAT PRC",
            "2": "REL  PRC",
            "3": "CRTD CSER NMAT PRC",
        }, "order 1 is missing from the backlog, not finished"
        assert counts["orders_added"] == 1 and counts["orders_refreshed"] == 1


class TestIW39StaysTheBoss:
    def test_an_older_backlog_is_ignored(self, client, db_session):
        _machine(db_session)
        _deliver_pair(
            client,
            [_open_order("700000000001")],
            [_open_order("700000000002")],
            backlog_at=OLDER,
        )

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert _numbers() == {"700000000001"}
        assert report["backlog"]["used"] is False
        assert "not newer" in report["backlog"]["reason"]

    def test_the_old_source_file_copy_is_never_used(self, client, db_session):
        _machine(db_session)
        _deliver_pair(
            client,
            [_open_order("700000000001")],
            [_open_order("700000000002")],
            backlog_folder="Source file",
        )

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert _numbers() == {"700000000001"}
        assert report["backlog"]["used"] is False

    def test_a_broken_backlog_does_not_break_the_sync(self, client, db_session):
        _machine(db_session)
        _deliver_pair(
            client,
            [_open_order("700000000001")],
            [],
            backlog_payload=b"this is not a workbook",
        )

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert report["status"] == "ok"
        assert _numbers() == {"700000000001"}
        assert report["backlog"]["used"] is False
        assert "unreadable" in report["backlog"]["reason"]


def test_its_arrival_starts_a_rebuild():
    from app.api.sap_sync import feeds_the_rebuild

    assert feeds_the_rebuild("OTHER", "Backlog.XLSX")
    assert not feeds_the_rebuild("OTHER", "Backlog-Jun.XLSX")


class TestTheGreyNote:
    def test_shape_says_when_the_backlog_was_used(self):
        from app.api.pool_freshness import freshness_from_report
        assert freshness_from_report(None)['available'] is False
        shaped = freshness_from_report({
            'status': 'ok', 'written_at': '2026-11-30T21:00:00',
            'source_received_at': '2026-11-26T07:00:00',
            'backlog': {'used': True, 'backlog_file_at': NEWER, 'iw39_file_at': IW39_AT}})
        assert shaped['backlog']['used'] is True
        assert shaped['iw39_file_at'] == IW39_AT

    def test_route_is_for_planners_only(self, client, admin_user, mech_inspector):
        from tests.conftest import get_auth_header
        ok = client.get('/api/pool-freshness',
                        headers=get_auth_header(client, 'admin@test.com', 'admin123'))
        assert ok.status_code == 200
        no = client.get('/api/pool-freshness',
                        headers=get_auth_header(client, 'mech@test.com', 'test123'))
        assert no.status_code == 403
