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


@bp.route('', methods=['GET'])
@jwt_required()
def get_pool_freshness():
    user = get_current_user()
    if user is None or user.role not in PLANNING_ROLES:
        raise ForbiddenError('Only engineers and admins can see the pool status')
    from app.services.sap_pool_sync import load_last_report
    return jsonify({'status': 'success',
                    'data': freshness_from_report(load_last_report())}), 200
