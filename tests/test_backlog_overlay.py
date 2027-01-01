"""sap_import/Backlog.XLSX as a spare key for a late IW39 (Ali, 2026-12-01).

The rule he approved: a NEWER backlog adds and refreshes orders; a finished row
closes one; IW39 stays the boss once it is newer.

Option B (2026-12-10, "build B"): when the backlog lists 80% of the box's SAP
orders it is also THE order list — a box order it does not list leaves the pool.
See TestTheBacklogIsTheOrderList at the bottom. An empty box falls back to the
overlay, which is why the older tests here still read as "added, not removed".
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


class TestRosterFreshness:
    """Ali, 2027-01-01: "i should have somewhere in the job pool and team pool
    last update date". The team pool line reads this."""

    def _file(self, db_session, received_at):
        from app.models import SapSyncFile
        r = SapSyncFile(sheet_name='Engineering', source_folder='Source file',
                        source_filename='Engineering 2026_v1.xlsm', sha256='r' * 64,
                        file_size=1, received_at=received_at, stored_path='x',
                        is_current=True, parsed_at=received_at)
        db_session.session.add(r)
        db_session.session.commit()

    def test_no_file_says_so(self, db_session):
        from app.api.pool_freshness import roster_freshness
        assert roster_freshness()['available'] is False

    def test_it_names_the_file_time_and_the_last_imported_day(self, db_session, admin_user):
        from datetime import date, datetime
        from app.api.pool_freshness import roster_freshness
        from app.models.roster import RosterEntry
        self._file(db_session, datetime(2026, 12, 31, 20, 16))
        db_session.session.add(RosterEntry(user_id=admin_user.id, date=date(2027, 1, 31),
                                           shift='night', source='import'))
        # A day a person typed further ahead is not "what the courier covers".
        db_session.session.add(RosterEntry(user_id=admin_user.id, date=date(2027, 3, 1),
                                           shift='day', source='manual'))
        db_session.session.commit()
        got = roster_freshness(today=date(2027, 1, 1))
        assert got['available'] is True
        assert got['received_at'] == '2026-12-31T20:16:00'
        assert got['covers_to'] == '2027-01-31'
        assert got['ends_soon'] is False

    def test_it_warns_when_the_roster_runs_out_within_a_week(self, db_session, admin_user):
        """An unchanged file keeps its old date, so the warning is about the
        roster running out, not about the file's age."""
        from datetime import date, datetime
        from app.api.pool_freshness import roster_freshness
        from app.models.roster import RosterEntry
        self._file(db_session, datetime(2026, 12, 20, 8, 0))
        db_session.session.add(RosterEntry(user_id=admin_user.id, date=date(2027, 1, 31),
                                           shift='night', source='import'))
        db_session.session.commit()
        assert roster_freshness(today=date(2027, 1, 1))['ends_soon'] is False
        assert roster_freshness(today=date(2027, 1, 26))['ends_soon'] is True

    def test_the_route_carries_it(self, client, admin_user):
        from tests.conftest import get_auth_header
        r = client.get('/api/pool-freshness',
                       headers=get_auth_header(client, 'admin@test.com', 'admin123'))
        assert 'roster' in r.get_json()['data']


# ---------------------------------------------------------------- option B


def _iw49(rows):
    columns = ["Order", "Operation/Activity", "Operation short text",
               "Work Center", "Work", "Unit for work"]
    frame = pd.DataFrame(rows, columns=columns)
    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False)
    return buffer.getvalue()


FIVE = [f"70000000000{i}" for i in range(1, 6)]


def _fill_the_box(client, numbers=FIVE):
    """Day 1: IW39 alone puts these orders in the box."""
    _send(client, _iw39([_open_order(n) for n in numbers]), "IW39 YTD.XLSX", "IW39", IW39_AT)
    sync_pool_from_delivered_files(today="2026-11-30")
    assert _numbers() == set(numbers)


def _backlog(client, numbers, at=NEWER):
    _send(client, _iw39([_open_order(n) for n in numbers]), "Backlog.XLSX", "OTHER", at)


class TestTheBacklogIsTheOrderList:
    def test_the_guard_needs_80_percent_of_the_pool(self):
        from app.services.backlog_overlay import guard
        pool = {str(i) for i in range(100)}
        assert guard({str(i) for i in range(80)}, pool)["passed"] is True
        assert guard({str(i) for i in range(79)}, pool)["passed"] is False
        assert guard({"1"}, set())["passed"] is False, "empty box = no evidence"

    def test_an_order_missing_from_the_backlog_leaves_the_pool(self, client, db_session):
        _machine(db_session)
        _fill_the_box(client)
        _backlog(client, FIVE[:4])  # 4 of 5 = 80%

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert _numbers() == set(FIVE[:4])
        assert report["backlog"]["mode"] == "source"
        assert report["backlog"]["dropped_not_in_backlog"] == 1

    def test_a_thin_backlog_removes_nothing_and_warns(self, client, db_session):
        _machine(db_session)
        _fill_the_box(client)
        _backlog(client, FIVE[:3])  # 3 of 5 = 60%

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert _numbers() == set(FIVE)
        assert report["backlog"]["mode"] == "overlay"
        assert "3 of 5" in report["backlog"]["warning"]

    def test_an_empty_pool_falls_back_to_the_overlay(self, client, db_session):
        _machine(db_session)
        _deliver_pair(client, [_open_order(FIVE[0])], [_open_order(FIVE[1])])

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert _numbers() == {FIVE[0], FIVE[1]}
        assert report["backlog"]["mode"] == "overlay"
        assert "warning" not in report["backlog"]

    def test_a_job_on_a_plan_day_is_never_removed_for_absence(self, client, db_session, admin_user):
        from datetime import date, timedelta
        from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
        _machine(db_session)
        _fill_the_box(client)
        start = date(2026, 11, 29)
        plan = WorkPlan(week_start=start, week_end=start + timedelta(days=6),
                        status="draft", created_by_id=admin_user.id)
        db_session.session.add(plan)
        db_session.session.flush()
        day = WorkPlanDay(work_plan_id=plan.id, date=start + timedelta(days=1))
        db_session.session.add(day)
        db_session.session.flush()
        row = SAPWorkOrder.query.filter_by(order_number=FIVE[4]).one()
        row.work_plan_id, row.status = plan.id, "scheduled"
        db_session.session.add(WorkPlanJob(
            work_plan_day_id=day.id, job_type="corrective", equipment_id=row.equipment_id,
            sap_order_number=FIVE[4], estimated_hours=2.0, position=1))
        db_session.session.commit()
        _backlog(client, FIVE[:4])  # the planned order is missing

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert report["backlog"]["mode"] == "source"
        kept = SAPWorkOrder.query.filter_by(order_number=FIVE[4]).one()
        assert kept.work_plan_id == plan.id
        assert WorkPlanJob.query.filter_by(sap_order_number=FIVE[4]).count() == 1

    def test_a_hand_job_is_never_touched(self, client, db_session):
        _machine(db_session)
        _fill_the_box(client)
        eq = Equipment.query.filter_by(name="TT001").one()
        db_session.session.add(SAPWorkOrder(
            work_plan_id=None, order_number="MAN-1-Habc12345", order_type="MANUAL",
            job_type="corrective", equipment_id=eq.id, description="Hand job",
            estimated_hours=2, status="pending"))
        db_session.session.commit()
        _backlog(client, FIVE[:4])

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert report["backlog"]["mode"] == "source"
        assert report["backlog"]["guard"]["pool_orders"] == 5, "hand job not counted"
        assert "MAN-1-Habc12345" in _numbers()


class TestBacklogIW49:
    def _ops(self, order):
        from app.models.work_plan_job_task import WorkPlanJobTask
        return {r.operation_number for r in WorkPlanJobTask.query.filter_by(
            anchor_kind="sap", anchor_key=order, source="sap")}

    def test_a_newer_backlog_iw49_gives_an_order_its_lines(self, client, db_session, admin_user):
        _machine(db_session)
        _send(client, _iw49([[FIVE[0], "0010", "Old line", "MES-MECH", "2", "H"]]),
              "IW49 YTD.XLSX", "IW49", IW39_AT)
        _send(client, _iw49([[FIVE[0], "0020", "New line", "MES-MECH", "3", "H"],
                             [FIVE[1], "0010", "Added order", "MES-ELEC", "1", "H"]]),
              "Backlog IW49.XLSX", "OTHER", NEWER)
        _fill_the_box(client, FIVE[:2])

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert report["backlog"]["iw49"]["used"] is True
        assert self._ops(FIVE[1]) == {"0010"}, "an order the big IW49 never had"
        assert "0020" in self._ops(FIVE[0]), "the backlog's lines win for its orders"

    def test_an_older_backlog_iw49_is_ignored(self, client, db_session, admin_user):
        _machine(db_session)
        _send(client, _iw49([[FIVE[0], "0010", "Big", "MES-MECH", "2", "H"]]),
              "IW49 YTD.XLSX", "IW49", NEWER)
        _send(client, _iw49([[FIVE[0], "0099", "Old", "MES-MECH", "2", "H"]]),
              "Backlog IW49.XLSX", "OTHER", OLDER)
        _fill_the_box(client, FIVE[:1])

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert report["backlog"]["iw49"]["used"] is False
        assert self._ops(FIVE[0]) == {"0010"}

    def test_a_broken_backlog_iw49_does_not_stop_the_sync(self, client, db_session):
        _machine(db_session)
        _send(client, b"not a workbook", "Backlog IW49.XLSX", "OTHER", NEWER)
        _fill_the_box(client, FIVE[:1])

        report = sync_pool_from_delivered_files(today="2026-11-30")

        assert report["status"] == "ok"
        assert report["backlog"]["iw49"]["used"] is False
        assert "unreadable" in report["backlog"]["iw49"]["reason"]


def test_backlog_iw49_arrival_starts_a_rebuild():
    from app.api.sap_sync import feeds_the_rebuild

    assert feeds_the_rebuild("OTHER", "Backlog IW49.XLSX")
    assert not feeds_the_rebuild("OTHER", "Backlog IW49-old.XLSX")
