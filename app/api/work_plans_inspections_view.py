"""
Work plan inspections view: day / week inspections and the day's inspected
machines (the inspection bar on the board).

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
"""

from flask import request, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy.orm import joinedload
from app.extensions import db
from app.models import InspectionAssignment
from app.api.work_plans import bp, logger


# ==================== DAY INSPECTIONS (Read-Only Visibility) ====================

@bp.route('/day-inspections', methods=['GET'])
@jwt_required()
def get_day_inspections():
    """
    Get inspection assignments for a given date, grouped by berth.
    Used for read-only visibility in the work plan.
    """
    from app.models.inspection_assignment import InspectionAssignment
    from app.models.inspection_list import InspectionList
    from datetime import date as date_type

    date_str = request.args.get('date')
    berth_filter = request.args.get('berth')  # optional: 'east' or 'west'

    if not date_str:
        return jsonify({'status': 'error', 'message': 'date parameter required'}), 400

    try:
        target_date = date_type.fromisoformat(date_str)
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Invalid date format (use YYYY-MM-DD)'}), 400

    # Query inspection assignments for the target date (eager-load relationships to avoid N+1)
    query = db.session.query(InspectionAssignment).join(
        InspectionList, InspectionAssignment.inspection_list_id == InspectionList.id
    ).options(
        joinedload(InspectionAssignment.equipment),
        joinedload(InspectionAssignment.mechanical_inspector),
        joinedload(InspectionAssignment.electrical_inspector),
        joinedload(InspectionAssignment.engineer),
    ).filter(InspectionList.target_date == target_date)

    assignments = query.all()

    result = {'east': {'count': 0, 'assignments': []}, 'west': {'count': 0, 'assignments': []}}

    for a in assignments:
        try:
            # Determine berth from equipment or assignment
            eq = a.equipment
            berth = getattr(a, 'berth', None) or getattr(eq, 'berth', None) or 'east'
            if isinstance(berth, str):
                berth = berth.lower()
            if berth not in ('east', 'west'):
                berth = 'east'

            if berth_filter and berth != berth_filter:
                continue

            # Get inspector/engineer names via relationships
            mech_name = a.mechanical_inspector.full_name if a.mechanical_inspector else None
            elec_name = a.electrical_inspector.full_name if a.electrical_inspector else None
            eng_name = a.engineer.full_name if a.engineer else None

            entry = {
                'equipment_name': eq.name if eq else 'Unknown',
                'equipment_serial': eq.serial_number if eq else None,
                'equipment_type': getattr(eq, 'equipment_type', None) or getattr(eq, 'equipment_type_2', None) or '',
                'status': a.status or 'unassigned',
                'mechanical_inspector': mech_name,
                'electrical_inspector': elec_name,
                'engineer': eng_name,
                'shift': getattr(a, 'shift', 'day') or 'day',
            }

            result[berth]['assignments'].append(entry)
            result[berth]['count'] += 1
        except Exception as e:
            logger.error(f"Error processing inspection assignment {a.id}: {e}")
            continue

    return jsonify({'status': 'success', 'data': result}), 200


def _inspection_berth(assignment):
    """Resolve an assignment's berth, defaulting to east."""
    eq = assignment.equipment
    berth = getattr(assignment, 'berth', None) or getattr(eq, 'berth', None) or 'east'
    if isinstance(berth, str):
        berth = berth.lower()
    return berth if berth in ('east', 'west') else 'east'


def _inspection_entry(assignment):
    """One row of the inspection summary. Shared by the day and week endpoints
    so the two can never drift apart."""
    eq = assignment.equipment
    return {
        'equipment_name': eq.name if eq else 'Unknown',
        'equipment_serial': eq.serial_number if eq else None,
        'equipment_type': getattr(eq, 'equipment_type', None) or getattr(eq, 'equipment_type_2', None) or '',
        'status': assignment.status or 'unassigned',
        'mechanical_inspector': assignment.mechanical_inspector.full_name if assignment.mechanical_inspector else None,
        'electrical_inspector': assignment.electrical_inspector.full_name if assignment.electrical_inspector else None,
        'engineer': assignment.engineer.full_name if assignment.engineer else None,
        'shift': getattr(assignment, 'shift', 'day') or 'day',
    }


@bp.route('/week-inspections', methods=['GET'])
@jwt_required()
def get_week_inspections():
    """Inspection assignments for a DATE RANGE, grouped by date then berth.

    The web planner renders one summary bar per day column, which previously
    meant seven separate /day-inspections requests per page load — measured, and
    the single biggest source of latency on that screen from a distant region.
    This returns the whole range in one request.

    /day-inspections is deliberately left untouched: the mobile app (including
    builds already installed on phones) still uses it.

    Query params:
        - start: YYYY-MM-DD (required)
        - end:   YYYY-MM-DD (required)
        - berth: optional 'east' or 'west'

    Response data shape:
        {"2026-08-09": {"east": {"count": n, "assignments": [...]},
                        "west": {"count": n, "assignments": [...]}}, ...}
    """
    from app.models.inspection_assignment import InspectionAssignment
    from app.models.inspection_list import InspectionList
    from datetime import date as date_type, timedelta as _timedelta

    start_str = request.args.get('start')
    end_str = request.args.get('end')
    berth_filter = request.args.get('berth')

    if not start_str or not end_str:
        return jsonify({'status': 'error', 'message': 'start and end parameters required'}), 400

    try:
        start_date = date_type.fromisoformat(start_str)
        end_date = date_type.fromisoformat(end_str)
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Invalid date format (use YYYY-MM-DD)'}), 400

    if end_date < start_date:
        return jsonify({'status': 'error', 'message': 'end must not be before start'}), 400
    if (end_date - start_date).days > 31:
        return jsonify({'status': 'error', 'message': 'Range too large (max 31 days)'}), 400

    assignments = db.session.query(InspectionAssignment).join(
        InspectionList, InspectionAssignment.inspection_list_id == InspectionList.id
    ).options(
        joinedload(InspectionAssignment.equipment),
        joinedload(InspectionAssignment.mechanical_inspector),
        joinedload(InspectionAssignment.electrical_inspector),
        joinedload(InspectionAssignment.engineer),
        joinedload(InspectionAssignment.inspection_list),
    ).filter(
        InspectionList.target_date >= start_date,
        InspectionList.target_date <= end_date,
    ).all()

    # Pre-seed every date in the range so the client gets a predictable shape
    result = {}
    cursor = start_date
    while cursor <= end_date:
        result[cursor.isoformat()] = {
            'east': {'count': 0, 'assignments': []},
            'west': {'count': 0, 'assignments': []},
        }
        cursor += _timedelta(days=1)

    for a in assignments:
        try:
            berth = _inspection_berth(a)
            if berth_filter and berth != berth_filter:
                continue
            day_key = a.inspection_list.target_date.isoformat()
            if day_key not in result:
                continue
            result[day_key][berth]['assignments'].append(_inspection_entry(a))
            result[day_key][berth]['count'] += 1
        except Exception as e:
            logger.error(f"Error processing inspection assignment {a.id}: {e}")
            continue

    return jsonify({'status': 'success', 'data': result}), 200


@bp.route('/day-inspection-equipment', methods=['GET'])
@jwt_required()
def get_day_inspection_equipment():
    """
    Returns list of equipment_ids that have inspections on a given date.
    Used for the inspection badge on PM/defect job cards.
    """
    from app.models.inspection_assignment import InspectionAssignment
    from app.models.inspection_list import InspectionList
    from datetime import date as date_type

    date_str = request.args.get('date')
    if not date_str:
        return jsonify({'status': 'error', 'message': 'date parameter required'}), 400

    try:
        target_date = date_type.fromisoformat(date_str)
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Invalid date format'}), 400

    equipment_ids = db.session.query(InspectionAssignment.equipment_id).join(
        InspectionList, InspectionAssignment.inspection_list_id == InspectionList.id
    ).filter(
        InspectionList.target_date == target_date,
        InspectionAssignment.equipment_id.isnot(None)
    ).distinct().all()

    return jsonify({'status': 'success', 'data': [eid for (eid,) in equipment_ids]}), 200


# ==================== NEW DEFECTS FROM INSPECTIONS (Ali, 2026-12-04 — Inspections C) ====================

@bp.route('/inspection-defects/new', methods=['GET'])
@jwt_required()
def new_inspection_defects():
    """Defects that inspections found since yesterday (yard time) and that are
    still open — so findings get planned fast. Planners only. Read-only."""
    from datetime import datetime, time, timedelta
    from app.models import Defect
    from app.api.work_plans import engineer_or_admin_required
    from app.utils.decorators import planning_today
    engineer_or_admin_required()
    # Yard midnight of yesterday, as UTC (Baghdad is UTC+3; created_at is UTC).
    since_local = datetime.combine(planning_today() - timedelta(days=1), time.min)
    since_utc = since_local - timedelta(hours=3)
    rows = (Defect.query
            .filter(Defect.inspection_id.isnot(None),
                    Defect.created_at >= since_utc,
                    Defect.status.in_(['open', 'in_progress']))
            .order_by(Defect.created_at.desc()).all())
    sev = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    rows.sort(key=lambda d: sev.get(d.severity, 9))
    data = [{
        'id': d.id,
        'equipment_name': (d.inspection.equipment.name
                           if d.inspection and d.inspection.equipment else None),
        'description': (d.description or '')[:160],
        'severity': d.severity,
        'created_at': d.created_at.isoformat() + 'Z' if d.created_at else None,
    } for d in rows]
    return jsonify({'status': 'success', 'since': since_local.date().isoformat(), 'data': data}), 200
