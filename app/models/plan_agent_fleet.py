"""Fleet knowledge for the AI planner (step 5, 2026-12-11).

Ali chose three business facts for the planner: the minimum machines of each
type that must stay working, how important each type is, and the ship
schedule (that one waits for a courier file). He said the AI works the numbers
out and he corrects them.

  * fleet_availability_days — one row per machine type per day: how many exist
    and how many were available. Written once a day from the planners' mail.
    The app kept only the LATEST mail before this, so there was no history to
    learn from; history starts the day this ships. Append-only: a day's row is
    written once and never changed.
  * plan_agent_fleet_rules — per machine type: minimum that must stay
    available, importance rank (1 = most important), and who set it. A row a
    PERSON set is never overwritten by the AI.
"""

from datetime import datetime

from app.extensions import db

RULE_SOURCES = ("ai", "human")


class FleetAvailabilityDay(db.Model):
    __tablename__ = "fleet_availability_days"

    id = db.Column(db.Integer, primary_key=True)
    day = db.Column(db.Date, nullable=False)
    equipment_type = db.Column(db.String(50), nullable=False)
    total = db.Column(db.Integer, nullable=False)
    available = db.Column(db.Integer, nullable=False)
    mail_received_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint(
            "day", "equipment_type", name="uq_fleet_availability_day_type"
        ),
    )

    def to_dict(self):
        return {
            "day": self.day.isoformat(),
            "equipment_type": self.equipment_type,
            "total": self.total,
            "available": self.available,
        }


class PlanAgentFleetRule(db.Model):
    __tablename__ = "plan_agent_fleet_rules"

    id = db.Column(db.Integer, primary_key=True)
    equipment_type = db.Column(db.String(50), nullable=False, unique=True)
    min_available = db.Column(db.Integer, nullable=True)
    importance_rank = db.Column(db.Integer, nullable=True)
    source = db.Column(db.String(10), nullable=False, default="ai")
    note = db.Column(db.Text, nullable=True)
    updated_by_id = db.Column(db.Integer, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "equipment_type": self.equipment_type,
            "min_available": self.min_available,
            "importance_rank": self.importance_rank,
            "source": self.source,
            "note": self.note,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
