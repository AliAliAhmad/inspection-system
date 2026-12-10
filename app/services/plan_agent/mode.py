"""Manual or AI: the standing switch (Ali, 2026-12-10).

TWO switches must both be on before the agent does anything:

  * `PLAN_AGENT_ENABLED` — the server's master switch (an env var, default off).
    Turning the agent off needs no deploy and no one logged in.
  * `plan_agent_settings.mode == 'ai'` — the button on the board.

A HAND EDIT IN AI MODE LOCKS THE JOB (Ali: "Never touch it again"). `locked`
already protects a job from Generate; `lock_source` says WHO locked it, because
the agent may move its own locks and never a person's:

    human    a planner locked it, or edited it by hand while the board was on AI
    must_do  Generate locked a ⭐ job it placed
    agent    the agent pinned it
    NULL     rows from before this column existed = a person's lock
"""

from datetime import datetime

from flask import current_app

from app.extensions import db
from app.models.plan_agent import MODES, PlanAgentSettings

SETTINGS_ID = 1


def agent_enabled():
    return bool(current_app.config.get("PLAN_AGENT_ENABLED", False))


def read_settings():
    """The settings row, or None when nobody has ever touched the switch."""
    return db.session.get(PlanAgentSettings, SETTINGS_ID)


def get_settings():
    """The settings row, created (not committed) on first use."""
    row = read_settings()
    if row is None:
        row = PlanAgentSettings(id=SETTINGS_ID, mode="manual")
        db.session.add(row)
        db.session.flush()
    return row


def ai_mode_on():
    """True only when the server allows the agent AND the board is on AI."""
    if not agent_enabled():
        return False
    row = read_settings()
    return bool(row and row.mode == "ai")


def set_mode(mode, user_id):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    row = get_settings()
    row.mode = mode
    row.changed_by_id = user_id
    row.changed_at = datetime.utcnow()
    return row


def note_hand_edit(*jobs):
    """A person moved or edited these jobs. In AI mode that locks them for good.

    Does nothing in Manual mode, so every existing flow is unchanged. Does not
    commit: the caller's own commit saves it together with the edit.
    """
    if not ai_mode_on():
        return 0
    marked = 0
    for job in jobs:
        if job is None:
            continue
        job.locked = True
        job.lock_source = "human"
        marked += 1
    return marked


AI_RUNS_THE_BOARD_EN = ("The AI planner runs the board. Switch to Manual first "
                        "(the Manual / AI button), then try again.")
AI_RUNS_THE_BOARD_AR = ("المخطِّط الآلي يدير اللوحة. حوّل إلى الوضع اليدوي أولاً "
                        "(زر يدوي / ذكاء اصطناعي) ثم حاول مرة أخرى.")


def refuse_if_ai_planning():
    """Generate, Reject, Auto-schedule and Clear re-plan the WHOLE week. While the
    agent owns the week they would fight it, so the server refuses them — the web
    hiding the buttons is not a guard (the API and Telegram still reach them)."""
    if ai_mode_on():
        from app.exceptions.api_exceptions import ForbiddenError
        raise ForbiddenError(AI_RUNS_THE_BOARD_EN)
