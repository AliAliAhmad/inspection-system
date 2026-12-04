"""This week's supervisors (Ali, 2026-12-04).

"Usually one supervisor per berth for day, the night is one for both, and it is
changeable, and the supervisors are the engineers."

  * three slots on the WEEK: East (day), West (day), Night (both berths);
  * a new week starts with LAST week's three — copied the first time the week is
    read, so nobody types them every Sunday;
  * any job WITHOUT a supervisor gets the one for its berth; a both-berth job
    gets East (Ali chose that); a supervisor set by hand is NEVER overwritten;
  * Night is stored only: a planned job has no day/night mark yet.

`WorkPlanJob.engineer_id` is the supervisor field (see SUPERVISOR_ROLES in
app/api/work_plans.py) — no second column, and naming one costs a day nothing.
"""

from app.extensions import db
from app.models import User, WorkPlan
from app.utils.roles import PLANNING_ROLES

SLOTS = ("supervisor_east_id", "supervisor_west_id", "supervisor_night_id")


def _has_slots():
    return all(hasattr(WorkPlan, s) for s in SLOTS)


def ensure_week_supervisors(plan):
    """Copy last week's three onto a week that has none yet. True if it copied."""
    if not _has_slots() or any(getattr(plan, s) for s in SLOTS):
        return False
    previous = (
        WorkPlan.query.filter(WorkPlan.week_start < plan.week_start)
        .order_by(WorkPlan.week_start.desc())
        .all()
    )
    for older in previous:
        if any(getattr(older, s) for s in SLOTS):
            for s in SLOTS:
                setattr(plan, s, getattr(older, s))
            return True
    return False


def supervisor_for(plan, berth):
    """The day supervisor for a job's berth: west -> West, anything else -> East."""
    if not _has_slots():
        return None
    if (berth or "").lower() == "west":
        return plan.supervisor_west_id
    return plan.supervisor_east_id


def fill_missing_supervisors(plan, jobs):
    """Give every job WITHOUT a supervisor the week's one for its berth. Count filled."""
    filled = 0
    for job in jobs:
        if job.engineer_id:
            continue
        sup = supervisor_for(plan, job.berth)
        if sup:
            job.engineer_id = sup
            filled += 1
    return filled


def validate_supervisor_ids(data):
    """{slot: id|None} from a PUT body; each id must be an active engineer/admin."""
    out = {}
    for key, slot in (
        ("east", "supervisor_east_id"),
        ("west", "supervisor_west_id"),
        ("night", "supervisor_night_id"),
    ):
        if key not in data:
            continue
        value = data[key]
        if value in (None, ""):
            out[slot] = None
            continue
        try:
            user_id = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a user id")
        user = db.session.get(User, user_id)
        if not user or not user.is_active or user.role not in PLANNING_ROLES:
            raise ValueError(f"{key}: supervisors must be active engineers or admins")
        out[slot] = user_id
    return out
