"""
The AI Planner's routes (Ali, 2026-12-10) — plan: tasks/ai-planner.md.

Own file (knot 4, option C: new work-plan features never go into
app/api/work_plans.py). Same blueprint, URLs under /api/work-plans.

Step 0: the Manual / AI switch and the run log. Reading is for planners;
CHANGING the switch is for admins only — it decides whether a machine may
publish and move a live week by itself.
"""

from datetime import datetime

from flask import jsonify, request
from flask_jwt_extended import jwt_required

from app.api.work_plans import admin_required, bp, engineer_or_admin_required
from app.exceptions.api_exceptions import NotFoundError, ValidationError
from app.extensions import db
from app.models import WorkPlan
from app.models.plan_agent import MODES, PlanAgentRun
from app.services.plan_agent import brain
from app.services.plan_agent.mode import (
    agent_enabled,
    ai_mode_on,
    get_settings,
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
    "head_providers": None,
    "changed_by_id": None,
    "changed_at": None,
}


def _settings_payload():
    row = read_settings()
    data = row.to_dict() if row else dict(DEFAULTS)
    data["enabled"] = agent_enabled()
    # What is really in force: the board may say AI while the server says no.
    data["effective_mode"] = "ai" if ai_mode_on() else "manual"
    # Which AIs the head may use, in order, and which are ready (key set). Never a key.
    data["provider_order"] = list(brain.stored_order())
    data["providers"] = brain.providers_status()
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


@bp.route("/agent/providers", methods=["PUT"])
@jwt_required()
def put_agent_providers():
    """The AIs the head may use, in order (Ali, 2026-12-12). Admin only.

    Body: {"order": ["claude", "gemini"]}. An AI left out is never used. Only the
    four known names, no repeats, at least one. Changes nothing else.
    """
    user = admin_required()
    order = (request.get_json(silent=True) or {}).get("order")
    if not isinstance(order, list) or not order:
        raise ValidationError("order must be a non-empty list")
    if any(not isinstance(name, str) or name not in brain.PROVIDERS for name in order):
        raise ValidationError(f"order may only hold {', '.join(brain.PROVIDERS)}")
    if len(set(order)) != len(order):
        raise ValidationError("each AI may appear only once")
    row = get_settings()
    row.head_providers = ",".join(order)
    row.changed_by_id = user.id
    row.changed_at = datetime.utcnow()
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
        # A chat that only answered is the asker's own (step 6, 2027-01-01); one
        # that changed the plan is shown to every planner, with its Undo.
        .filter(
            db.or_(
                PlanAgentRun.kind != "chat",
                PlanAgentRun.status.in_(("done", "undone")),
            )
        )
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


# ── Step 1: run now, and undo ────────────────────────────────────────────────

def _run_in_background(run_id):
    """A weekly run outlives a web request (Generate, then publish, later an AI
    loop), so it works in its own thread with its own app context."""
    import threading

    from flask import current_app
    app = current_app._get_current_object()

    def work():
        with app.app_context():
            from app.services.plan_agent.weekly import execute_weekly
            try:
                execute_weekly(run_id)
            finally:
                db.session.remove()

    threading.Thread(target=work, daemon=True).start()


@bp.route('/agent/run', methods=['POST'])
@jwt_required()
def run_agent_now():
    """Plan a week now. Body: {"week_start": "YYYY-MM-DD"} — a Sunday; left out =
    next week. Answers at once; the board reads the run from /agent-runs."""
    from datetime import datetime, timedelta

    from app.services.plan_agent.weekly import prepare_weekly
    from app.utils.decorators import planning_today

    user = admin_required()
    if not ai_mode_on():
        raise ValidationError("Switch the board to AI first: the agent only works in AI mode.")
    data = request.get_json(silent=True) or {}
    if data.get("kind") == "daily":
        # The morning check, now. No AI call in it, so it answers in one request.
        from app.services.plan_agent.daily import run_daily

        run = run_daily(triggered_by_id=user.id)
        return jsonify({"status": "success", "data": {
            "run_id": run.id, "work_plan_id": run.work_plan_id, "run_status": run.status}}), 200
    week_start = None
    if data.get('week_start'):
        try:
            week_start = datetime.strptime(str(data['week_start']), '%Y-%m-%d').date()
        except ValueError:
            raise ValidationError("week_start must be YYYY-MM-DD")
        today = planning_today()
        if week_start.weekday() != 6:
            raise ValidationError("A planning week starts on a Sunday")
        if week_start + timedelta(days=6) < today or week_start > today + timedelta(days=14):
            raise ValidationError("Only this week or the next two can be planned")

    from app.services.plan_agent.weekly import next_week_start
    week_start = week_start or next_week_start(planning_today())
    plan = WorkPlan.query.filter_by(week_start=week_start).first()
    if plan is not None:
        from app.services.plan_agent.weekly import is_stuck
        busy = [r for r in PlanAgentRun.query.filter_by(work_plan_id=plan.id, status='running')
                if not is_stuck(r)]
        if busy:
            raise ValidationError("The agent is already working on this week.")
    try:
        plan, run = prepare_weekly(week_start=week_start, triggered_by_id=user.id)
    except ValueError as error:
        raise ValidationError(str(error))
    _run_in_background(run.id)
    return jsonify({'status': 'success',
                    'data': {'run_id': run.id, 'work_plan_id': plan.id,
                             'week_start': plan.week_start.isoformat()}}), 202


@bp.route('/agent-runs/<int:run_id>/undo', methods=['POST'])
@jwt_required()
def undo_agent_run(run_id):
    """Reverse one finished run: its jobs go back to the pool, the week goes back
    to draft. A job someone has started since is kept and named."""
    from app.services.plan_agent import ledger

    admin_required()
    run = db.session.get(PlanAgentRun, run_id)
    if run is None:
        raise NotFoundError("Run not found")
    if run.status != 'done':
        raise ValidationError("Only a finished run can be undone.")
    if not ledger.is_latest_live_run(run):
        raise ValidationError("A newer run stands on this week. Undo that one first.")
    result = ledger.undo_run(run)
    return jsonify({'status': 'success', 'data': result}), 200


# ── Step 5: the fleet rules ──────────────────────────────────────────────────

@bp.route('/agent/fleet', methods=['GET'])
@jwt_required()
def get_fleet():
    """Per machine type: how many exist, how many are down, and its rule."""
    from app.services.plan_agent import fleet

    engineer_or_admin_required()
    known = fleet.rules()
    rows = [{"equipment_type": kind, "total": slot["total"], "down_now": slot["down"],
             "unknown": slot.get("unknown"),
             "rule": known[kind].to_dict() if kind in known else None}
            for kind, slot in sorted(fleet.fleet_now().items())]
    return jsonify({'status': 'success', 'data': rows}), 200


@bp.route('/agent/fleet/<string:equipment_type>', methods=['PUT'])
@jwt_required()
def put_fleet_rule(equipment_type):
    """A person sets (or corrects) one type's rule. It is then final for the AI."""
    from app.services.plan_agent import fleet

    user = admin_required()
    data = request.get_json(silent=True) or {}
    try:
        row = fleet.set_rule(equipment_type, data.get('min_available'),
                             data.get('importance_rank'), 'human',
                             note=data.get('note'), user_id=user.id)
    except ValueError as error:
        db.session.rollback()
        raise ValidationError(str(error))
    db.session.commit()
    return jsonify({'status': 'success', 'data': row.to_dict()}), 200


# ── Step 6: talking to the planner (Ali, 2027-01-01: "1a 2b 3b") ─────────────

def _answer_in_background(run_id):
    """An AI answer can take minutes and a web request ends at 120 s, so the
    answer is worked out in its own thread; the board asks for it again."""
    import threading

    from flask import current_app
    app = current_app._get_current_object()

    def work():
        with app.app_context():
            from app.services.plan_agent.chat import answer
            try:
                answer(run_id)
            finally:
                db.session.remove()

    threading.Thread(target=work, daemon=True).start()


@bp.route('/agent/chat', methods=['POST'])
@jwt_required()
def ask_the_planner():
    """Body: {"message": "..."}. Engineers and admins. Answers at once with the
    run id; GET /agent/chat/<id> gives the answer when it is ready."""
    from app.services.plan_agent.chat import chat_payload, start

    user = engineer_or_admin_required()
    data = request.get_json(silent=True) or {}
    try:
        run = start(user, data.get('message'), get_language(), 'web')
    except ValueError as error:
        raise ValidationError(str(error))
    _answer_in_background(run.id)
    return jsonify({'status': 'success', 'data': chat_payload(run)}), 202


@bp.route('/agent/chat', methods=['GET'])
@jwt_required()
def my_planner_chat():
    """This person's last 20 questions and answers, oldest first."""
    from app.services.plan_agent.chat import chat_payload

    user = engineer_or_admin_required()
    runs = (PlanAgentRun.query.filter_by(kind='chat', triggered_by_id=user.id)
            .order_by(PlanAgentRun.id.desc()).limit(20).all())
    return jsonify({'status': 'success',
                    'data': [chat_payload(r) for r in reversed(runs)]}), 200


@bp.route('/agent/chat/<int:run_id>', methods=['GET'])
@jwt_required()
def one_planner_answer(run_id):
    """One question and its answer — only the person who asked may read it."""
    from app.services.plan_agent.chat import chat_payload

    user = engineer_or_admin_required()
    run = db.session.get(PlanAgentRun, run_id)
    if run is None or run.kind != 'chat' or run.triggered_by_id != user.id:
        raise NotFoundError('No such question')
    return jsonify({'status': 'success', 'data': chat_payload(run)}), 200
