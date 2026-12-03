"""Machine blocked on dates (Ali, 2026-12-04 — Settings B).

An equipment restriction of type 'blackout' was stored by the settings screen
but read by nothing, so a machine in the workshop or under a vessel still got
work planned on it. Generate now leaves those days out for that machine.

A blackout covers a day when it is active and either permanent or its dates
include the day (an open start or end counts as open-ended).
"""
from app.models import EquipmentRestriction


def blocked_days(equipment_ids, dates):
    """{(equipment_id, date)} for every day a machine is blacked out."""
    equipment_ids = {e for e in equipment_ids if e}
    if not equipment_ids or not dates:
        return set()
    rows = EquipmentRestriction.query.filter(
        EquipmentRestriction.equipment_id.in_(equipment_ids),
        EquipmentRestriction.restriction_type == 'blackout',
        EquipmentRestriction.is_active.is_(True),
    ).all()
    out = set()
    for r in rows:
        for d in dates:
            if r.is_permanent or ((r.start_date is None or r.start_date <= d)
                                  and (r.end_date is None or d <= r.end_date)):
                out.add((r.equipment_id, d))
    return out
