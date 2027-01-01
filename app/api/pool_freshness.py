"""GET /api/pool-freshness — which SAP file the job pool is running on.

Ali, 2026-12-01: when the courier's Backlog.XLSX is newer than IW39, its open
orders are laid over IW39's (app/services/backlog_overlay.py). The board shows a
small grey line saying so, read from the last rebuild's report. Its own file on
purpose (knot 4, option C). Planners only, like the board itself.
"""

from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.exceptions.api_exceptions import ForbiddenError
from app.utils.decorators import get_current_user
from app.utils.roles import PLANNING_ROLES

bp = Blueprint('pool_freshness', __name__)


def freshness_from_report(report):
    """Shape the last rebuild's report for the board. Pure."""
    if not report:
        return {'available': False, 'rebuilt_at': None,
                'iw39_file_at': None, 'backlog': None}
    backlog = report.get('backlog') or None
    iw39_at = (backlog or {}).get('iw39_file_at') or report.get('source_received_at')
    return {
        'available': report.get('status') == 'ok',
        'rebuilt_at': report.get('written_at'),
        'iw39_file_at': iw39_at,
        'backlog': backlog,
    }


ROSTER_ENDS_SOON_DAYS = 7


def roster_freshness(today=None):
    """When the courier's roster file last CHANGED and the last day the imported
    roster covers (Ali, 2027-01-01: "i should have somewhere in the ... team pool
    last update date"). Reads the file's record, never its bytes.

    A file sent again unchanged is answered `already_have` and keeps its old
    received_at, so "the file is old" would warn on a roster that is simply
    unchanged. The warning that matters is the roster running out: fewer than
    ROSTER_ENDS_SOON_DAYS days left from today (Baghdad)."""
    from datetime import timedelta
    from app.utils.decorators import planning_today
    from sqlalchemy import func
    from app.extensions import db
    from app.models.roster import RosterEntry
    from app.models.sap_sync_file import SapSyncFile
    from app.services.roster_import import COURIER_FILENAME_HINT

    record = (SapSyncFile.query
              .filter(SapSyncFile.is_current.is_(True),
                      SapSyncFile.source_filename.ilike(f'%{COURIER_FILENAME_HINT}%'))
              .order_by(SapSyncFile.received_at.desc()).first())
    if record is None:
        return {'available': False, 'received_at': None, 'parsed_at': None,
                'covers_to': None, 'ends_soon': False}
    covers_to = (db.session.query(func.max(RosterEntry.date))
                 .filter(RosterEntry.source == 'import').scalar())
    today = today or planning_today()
    return {
        'available': True,
        'received_at': record.received_at.isoformat() if record.received_at else None,
        'parsed_at': record.parsed_at.isoformat() if record.parsed_at else None,
        'covers_to': covers_to.isoformat() if covers_to else None,
        'ends_soon': covers_to is None
                     or covers_to < today + timedelta(days=ROSTER_ENDS_SOON_DAYS),
    }


@bp.route('', methods=['GET'])
@jwt_required()
def get_pool_freshness():
    user = get_current_user()
    if user is None or user.role not in PLANNING_ROLES:
        raise ForbiddenError('Only engineers and admins can see the pool status')
    from app.services.sap_pool_sync import load_last_report
    data = freshness_from_report(load_last_report())
    data['roster'] = roster_freshness()
    return jsonify({'status': 'success', 'data': data}), 200
