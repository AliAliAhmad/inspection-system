"""IK17 -> Running hours page (Ali, 2026-12-10: "OK step 1").

His rules: the sheet fills only empty dates (2b); history is never changed (3).
"""

import io
from datetime import date, datetime

import pandas as pd

from app.extensions import db
from app.models import Equipment
from app.models.running_hours import RunningHoursReading
from app.services.ik17_readings import SAP_NOTE, plan_readings
from app.services.sap_pool_sync import sync_pool_from_delivered_files
from tests.test_sap_pool_sync import _deliver, _iw39, _open_order, robot_key  # noqa: F401

TODAY = date(2026, 12, 10)
LOC = "3700-EQ-TT_-TT001"


def _ik17(rows):
    frame = pd.DataFrame(
        rows, columns=["Date", "Counter reading", "Functional Location"]
    )
    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False)
    return buffer.getvalue()


def _d(text):
    return datetime.fromisoformat(text)


class TestThePlan:
    def test_never_writes_before_the_newest_reading_even_when_higher(self):
        # A person typed 50 on 12-05 (lower than SAP's 60 on 12-01): only the
        # "never the past" rule stops SAP's older reading.
        index = {"TT001": [(_d("2026-12-01"), 60)]}
        existing = {7: {"latest_day": date(2026, 12, 5), "latest_hours": 50.0}}
        to_add, _ = plan_readings(index, {"TT001": 7}, existing, TODAY)
        assert to_add == []

    def test_fills_only_empty_dates_and_never_the_past(self):
        index = {
            "TT001": [
                (_d("2026-12-01"), 100),
                (_d("2026-12-03"), 120),
                (_d("2026-12-05"), 150),
            ]
        }
        existing = {
            7: {
                "latest_day": date(2026, 12, 3),
                "latest_hours": 118.0,
            }
        }
        to_add, _ = plan_readings(index, {"TT001": 7}, existing, TODAY)
        assert to_add == [(7, date(2026, 12, 5), 150.0)], (
            "12-01 is before the newest reading; 12-03 already has a person's reading"
        )

    def test_a_meter_going_backwards_is_skipped_and_named(self):
        index = {"TT033": [(_d("2026-12-01"), 8974), (_d("2026-12-02"), 3161)]}
        to_add, report = plan_readings(index, {"TT033": 1}, {}, TODAY)
        assert to_add == [(1, date(2026, 12, 1), 8974.0)]
        assert report["skipped_backward"] == 1
        assert report["backward"][0]["machine"] == "TT033"

    def test_future_dates_are_skipped_and_the_last_of_a_day_wins(self):
        index = {
            "TT001": [
                (_d("2026-12-04T08:00"), 10),
                (_d("2026-12-04T17:00"), 12),
                (_d("2026-12-31"), 99),
            ]
        }
        to_add, _ = plan_readings(index, {"TT001": 1}, {}, TODAY)
        assert to_add == [(1, date(2026, 12, 4), 12.0)]

    def test_a_machine_not_in_the_app_is_counted(self):
        _, report = plan_readings({"XX999": [(_d("2026-12-01"), 1)]}, {}, {}, TODAY)
        assert report["machines_not_in_app"] == 1 and report["added"] == 0


class TestTheNightlyRebuild:
    def _setup(self, client, db_session):
        eq = Equipment(name="TT001", serial_number="SN-TT001", equipment_type="tractor")
        db_session.session.add(eq)
        db_session.session.commit()
        _deliver(client, _iw39([_open_order("700000000001", location=LOC)]))
        return eq

    def test_readings_land_on_the_page_once(self, client, db_session, admin_user):
        eq = self._setup(client, db_session)
        _deliver(
            client,
            _ik17([["2026-12-01", "1,000", LOC], ["2026-12-05", "1,050", LOC]]),
            sheet_name="IK17",
            filename="IK17 YTD.XLSX",
        )

        report = sync_pool_from_delivered_files(today="2026-12-10")
        sync_pool_from_delivered_files(
            today="2026-12-10"
        )  # a second night adds nothing

        rows = (
            RunningHoursReading.query.filter_by(equipment_id=eq.id)
            .order_by(RunningHoursReading.recorded_at)
            .all()
        )
        assert [(r.hours, r.notes, r.source) for r in rows] == [
            (1000.0, SAP_NOTE, "meter"),
            (1050.0, SAP_NOTE, "meter"),
        ]
        assert report["running_hours"]["added"] == 2
        assert rows[0].to_dict()["recorded_by"]["full_name"] == "SAP IK17"

    def test_a_persons_reading_is_never_replaced_or_backfilled(
        self, client, db_session, admin_user
    ):
        eq = self._setup(client, db_session)
        db_session.session.add(
            RunningHoursReading(
                equipment_id=eq.id,
                hours=1040,
                recorded_at=datetime(2026, 12, 5, 9, 0),
                recorded_by_id=admin_user.id,
                source="manual",
            )
        )
        db_session.session.commit()
        _deliver(
            client,
            _ik17(
                [
                    ["2026-12-01", "1000", LOC],
                    ["2026-12-05", "1050", LOC],
                    ["2026-12-08", "1090", LOC],
                ]
            ),
            sheet_name="IK17",
            filename="IK17 YTD.XLSX",
        )

        sync_pool_from_delivered_files(today="2026-12-10")

        rows = (
            RunningHoursReading.query.filter_by(equipment_id=eq.id)
            .order_by(RunningHoursReading.recorded_at)
            .all()
        )
        assert [(r.hours, r.source) for r in rows] == [
            (1040.0, "manual"),
            (1090.0, "meter"),
        ]

    def test_a_broken_ik17_import_never_stops_the_rebuild(
        self, client, db_session, monkeypatch, admin_user
    ):
        self._setup(client, db_session)
        _deliver(
            client,
            _ik17([["2026-12-01", "1000", LOC]]),
            sheet_name="IK17",
            filename="IK17 YTD.XLSX",
        )
        import app.services.ik17_readings as mod

        def boom(*a, **k):
            raise RuntimeError("db down")

        monkeypatch.setattr(mod, "plan_readings", boom)

        report = sync_pool_from_delivered_files(today="2026-12-10")

        assert report["status"] == "ok"
        assert "failed" in report["running_hours"]["reason"]
        assert db.session.query(RunningHoursReading).count() == 0


class TestMeterSwap:
    """Ali, 2026-12-10: "fix meter swap" — a new meter starts low."""

    def _machine(self, db_session, admin_user, hours=8974.0):
        from app.models.running_hours import ServiceInterval
        eq = Equipment(name="TT033", serial_number="SN-TT033", equipment_type="tractor")
        db_session.session.add(eq)
        db_session.session.flush()
        db_session.session.add(RunningHoursReading(
            equipment_id=eq.id, hours=hours, recorded_at=datetime(2026, 12, 1),
            recorded_by_id=admin_user.id, source="manual"))
        db_session.session.add(ServiceInterval(
            equipment_id=eq.id, service_interval_hours=250, alert_threshold_hours=50,
            last_service_hours=8750, next_service_hours=9000))
        db_session.session.commit()
        return eq

    def _post(self, client, eq, body):
        from tests.conftest import get_auth_header
        return client.post(f"/api/equipment/{eq.id}/running-hours", json=body,
                           headers=get_auth_header(client, "admin@test.com", "admin123"))

    def test_a_lower_reading_without_the_tick_is_still_refused(self, client, db_session, admin_user):
        eq = self._machine(db_session, admin_user)
        r = self._post(client, eq, {"hours": 100})
        assert r.status_code == 400
        assert "Meter replaced" in r.get_json()["message"]

    def test_with_the_tick_it_is_saved_and_the_service_count_carries_on(
            self, client, db_session, admin_user):
        from app.models.running_hours import RunningHoursAlert, ServiceInterval
        eq = self._machine(db_session, admin_user)
        r = self._post(client, eq, {"hours": 100, "meter_replaced": True, "notes": "new cluster"})
        assert r.status_code == 201, r.get_json()
        assert r.get_json()["data"]["notes"] == "Meter replaced (old meter 8974 h) — new cluster"
        si = ServiceInterval.query.filter_by(equipment_id=eq.id).one()
        assert si.next_service_hours - 100 == 9000 - 8974, "hours to service unchanged"
        assert RunningHoursAlert.query.filter_by(alert_type="hours_spike").count() == 0

    def test_the_tick_on_a_higher_reading_changes_nothing(self, client, db_session, admin_user):
        from app.models.running_hours import ServiceInterval
        eq = self._machine(db_session, admin_user)
        r = self._post(client, eq, {"hours": 8990, "meter_replaced": True})
        assert r.status_code == 201
        assert r.get_json()["data"]["notes"] is None
        assert ServiceInterval.query.filter_by(equipment_id=eq.id).one().next_service_hours == 9000

    def test_sap_carries_on_from_the_new_meter(self):
        to_add, _ = plan_readings({"TT033": [(_d("2026-12-08"), 150)]}, {"TT033": 1},
                                  {1: {"latest_day": date(2026, 12, 5), "latest_hours": 100.0}},
                                  TODAY)
        assert to_add == [(1, date(2026, 12, 8), 150.0)]

    def test_a_person_cannot_write_the_sap_note(self, client, db_session, admin_user):
        from tests.conftest import get_auth_header
        eq = self._machine(db_session, admin_user)
        assert self._post(client, eq, {"hours": 9000, "notes": " SAP IK17 "}).status_code == 400
        r = client.post("/api/equipment/running-hours/bulk-update",
                        json={"updates": [{"equipment_id": eq.id, "hours": 9001, "notes": "SAP IK17"}]},
                        headers=get_auth_header(client, "admin@test.com", "admin123"))
        assert r.get_json()["data"]["errors"][0]["error"].startswith("This note is reserved")
        assert RunningHoursReading.query.filter_by(notes="SAP IK17").count() == 0
