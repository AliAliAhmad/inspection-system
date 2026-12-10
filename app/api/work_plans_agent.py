"""
The AI Planner's routes (Ali, 2026-12-10) — plan: tasks/ai-planner.md.

Own file (knot 4, option C: new work-plan features never go into
app/api/work_plans.py). Same blueprint, URLs under /api/work-plans.

Step 0: the Manual / AI switch and the run log. Reading is for planners;
CHANGING the switch is for admins only — it decides whether a machine may
publish and move a live week by itself.
"""

from flask import jsonify, request
from flask_jwt_extended import jwt_required

from app.api.work_plans import admin_required, bp, engineer_or_admin_required
from app.exceptions.api_exceptions import NotFoundError, ValidationError
from app.extensions import db
from app.models import WorkPlan
from app.models.plan_agent import MODES, PlanAgentRun
from app.services.plan_agent.mode import (
    agent_enabled,
    ai_mode_on,
    read_settings,
    set_mode,
)
from app.utils.decorators import get_language

DEFAULTS = {
    "mode": "manual",
    "auto_publish": True,
    "weekly_weekday": 4,
    "weekly_hour": 18,
    "daily_hour": 5,
    "daily_minute": 40,
    "roster_level": 1,
    "changed_by_id": None,
    "changed_at": None,
}


def _settings_payload():
    row = read_settings()
    data = row.to_dict() if row else dict(DEFAULTS)
    data["enabled"] = agent_enabled()
    # What is really in force: the board may say AI while the server says no.
    data["effective_mode"] = "ai" if ai_mode_on() else "manual"
    return data


@bp.route("/agent/settings", methods=["GET"])
@jwt_required()
def get_agent_settings():
    engineer_or_admin_required()
    return jsonify({"status": "success", "data": _settings_payload()}), 200


@bp.route("/agent/settings", methods=["PUT"])
@jwt_required()
def put_agent_settings():
    user = admin_required()
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    if mode not in MODES:
        raise ValidationError("mode must be 'manual' or 'ai'")
    if mode == "ai" and not agent_enabled():
        raise ValidationError(
            "The planning agent is switched off on the server (PLAN_AGENT_ENABLED). "
            "Switch it on there first."
        )
    row = set_mode(mode, user.id)
    if "auto_publish" in data:
        if not isinstance(data["auto_publish"], bool):
            raise ValidationError("auto_publish must be true or false")
        row.auto_publish = data["auto_publish"]
    db.session.commit()
    return jsonify({"status": "success", "data": _settings_payload()}), 200


@bp.route("/<int:plan_id>/agent-runs", methods=["GET"])
@jwt_required()
def list_agent_runs(plan_id):
    engineer_or_admin_required()
    if not db.session.get(WorkPlan, plan_id):
        raise NotFoundError("Work plan not found")
    runs = (
        PlanAgentRun.query.filter_by(work_plan_id=plan_id)
        .order_by(PlanAgentRun.started_at.desc())
        .limit(50)
        .all()
    )
    language = get_language()
    return jsonify(
        {
            "status": "success",
            "data": [r.to_dict(language, with_actions=True) for r in runs],
        }
    ), 200
