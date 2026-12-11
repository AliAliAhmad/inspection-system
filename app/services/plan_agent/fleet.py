"""Fleet knowledge: how many machines of each type exist, how many are down,
the minimum that must stay working, and how important each type is.

AI planner step 5 (Ali, 2026-12-11). The terminal earns money only while
enough machines serve the ships; a maintenance plan that stops too many reach
stackers on one day is a bad plan however well it fills the crews' hours.

  * `fleet_now()`    per type: total machines, how many the planners' mail says
                     are down (None when the mail is missing or old).
  * `record_day()`   writes today's numbers once (history starts the day this
                     ships — the app kept only the latest mail before).
  * `rules()`        the minimum / importance per type. A PERSON's row is never
                     overwritten by the AI (`set_rule`).
  * `week_risks()`   days where planned maintenance + machines already down
                     would leave a type below its minimum. REPORTED, never
                     enforced by moving jobs: which job gives way is a
                     judgement the daily run and the AI head make later.

Machines are matched to the mail by the first word of their name, upper-case
(the mail writes "RS109", the app may hold "RS109 Reach Stacker").
"""

from datetime import datetime

from app.extensions import db
from app.models.plan_agent_fleet import FleetAvailabilityDay, PlanAgentFleetRule

MAX_RANK = 99


def _key(name):
    return (str(name or "").strip().split() or [""])[0].upper()


def _machines():
    from app.models import Equipment

    return [
        e
        for e in Equipment.query.filter(Equipment.is_scrapped.is_(False)).all()
        if e.equipment_type
    ]


def mail_keys():
    """{"up": keys, "down": keys} from the fresh availability mail, or None when
    there is no fresh mail (old news is not sent as fact).

    Ali, 2026-12-11: the mail lists EVERY machine, working or not. So a machine
    of the app that is missing from it is UNKNOWN (a name that does not match,
    or a gap in the mail) — never quietly counted as working.
    """
    try:
        from app.services.eqt_availability import current_list

        data = current_list()
    except Exception:
        return None
    if not data.get("available") or data.get("is_stale"):
        return None
    rows = data.get("rows", [])
    return {"up": {_key(r.get("equipment")) for r in rows if r.get("available")},
            "down": {_key(r.get("equipment")) for r in rows if not r.get("available")}}


def down_keys():
    """Machine keys the fresh mail says are down, or None without a fresh mail."""
    mail = mail_keys()
    return None if mail is None else mail["down"]


def fleet_now():
    """{type: {"total", "down", "unknown"}} — `down` / `unknown` are None when
    the mail is not fresh. Unknown = in the app, missing from the mail."""
    mail = mail_keys()
    fleet = {}
    for machine in _machines():
        empty = 0 if mail is not None else None
        slot = fleet.setdefault(machine.equipment_type,
                                {"total": 0, "down": empty, "unknown": empty})
        slot["total"] += 1
        if mail is None:
            continue
        key = _key(machine.name)
        if key in mail["down"]:
            slot["down"] += 1
        elif key not in mail["up"]:
            slot["unknown"] += 1
    return fleet


def record_day(day, mail_received_at=None):
    """Write today's availability per type, once. Returns rows written (0 when
    the mail is not fresh or the day is already recorded). Commits.
    `available` counts only machines the mail says are WORKING — an unknown
    machine is not counted as available."""
    fleet = fleet_now()
    if not fleet or next(iter(fleet.values()))["down"] is None:
        return 0
    have = {r.equipment_type for r in FleetAvailabilityDay.query.filter_by(day=day).all()}
    written = 0
    for kind, slot in sorted(fleet.items()):
        if kind in have:
            continue
        db.session.add(FleetAvailabilityDay(
            day=day, equipment_type=kind, total=slot["total"],
            available=slot["total"] - slot["down"] - slot["unknown"],
            mail_received_at=mail_received_at))
        written += 1
    db.session.commit()
    return written


def rules():
    return {r.equipment_type: r for r in PlanAgentFleetRule.query.all()}


def set_rule(kind, min_available, importance_rank, source, note=None, user_id=None):
    """Create or change one type's rule. Raises ValueError with a plain reason.
    An AI proposal never replaces a person's row. Does not commit."""
    if source not in ("ai", "human"):
        raise ValueError("source must be ai or human")
    fleet = fleet_now()
    if kind not in fleet:
        raise ValueError(f"there is no machine type {kind}")
    total = fleet[kind]["total"]
    if min_available is not None:
        if (
            not isinstance(min_available, int)
            or isinstance(min_available, bool)
            or not 0 <= min_available <= total
        ):
            raise ValueError(
                f"minimum for {kind} must be a whole number from 0 to {total}"
            )
    if importance_rank is not None:
        if (
            not isinstance(importance_rank, int)
            or isinstance(importance_rank, bool)
            or not 1 <= importance_rank <= MAX_RANK
        ):
            raise ValueError(f"importance must be a whole number from 1 to {MAX_RANK}")
    row = PlanAgentFleetRule.query.filter_by(equipment_type=kind).first()
    if row is not None and row.source == "human" and source == "ai":
        raise ValueError(f"a person set the rule for {kind}; the AI may not change it")
    if row is None:
        row = PlanAgentFleetRule(equipment_type=kind)
        db.session.add(row)
    row.min_available = min_available
    row.importance_rank = importance_rank
    row.source = source
    row.note = (note or "").strip()[:500] or None
    row.updated_by_id = user_id
    row.updated_at = datetime.utcnow()
    db.session.flush()
    return row


def week_risks(plan):
    """[{date, type, minimum, total, down, planned, left}] where a day would
    leave fewer than the minimum of a type working. Read-only."""
    fleet = fleet_now()
    known = rules()
    down_now = down_keys() or set()
    risks = []
    for day in sorted(plan.days, key=lambda d: d.date):
        stopped = {}
        for job in day.jobs:
            machine = job.equipment
            if (
                job.job_type == "inspection"
                or machine is None
                or not machine.equipment_type
            ):
                continue
            if _key(machine.name) in down_now:
                continue  # already counted as down: its repair stops nothing more
            stopped.setdefault(machine.equipment_type, set()).add(machine.id)
        for kind, machines in stopped.items():
            rule = known.get(kind)
            if rule is None or rule.min_available is None or kind not in fleet:
                continue
            down = (fleet[kind]["down"] or 0) + (fleet[kind].get("unknown") or 0)
            left = fleet[kind]["total"] - down - len(machines)
            if left < rule.min_available:
                risks.append(
                    {
                        "date": day.date.isoformat(),
                        "type": kind,
                        "minimum": rule.min_available,
                        "total": fleet[kind]["total"],
                        "down": down,
                        "planned": len(machines),
                        "left": left,
                    }
                )
    return risks
