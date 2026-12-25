"""The AI Planner's own records (Ali, 2026-12-10) — plan: tasks/ai-planner.md.

Ali: "a button that i make manul or ai, so when i make ai he make the plan and
everything by himself without my interaction".

Three tables, none of them touched by a person's planning:

  * plan_agent_settings — ONE row (id 1). The standing Manual / AI switch and the
    agent's timetable. Standing, not per week: switched to AI once, it stays AI
    every week until someone switches back.
  * plan_agent_runs — one row each time the agent works (weekly, daily, chat):
    when, on which week, how it ended, and its report in English and Arabic.
  * plan_agent_actions — every single change a run made, with the state BEFORE
    and AFTER and the reason. This is what makes Undo honest: it replays the
    actions backwards instead of trusting a snapshot that forgets crews.

No database foreign keys to plans, jobs or users on purpose: a job the agent
moved may later be purged by SAP closing its order, and the log must outlive it.
"""

import json
from datetime import datetime

from app.extensions import db

MODES = ("manual", "ai")
RUN_KINDS = ("weekly", "daily", "chat")
RUN_STATUSES = ("running", "done", "failed", "undone", "skipped")


class PlanAgentSettings(db.Model):
    __tablename__ = "plan_agent_settings"

    id = db.Column(db.Integer, primary_key=True)
    mode = db.Column(
        db.String(10), nullable=False, default="manual", server_default="manual"
    )
    # Publish the week by itself after planning it (Ali: "fully alone").
    auto_publish = db.Column(
        db.Boolean, nullable=False, default=True, server_default="true"
    )
    # Weekly run: Friday 18:00 Baghdad (Ali, 2026-12-10). Monday = 0.
    weekly_weekday = db.Column(
        db.Integer, nullable=False, default=4, server_default="4"
    )
    weekly_hour = db.Column(db.Integer, nullable=False, default=18, server_default="18")
    # Daily run: 05:40 Baghdad, after the 05:00 SAP sync.
    daily_hour = db.Column(db.Integer, nullable=False, default=5, server_default="5")
    daily_minute = db.Column(
        db.Integer, nullable=False, default=40, server_default="40"
    )
    # 1 = only who does which job; 2 = may propose roster changes; 3 = writes the roster.
    roster_level = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    # Which AIs the head may use, in order: "claude,openai,gemini,ollama".
    # NULL = that default order. An AI left out is never used (Ali, 2026-12-12).
    head_providers = db.Column(db.String(100), nullable=True)
    changed_by_id = db.Column(db.Integer, nullable=True)
    changed_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            "mode": self.mode,
            "auto_publish": bool(self.auto_publish),
            "weekly_weekday": self.weekly_weekday,
            "weekly_hour": self.weekly_hour,
            "daily_hour": self.daily_hour,
            "daily_minute": self.daily_minute,
            "roster_level": self.roster_level,
            "head_providers": self.head_providers,
            "changed_by_id": self.changed_by_id,
            "changed_at": self.changed_at.isoformat() if self.changed_at else None,
        }


class PlanAgentRun(db.Model):
    __tablename__ = "plan_agent_runs"

    id = db.Column(db.Integer, primary_key=True)
    work_plan_id = db.Column(db.Integer, nullable=True, index=True)
    kind = db.Column(db.String(10), nullable=False)
    status = db.Column(
        db.String(10), nullable=False, default="running", server_default="running"
    )
    # False = the run used the fixed rules only (no AI key, or the AI was down).
    head_used = db.Column(
        db.Boolean, nullable=False, default=False, server_default="false"
    )
    triggered_by_id = db.Column(db.Integer, nullable=True)
    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ended_at = db.Column(db.DateTime, nullable=True)
    report_en = db.Column(db.Text, nullable=True)
    report_ar = db.Column(db.Text, nullable=True)
    summary = db.Column(db.Text, nullable=True)  # JSON

    actions = db.relationship(
        "PlanAgentAction",
        backref="run",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="PlanAgentAction.seq",
    )

    def to_dict(self, language="en", with_actions=False):
        data = {
            "id": self.id,
            "work_plan_id": self.work_plan_id,
            "kind": self.kind,
            "status": self.status,
            "head_used": bool(self.head_used),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "report": (self.report_ar if language == "ar" else None) or self.report_en,
            "summary": _load(self.summary),
        }
        if with_actions:
            data["actions"] = [a.to_dict() for a in self.actions]
        return data


class PlanAgentAction(db.Model):
    __tablename__ = "plan_agent_actions"

    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(
        db.Integer, db.ForeignKey("plan_agent_runs.id"), nullable=False, index=True
    )
    seq = db.Column(db.Integer, nullable=False)
    tool = db.Column(db.String(40), nullable=False)
    job_id = db.Column(db.Integer, nullable=True)
    sap_order_number = db.Column(db.String(50), nullable=True)
    before = db.Column(db.Text, nullable=True)  # JSON
    after = db.Column(db.Text, nullable=True)  # JSON
    reason = db.Column(db.Text, nullable=True)
    undone_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "seq": self.seq,
            "tool": self.tool,
            "job_id": self.job_id,
            "sap_order_number": self.sap_order_number,
            "before": _load(self.before),
            "after": _load(self.after),
            "reason": self.reason,
            "undone_at": self.undone_at.isoformat() if self.undone_at else None,
        }


def _load(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None
