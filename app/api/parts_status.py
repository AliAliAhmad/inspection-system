"""GET /api/parts-status — which pool orders wait for parts (Pool A, 2026-12-04).

Read-only view of the nightly `parts_status.json` (app/services/parts_feed.py:
IW49 PR -> ME5K -> ME5A PO -> ME2L still-to-deliver). Its own file (knot 4,
option C). Planners only. Nothing is held or skipped because of it — the board
SHOWS the state; the generator does not act on it yet (parts plan step 4).

`stale` = the oldest of the three SAP files is more than 3 days old: the board
then greys the tag, so nobody plans around old news.
"""
from datetime import datetime

from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.exceptions.api_exceptions import ForbiddenError
from app.services.parts_feed import load_status
from app.utils.decorators import get_current_user
from app.utils.roles import PLANNING_ROLES

bp = Blueprint("parts_status", __name__)

STALE_AFTER_DAYS = 3


def summary(data, now=None):
    now = now or datetime.utcnow()
    files = data.get("files") or {}
    stamps = []
    for value in files.values():
        try:
            stamps.append(datetime.fromisoformat(value))
        except (TypeError, ValueError):
            stamps.append(None)
    oldest = None if (not stamps or None in stamps) else min(stamps)
    # mb51 has its own age: it only adds dates (arrived / given to the job), so an
    # old mb51 must grey THOSE, never today's waiting tag (2026-12-10).
    try:
        mb51_at = datetime.fromisoformat(data["mb51_at"]) if data.get("mb51_at") else None
    except (TypeError, ValueError):
        mb51_at = None
    return {
        "available": bool(data.get("available")),
        "written_at": data.get("written_at"),
        "files": files,
        "oldest_file_at": oldest.isoformat() if oldest else None,
        "stale": oldest is None or (now - oldest).days > STALE_AFTER_DAYS,
        "by_order": {
            order: {
                "status": row.get("status"),
                "parts": [{"pr": p.get("pr"), "po": p.get("po"), "state": p.get("state"),
                           "arrived_on": p.get("arrived_on")}
                          for p in row.get("parts", [])],
            }
            for order, row in (data.get("by_order") or {}).items()
        },
        "issued_by_order": data.get("issued_by_order") or {},
        "mb51_at": mb51_at.isoformat() if mb51_at else None,
        "mb51_stale": mb51_at is None or (now - mb51_at).days > STALE_AFTER_DAYS,
    }


@bp.route("", methods=["GET"])
@jwt_required()
def get_parts_status():
    user = get_current_user()
    if user is None or user.role not in PLANNING_ROLES:
        raise ForbiddenError("Only engineers and admins can see parts status")
    return jsonify({"status": "success", "data": summary(load_status())}), 200
