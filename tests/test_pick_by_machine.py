"""Pick by machine (Ali, 2026-12-04): choose the week's must-do work machine by
machine, and add a job by hand when SAP has no order for it.

Plan: tasks/pick-by-machine.md. Ali: "everything not done should be kept",
"30 days, okay".
"""

from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import Equipment, SAPWorkOrder, User, WorkPlan, WorkPlanMustDo
from tests.conftest import get_auth_header
from tests.test_sap_pool_sync import KEY, _deliver, _iw39, _open_order


@pytest.fixture(autouse=True)
def robot_key(app, tmp_path):
    # Own upload folder per test: breakdowns.json from another run must never
    # make a test pass.
    old = app.config.get("UPLOAD_FOLDER")
    app.config["SAP_SYNC_ROBOT_KEY"] = KEY
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    yield
    app.config["UPLOAD_FOLDER"] = old


@pytest.fixture
def plan(db_session, admin_user):
    p = WorkPlan(
        week_start=date.today(),
        week_end=date.today() + timedelta(days=6),
        status="draft",
        created_by_id=admin_user.id,
    )
    db.session.add(p)
    db.session.commit()
    return p


@pytest.fixture
def machine(db_session):
    eq = Equipment(
        name="RS109", serial_number="SN-RS109", equipment_type="RS", berth="east"
    )
    db.session.add(eq)
    db.session.commit()
    return eq


def _h(client):
    return get_auth_header(client, "admin@test.com", "admin123")


def _worker_header(client):
    worker = User(
        email="w@test.com",
        full_name="Worker",
        role="specialist",
        role_id="W1",
        shift="day",
    )
    worker.set_password("test123")
    db.session.add(worker)
    db.session.commit()
    return get_auth_header(client, "w@test.com", "test123")


# ---------------------------------------------------------------- Apply (bulk)


def test_apply_adds_and_removes_only_what_was_sent(client, plan):
    # A star the picker never showed (e.g. a job already placed on a day) must
    # survive Apply: only what the planner CHANGED is sent.
    db.session.add(
        WorkPlanMustDo(
            work_plan_id=plan.id,
            sap_order_number="PLACED",
            created_by_id=plan.created_by_id,
        )
    )
    db.session.add(
        WorkPlanMustDo(
            work_plan_id=plan.id,
            sap_order_number="UNTICK",
            created_by_id=plan.created_by_id,
        )
    )
    db.session.commit()
    r = client.post(
        f"/api/work-plans/{plan.id}/must-do/bulk",
        headers=_h(client),
        json={
            "add": [{"sap_order_number": "NEW1"}, {"sap_order_number": "NEW1"}],
            "remove": [{"sap_order_number": "UNTICK"}],
        },
    )
    assert r.status_code == 200
    assert sorted(r.get_json()["order_numbers"]) == ["NEW1", "PLACED"]


def test_apply_refuses_the_same_job_both_ways(client, plan):
    r = client.post(
        f"/api/work-plans/{plan.id}/must-do/bulk",
        headers=_h(client),
        json={
            "add": [{"sap_order_number": "X"}],
            "remove": [{"sap_order_number": "X"}],
        },
    )
    assert r.status_code == 400
    assert WorkPlanMustDo.query.count() == 0


def test_apply_is_all_or_nothing(client, plan):
    r = client.post(
        f"/api/work-plans/{plan.id}/must-do/bulk",
        headers=_h(client),
        json={"add": [{"sap_order_number": "OK"}, {"defect_id": 999999}]},
    )
    assert r.status_code == 404
    assert WorkPlanMustDo.query.count() == 0


def test_only_planners_apply(client, plan):
    h = _worker_header(client)
    r = client.post(
        f"/api/work-plans/{plan.id}/must-do/bulk",
        headers=h,
        json={"add": [{"sap_order_number": "X"}]},
    )
    assert r.status_code == 403


# ---------------------------------------------------------------- hand job


def test_hand_job_lands_in_the_pool_starred(client, plan, machine):
    r = client.post(
        f"/api/work-plans/{plan.id}/must-do/manual",
        headers=_h(client),
        json={
            "equipment_id": machine.id,
            "description": "  Check spreader chain  ",
            "job_type": "corrective",
            "estimated_hours": 2,
            "work_center": "MECH",
        },
    )
    assert r.status_code == 201
    number = r.get_json()["order_number"]
    assert number.startswith(f"MAN-{plan.id}-H")
    assert r.get_json()["order_numbers"] == [number]
    row = SAPWorkOrder.query.filter_by(order_number=number).one()
    assert (row.work_plan_id, row.order_type, row.status) == (
        plan.id,
        "MANUAL",
        "pending",
    )
    assert (row.description, row.estimated_hours, row.berth, row.work_center) == (
        "Check spreader chain",
        2.0,
        "east",
        "MECH",
    )
    # It shows in the same pool the board reads.
    pool = client.get(
        f"/api/work-plans/available-jobs?plan_id={plan.id}", headers=_h(client)
    )
    assert number in [o["order_number"] for o in pool.get_json()["sap_orders"]]


@pytest.mark.parametrize(
    "body, code",
    [
        ({"description": "", "job_type": "pm", "estimated_hours": 2}, 400),
        ({"description": "x", "job_type": "defect", "estimated_hours": 2}, 400),
        ({"description": "x", "job_type": "pm", "estimated_hours": 0}, 400),
        ({"description": "x", "job_type": "pm", "estimated_hours": 30}, 400),
        (
            {
                "description": "x",
                "job_type": "pm",
                "estimated_hours": 2,
                "work_center": "HYD",
            },
            400,
        ),
    ],
)
def test_hand_job_is_checked(client, plan, machine, body, code):
    r = client.post(
        f"/api/work-plans/{plan.id}/must-do/manual",
        headers=_h(client),
        json={"equipment_id": machine.id, **body},
    )
    assert r.status_code == code
    assert SAPWorkOrder.query.count() == 0 and WorkPlanMustDo.query.count() == 0


def test_hand_job_needs_a_real_machine(client, plan):
    r = client.post(
        f"/api/work-plans/{plan.id}/must-do/manual",
        headers=_h(client),
        json={
            "equipment_id": 999999,
            "description": "x",
            "job_type": "pm",
            "estimated_hours": 2,
        },
    )
    assert r.status_code == 404


def test_a_hand_job_in_the_box_survives_the_nightly_sync(client, db_session, machine):
    """Ali: "everything not done should be kept". An ended week's hand job is
    carried back into the box (work_plan_id NULL). It is never in SAP's export,
    so the stale sweep used to delete it that same night."""
    db.session.add(
        SAPWorkOrder(
            work_plan_id=None,
            order_number="MAN-1-Habc12345",
            order_type="MANUAL",
            job_type="corrective",
            equipment_id=machine.id,
            description="Hand job",
            estimated_hours=2,
            status="pending",
        )
    )
    db.session.commit()
    _deliver(client, _iw39([_open_order("700000000001", location="3700-EQ-RS_-RS109")]))
    from app.services.sap_pool_sync import sync_pool_from_delivered_files

    sync_pool_from_delivered_files(today="2026-08-23")
    assert SAPWorkOrder.query.filter_by(order_number="MAN-1-Habc12345").count() == 1


# ---------------------------------------------------------------- machines + breakdowns


def test_picker_lists_every_machine_and_says_when_breakdowns_are_unknown(
    client, plan, machine
):
    db.session.add(
        Equipment(
            name="RS200",
            serial_number="SN-RS200",
            equipment_type="RS",
            is_scrapped=True,
        )
    )
    db.session.commit()
    r = client.get(f"/api/work-plans/{plan.id}/machine-picker", headers=_h(client))
    assert r.status_code == 200
    body = r.get_json()
    assert [m["code"] for m in body["machines"]] == ["RS109"]  # scrapped left out
    assert body["breakdowns"]["available"] is False  # no sync yet
    assert body["machines"][0]["breakdowns"] is None  # "–", never a fake 0


def test_breakdowns_are_saved_by_the_sync_and_read_by_the_picker(
    client, db_session, plan, machine
):
    from app.services import breakdown_counts

    today = date(2026, 8, 23)
    bdm = {
        "Order": "700000000099",
        "MaintActivityType": "BDM",
        "Main work center": "MES-MECH",
        "System status": "TECO",
        "Functional Location": "3700-EQ-RS_-RS109",
        "Description": "Broke down",
        "Created on": (today - timedelta(days=3)).isoformat(),
    }
    _deliver(
        client, _iw39([_open_order("700000000001", location="3700-EQ-RS_-RS109"), bdm])
    )
    from app.services.sap_pool_sync import sync_pool_from_delivered_files

    sync_pool_from_delivered_files(today=today.isoformat())
    assert breakdown_counts.load()["by_machine"].get("RS109") == 1
    r = client.get(f"/api/work-plans/{plan.id}/machine-picker", headers=_h(client))
    assert r.get_json()["machines"][0]["breakdowns"] == 1


def test_only_planners_see_the_picker(client, plan):
    h = _worker_header(client)
    assert (
        client.get(f"/api/work-plans/{plan.id}/machine-picker", headers=h).status_code
        == 403
    )


# ---------------------------------------------------------------- Generate keeps typed hours


def test_generate_keeps_the_hours_typed_for_a_hand_job():
    from app.services.work_plan_generator_service import _price_bundle

    bundle = {
        "members": [
            {
                "source": "sap",
                "job_type": "pm",
                "sap_order_type": "MANUAL",
                "equipment_type": "RS",
                "description": "Hand PM",
                "estimated_hours": 2.0,
            }
        ]
    }
    _price_bundle(bundle)
    assert bundle["members"][0]["estimated_hours"] == 2.0
