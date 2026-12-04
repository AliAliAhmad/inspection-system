"""A job the planner marked ⭐ must-do for one week (Ali, 2026-12-04).

Ali: "I choose what I will do this week so you add." He ticks pool jobs; Generate
places every ⭐ job FIRST (they may fill a day to the full 8 h shift), then fills
the rest of the week from the pool as before. A placed ⭐ job is locked, so a
later Re-generate leaves it where it is.

ONE MARK = ONE POOL ITEM, on ONE week
=====================================

Exactly one of `sap_order_number` / `defect_id` is set:

  * a SAP order is marked by its ORDER NUMBER, not by a pool row id — the nightly
    sync rebuilds pool rows, the number survives it;
  * an app defect (no SAP order) is marked by its defect id.

The mark lives on the WEEK (work_plan_id), so next week starts clean and two
planners looking at the same week see the same stars. Deleting the plan deletes
its marks (cascade on WorkPlan.must_do).
"""

from datetime import datetime

from app.extensions import db


class WorkPlanMustDo(db.Model):
    __tablename__ = "work_plan_must_do"

    id = db.Column(db.Integer, primary_key=True)
    work_plan_id = db.Column(
        db.Integer, db.ForeignKey("work_plans.id"), nullable=False, index=True
    )
    sap_order_number = db.Column(db.String(50), nullable=True)
    defect_id = db.Column(db.Integer, db.ForeignKey("defects.id"), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    created_by = db.relationship("User", foreign_keys=[created_by_id])

    __table_args__ = (
        db.UniqueConstraint(
            "work_plan_id", "sap_order_number", name="uq_must_do_order"
        ),
        db.UniqueConstraint("work_plan_id", "defect_id", name="uq_must_do_defect"),
        db.CheckConstraint(
            "(sap_order_number IS NOT NULL AND defect_id IS NULL) OR "
            "(sap_order_number IS NULL AND defect_id IS NOT NULL)",
            name="check_must_do_one_target",
        ),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "work_plan_id": self.work_plan_id,
            "sap_order_number": self.sap_order_number,
            "defect_id": self.defect_id,
            "created_by_id": self.created_by_id,
            "created_by_name": self.created_by.full_name if self.created_by else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
