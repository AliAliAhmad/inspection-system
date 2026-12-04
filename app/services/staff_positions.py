"""Each man's post, its level, and his start date (Ali, 2026-12-04).

"It should put the lead based on the employee post or position" and "a rule
failing plan is to go based on the seniority position". The lead is still the
Worker Assignment Rule's named lead (or successor) when one is free; only when
none is, the crew member with the highest post leads, and between equal posts
the one longest in the company.

Source: the courier's `Engineering 2026_v1.xlsm`, sheet **Policy** (one row per
man: SAP ID, Position, Starting Date) — the same workbook the roster is already
imported from after every delivery. Ali allowed reading it (2026-12-04).

THE LADDER (Ali: "ladder ok"), 1 = highest:
  1 Workshop Superintendent
  2 supervisors (Maintenance, Mechanical Technician, Power/A/C, Crane)
  3 foremen (Foreman, Mechanical, Electrical, Welding, AC)
  4 technicians and welders
  5 juniors, assistants, tire man
A post not on the ladder (engineers, planners, store, fuel) gets NO level: those
men are supervisors (👁) or not crew, and never win the lead by post.
"""

import io
import logging
import re
from datetime import date, datetime

logger = logging.getLogger(__name__)

POLICY_SHEET = "Policy"

_LADDER = {
    1: ("workshop superintendent",),
    2: (
        "maintenance supervisor",
        "mechanical technician supervisor",
        "power/a/c supervisor",
        "crane supervisor",
    ),
    3: (
        "foreman",
        "mechanical foreman",
        "electrical foreman",
        "welding foreman",
        "ac foreman",
    ),
    4: (
        "mechanical technician",
        "electrical technician",
        "power electrical technician",
        "a/c technician",
        "air-conditioner & electrician technician",
        "welder",
    ),
    5: (
        "junior mechanical technician",
        "junior electrical technician",
        "junior welder",
        "maintenance assistant-ac",
        "tire man",
    ),
}
_LEVEL_BY_POST = {post: level for level, posts in _LADDER.items() for post in posts}

# The file's own spellings, folded onto the ladder's names.
_SPELLING = {
    "maintenace supervisor": "maintenance supervisor",
    "air-condcianitioner & electrician techni": "air-conditioner & electrician technician",
}


def normalise_post(text):
    """Lower-case, single spaces, known misspellings folded. '' for nothing."""
    if text is None:
        return ""
    post = re.sub(r"\s+", " ", str(text)).strip().lower()
    return _SPELLING.get(post, post)


def level_for(post):
    """1 (highest) .. 5, or None for a post that is not crew."""
    return _LEVEL_BY_POST.get(normalise_post(post))


def lead_rank(user):
    """Sort key: highest post first, then longest in the company. None = no claim."""
    level = getattr(user, "position_level", None)
    if not level:
        return None
    start = getattr(user, "service_start_date", None) or date.max
    return (level, start)


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y"):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
    return None


def read_policy(workbook_bytes):
    """{sap_id: (post, start_date)} from the Policy sheet. Empty if absent."""
    import openpyxl

    from app.services.roster_import import _sap_id

    wb = openpyxl.load_workbook(
        io.BytesIO(workbook_bytes), read_only=True, data_only=True
    )
    if POLICY_SHEET not in wb.sheetnames:
        return {}
    rows = wb[POLICY_SHEET].iter_rows(values_only=True)
    head = None
    for _ in range(15):
        line = next(rows, None)
        if line is None:
            return {}
        names = [str(c).strip().lower() if c is not None else "" for c in line]
        if "sap id" in names and "position" in names:
            head = names
            break
    if head is None:
        return {}
    i_sap, i_post = head.index("sap id"), head.index("position")
    i_start = head.index("starting date") if "starting date" in head else None
    out = {}
    for line in rows:
        if not line or i_sap >= len(line):
            continue
        sap = _sap_id(line[i_sap])
        post = line[i_post] if i_post < len(line) else None
        if not sap or not post:
            continue
        start = (
            _as_date(line[i_start])
            if i_start is not None and i_start < len(line)
            else None
        )
        out[sap] = (re.sub(r"\s+", " ", str(post)).strip(), start)
    return out


def apply_positions(workbook_bytes):
    """Write post / level / start date onto users by SAP ID. Does NOT commit."""
    from app.models import User
    from app.services.roster_import import _sap_id

    policy = read_policy(workbook_bytes)
    report = {"rows": len(policy), "matched": 0, "changed": 0, "unknown_posts": {}}
    if not policy or not hasattr(User, "position_level"):
        return report
    for user in User.query.filter(User.sap_id.isnot(None)).all():
        found = policy.get(_sap_id(user.sap_id))
        if not found:
            continue
        report["matched"] += 1
        post, start = found
        level = level_for(post)
        if level is None:
            report["unknown_posts"][post] = report["unknown_posts"].get(post, 0) + 1
        new = (post, level, start or user.service_start_date)
        if (user.position, user.position_level, user.service_start_date) != new:
            user.position, user.position_level, user.service_start_date = new
            report["changed"] += 1
    return report
