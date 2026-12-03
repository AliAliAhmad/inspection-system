"""
Work plan job pool: SAP import, clear pool, available jobs, and the two
template downloads.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
`pool_orders_query` stays in work_plans.py (the generator and others use it).
"""

from datetime import datetime
from io import BytesIO
from flask import request, jsonify, Response
from flask_jwt_extended import jwt_required
from sqlalchemy.orm import joinedload
from app.extensions import db
from app.models import (Defect, Equipment, MaintenanceCycle, SAPWorkOrder, WorkPlan,
                        WorkPlanDay, WorkPlanJob)
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.utils.decorators import (get_current_user, get_language,
                                  admin_required as admin_decorator)
from app.api.work_plans import bp, engineer_or_admin_required, logger, pool_orders_query


@bp.route('/clear-pool/<week_start_str>', methods=['POST'])
@jwt_required()
@admin_decorator()
def clear_sap_pool(week_start_str):
    """Remove SAP orders that were imported into THIS week. Admin only, destructive.

    Deliberately does NOT empty the shared pool. Since the pool became one global
    box, "clear" would otherwise mean deleting every outstanding order in the
    yard from one week's screen — and the robot would refill it within ten
    minutes anyway, so the destruction would be both total and pointless.

    What it still does: remove orders stamped with this plan, i.e. legacy
    per-week imports and anything currently scheduled into this week. The
    response says plainly how many were removed and how many remain in the box.
    """
    try:
        week_date = datetime.strptime(week_start_str, '%Y-%m-%d').date()
        plan = WorkPlan.query.filter_by(week_start=week_date).first()
        if not plan:
            return jsonify({'status': 'no_plan'}), 404

        deleted = SAPWorkOrder.query.filter_by(work_plan_id=plan.id).delete()
        remaining = SAPWorkOrder.query.filter(
            SAPWorkOrder.work_plan_id.is_(None),
            SAPWorkOrder.status == 'pending',
        ).count()
        db.session.commit()

        return jsonify({
            'status': 'ok',
            'deleted': deleted,
            'remaining_in_pool': remaining,
            'message': (f'Removed {deleted} order(s) belonging to this week. '
                        f'{remaining} order(s) remain in the shared pool — those are '
                        f'outstanding work for the whole yard and are managed by the '
                        f'SAP sync, not by this button.'),
        }), 200

    except Exception as e:
        db.session.rollback()
        logger.error(f'Clear SAP pool error: {e}')
        return jsonify({
            'status': 'error',
            'message': 'Internal server error'
        }), 500


# ==================== SAP IMPORT ====================

@bp.route('/import-sap', methods=['POST'])
@jwt_required()
def import_sap_orders():
    """
    Import SAP work orders from Excel file.

    Expected columns:
        - order_number: SAP order number (required)
        - type: PRM (Preventive Maintenance), COM (Corrective Maintenance), INS (Inspection) (required)
        - equipment_code: Equipment serial number (required)
        - date: Target date YYYY-MM-DD (required)
        - estimated_hours: Estimated hours (required)
        - description: Job description (optional)
        - cycle_value: Cycle value e.g. 250, 500 (optional, for PM)
        - cycle_unit: 'hours' or 'days/weeks/months' (optional)
        - maintenance_base: running_hours, calendar, condition (optional)
        - priority: low, normal, high, urgent (optional)
        - overdue_value: Hours or days overdue (optional)
        - overdue_unit: 'hours' or 'days' (optional)
        - planned_date: Original planned date (optional)
        - note: Additional notes (optional)

    Request params:
        - plan_id: Work plan ID to import into
    """
    user = engineer_or_admin_required()

    plan_id = request.args.get('plan_id')
    if not plan_id:
        raise ValidationError("plan_id is required")

    plan = db.session.get(WorkPlan, int(plan_id))
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot import into a published work plan")

    if 'file' not in request.files:
        raise ValidationError("No file uploaded")

    file = request.files['file']
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise ValidationError("File must be Excel format (.xlsx or .xls)")

    try:
        import pandas as pd
        df = pd.read_excel(BytesIO(file.read()))
        # Normalize column names
        df.columns = [str(c).strip().lower().replace(' ', '_') for c in df.columns]
    except Exception as e:
        raise ValidationError(f"Failed to read Excel file: {str(e)}")

    required_columns = ['order_number', 'type', 'equipment_code', 'date', 'estimated_hours']
    # Also accept equipment_serial as alternative to equipment_code
    if 'equipment_serial' in df.columns and 'equipment_code' not in df.columns:
        df['equipment_code'] = df['equipment_serial']

    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        raise ValidationError(f"Missing required columns: {', '.join(missing)}")

    created = 0
    skipped = 0
    errors = []

    for idx, row in df.iterrows():
        try:
            order_number = str(row['order_number']).strip()
            job_type_raw = str(row['type']).strip().upper()
            equipment_code = str(row['equipment_code']).strip()
            date_str = str(row['date']).strip()

            # Parse estimated_hours (optional now, default to 4)
            try:
                estimated_hours = float(row['estimated_hours']) if pd.notna(row.get('estimated_hours')) else 4.0
            except:
                estimated_hours = 4.0

            # Map SAP type to our job type
            if job_type_raw in ['PRM', 'PM', 'PM01', 'PM02', 'PM03']:
                job_type = 'pm'
            elif job_type_raw in ['COM', 'CM', 'CM01', 'CM02']:
                job_type = 'defect'
            elif job_type_raw in ['INS', 'INSP']:
                job_type = 'inspection'
            else:
                job_type = 'pm'  # Default unknown to PM

            # Parse date
            try:
                if hasattr(row['date'], 'date'):
                    required_date = row['date'].date()
                else:
                    required_date = datetime.strptime(date_str[:10], '%Y-%m-%d').date()
            except:
                errors.append(f"Row {idx + 2}: Invalid date format")
                continue

            # Find equipment
            equipment = Equipment.query.filter(
                db.or_(
                    Equipment.serial_number == equipment_code,
                    Equipment.name == equipment_code
                )
            ).first()
            if not equipment:
                errors.append(f"Row {idx + 2}: Equipment '{equipment_code}' not found")
                continue

            # Check if order already exists in staging
            existing = SAPWorkOrder.query.filter_by(
                work_plan_id=plan.id,
                order_number=order_number
            ).first()
            if existing:
                skipped += 1
                continue

            # Parse optional fields
            priority = str(row.get('priority', 'normal')).lower() if pd.notna(row.get('priority')) else 'normal'
            if priority not in ['low', 'normal', 'high', 'urgent']:
                priority = 'normal'

            description = str(row.get('description', '')).strip() if pd.notna(row.get('description')) else None
            notes = str(row.get('note', '')).strip() if pd.notna(row.get('note')) else None
            if not notes:
                notes = str(row.get('notes', '')).strip() if pd.notna(row.get('notes')) else None
            maintenance_base = str(row.get('maintenance_base', '')).strip() if pd.notna(row.get('maintenance_base')) else None

            # Parse work_center: ELEC, MECH, or ELME (both)
            work_center = None
            if pd.notna(row.get('work_center')):
                wc_raw = str(row['work_center']).strip().upper()
                if wc_raw in ('ELEC', 'MECH', 'ELME'):
                    work_center = wc_raw
                elif wc_raw in ('E', 'ELECTRICAL'):
                    work_center = 'ELEC'
                elif wc_raw in ('M', 'MECHANICAL'):
                    work_center = 'MECH'
                elif wc_raw in ('B', 'BOTH', 'EM', 'ME'):
                    work_center = 'ELME'

            # Parse cycle info
            cycle_id = None
            if job_type == 'pm' and pd.notna(row.get('cycle_value')):
                try:
                    cycle_value = int(float(row['cycle_value']))
                    cycle_unit = str(row.get('cycle_unit', '')).lower().strip() if pd.notna(row.get('cycle_unit')) else None
                    if cycle_unit in ['hours', 'h', 'hour']:
                        cycle = MaintenanceCycle.query.filter_by(cycle_type='running_hours', hours_value=cycle_value, is_active=True).first()
                    else:
                        cycle = MaintenanceCycle.query.filter_by(cycle_type='running_hours', hours_value=cycle_value, is_active=True).first()
                    if cycle:
                        cycle_id = cycle.id
                except:
                    pass

            # Parse overdue info
            overdue_value = None
            overdue_unit = None
            if pd.notna(row.get('overdue_value')):
                try:
                    overdue_value = float(row['overdue_value'])
                    overdue_unit = str(row.get('overdue_unit', 'hours')).lower().strip() if pd.notna(row.get('overdue_unit')) else 'hours'
                except:
                    pass

            # Parse planned_date
            planned_date = None
            if pd.notna(row.get('planned_date')):
                try:
                    if hasattr(row['planned_date'], 'date'):
                        planned_date = row['planned_date'].date()
                    else:
                        planned_date = datetime.strptime(str(row['planned_date'])[:10], '%Y-%m-%d').date()
                except:
                    pass

            # Create SAP work order in staging (pool)
            sap_order = SAPWorkOrder(
                work_plan_id=plan.id,
                order_number=order_number,
                order_type=job_type_raw,
                job_type=job_type,
                equipment_id=equipment.id,
                description=description,
                estimated_hours=estimated_hours,
                priority=priority,
                berth=equipment.berth,
                cycle_id=cycle_id,
                maintenance_base=maintenance_base,
                required_date=required_date,
                planned_date=planned_date,
                overdue_value=overdue_value,
                overdue_unit=overdue_unit,
                notes=notes,
                work_center=work_center,
                status='pending'
            )

            db.session.add(sap_order)
            created += 1

        except Exception as e:
            errors.append(f"Row {idx + 2}: {str(e)}")

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Import complete. Added {created} orders to pool.',
        'created': created,
        'skipped': skipped,
        'errors': errors
    }), 200


# ==================== AVAILABLE JOBS ====================

@bp.route('/available-jobs', methods=['GET'])
@jwt_required()
def get_available_jobs():
    """
    Get available jobs that can be added to a work plan.
    Returns SAP orders (from pool), open defects, and PM-due equipment.

    Query params:
        - berth: Filter by berth (east, west)
        - job_type: Filter by type (pm, defect, inspection, sap)
        - plan_id: Required for SAP orders - get orders for specific plan
    """
    user = get_current_user()
    language = get_language(user)

    berth = request.args.get('berth')
    job_type = request.args.get('job_type')
    plan_id = request.args.get('plan_id')

    result = {
        'pm_jobs': [],
        'defect_jobs': [],
        'inspection_jobs': [],
        'sap_orders': []
    }

    # Get pending SAP orders from pool (most important - show first)
    #
    # plan_id is OPTIONAL. It used to be required, from when every week owned
    # its own pool and there was nothing to show without one. The pool is now a
    # single global box that exists whether or not a week has been created, so
    # gating on plan_id left the planner showing an empty pool while the box
    # held 202 jobs — and the only way to see them was to create a plan first.
    #
    # With a plan_id the answer is additionally narrowed to that week: orders
    # already placed on one of its days drop out, so the pool shows what is
    # still available to drag rather than what is already placed.
    if not job_type or job_type in ['sap', 'pm', 'defect']:
        sap_query = pool_orders_query(int(plan_id) if plan_id else None)
        if berth and berth != 'both':
            sap_query = sap_query.filter(
                db.or_(SAPWorkOrder.berth == berth, SAPWorkOrder.berth == 'both', SAPWorkOrder.berth == None)
            )
        if plan_id:
            # Defensive: also exclude any SAP order whose order_number is already
            # used by a WorkPlanJob in this plan (in case the status field drifted out of sync)
            scheduled_order_numbers = db.session.query(WorkPlanJob.sap_order_number).join(
                WorkPlanDay, WorkPlanJob.work_plan_day_id == WorkPlanDay.id
            ).filter(
                WorkPlanDay.work_plan_id == int(plan_id),
                WorkPlanJob.sap_order_number.isnot(None),
            ).subquery()
            sap_query = sap_query.filter(~SAPWorkOrder.order_number.in_(scheduled_order_numbers))
        # to_dict() reads self.equipment and self.cycle, both lazy — so without
        # this the pool costs one round trip PER DISTINCT MACHINE, plus one per
        # cycle, on top of the query itself. Measured at 30 extra queries for a
        # 106-order pool across 30 machines; production carries 87 machines and
        # inspection-db is on the free plan, where every round trip is dear.
        # That is why the pool took seconds to appear.
        sap_orders = (sap_query
                      .options(joinedload(SAPWorkOrder.equipment),
                               joinedload(SAPWorkOrder.cycle))
                      .order_by(SAPWorkOrder.required_date, SAPWorkOrder.order_number)
                      .all())
        result['sap_orders'] = [o.to_dict(language) for o in sap_orders]

    # Get equipment for PM jobs (all running equipment) - only if no SAP orders or explicitly requested
    if (not job_type or job_type == 'pm') and not result['sap_orders']:
        eq_query = Equipment.query.filter(
            Equipment.status == 'active',
            Equipment.is_scrapped == False
        )
        if berth and berth != 'both':
            eq_query = eq_query.filter(
                db.or_(Equipment.berth == berth, Equipment.berth == 'both')
            )
        equipment_list = eq_query.order_by(Equipment.serial_number).all()

        # One grouped query, not a .count() inside the comprehension. That ran
        # once PER MACHINE — 87 round trips on the free-plan database to build a
        # single screen. It only escaped notice because this branch is skipped
        # whenever the SAP pool is non-empty, which it normally is; the moment
        # the pool empties, the fallback screen became the slowest one.
        from app.models.inspection import Inspection as _Insp
        equipment_ids = [eq.id for eq in equipment_list]
        defect_counts = dict(
            db.session.query(_Insp.equipment_id, db.func.count(Defect.id))
            .join(Defect, Defect.inspection_id == _Insp.id)
            .filter(Defect.status.in_(['open', 'in_progress']),
                    _Insp.equipment_id.in_(equipment_ids))
            .group_by(_Insp.equipment_id).all()
        ) if equipment_ids else {}

        result['pm_jobs'] = [{
            'equipment': eq.to_dict(),
            'job_type': 'pm',
            'related_defects_count': defect_counts.get(eq.id, 0),
        } for eq in equipment_list]

    # Get open defects — ONLY defects from inspections (not field reports or safety reports)
    if not job_type or job_type == 'defect':
        from app.models.inspection import Inspection
        defect_query = Defect.query.filter(
            Defect.status.in_(['open', 'in_progress']),
            Defect.inspection_id.isnot(None),
        )

        # Exclude defects already assigned directly to a specialist (single home
        # per defect — these are handled in "My Jobs", not the work plan).
        from app.models.specialist_job import SpecialistJob as _SpecJob
        specialist_owned_subq = db.session.query(_SpecJob.defect_id).filter(
            _SpecJob.status.in_(['assigned', 'in_progress', 'paused', 'incomplete']),
            _SpecJob.defect_id.isnot(None),
        ).scalar_subquery()
        defect_query = defect_query.filter(~Defect.id.in_(specialist_owned_subq))

        # Exclude defects already scheduled in the current work plan
        if plan_id:
            # Direct match: defect_id explicitly set on a job
            already_in_plan_by_id = db.session.query(WorkPlanJob.defect_id).join(WorkPlanDay).filter(
                WorkPlanDay.work_plan_id == int(plan_id),
                WorkPlanJob.defect_id.isnot(None)
            ).subquery()
            defect_query = defect_query.filter(~Defect.id.in_(already_in_plan_by_id))

            # Bundle exclusion: also exclude defects on equipment that already has
            # ANY job in the plan (the auto-planner bundles same-equipment work
            # under a single PM job — the defect doesn't get its own row but
            # it IS being handled by that team).
            from sqlalchemy import or_ as _or
            scheduled_equipment_ids = db.session.query(WorkPlanJob.equipment_id).join(WorkPlanDay).filter(
                WorkPlanDay.work_plan_id == int(plan_id),
                WorkPlanJob.equipment_id.isnot(None),
            ).subquery()
            # A defect's equipment can come via inspection.equipment_id OR equipment_id_direct
            defect_query = defect_query.outerjoin(Defect.inspection).filter(
                ~_or(
                    Defect.equipment_id_direct.in_(scheduled_equipment_ids),
                    Inspection.equipment_id.in_(scheduled_equipment_ids),
                )
            )

        # The berth picked on the board. SAP orders were filtered by it and
        # defects were not, so the Defects tab showed both berths' defects
        # whichever was chosen (2026-09-24 audit). A defect belongs to the berth
        # of the machine it was found on; a machine at 'both' or with no berth
        # shows on either side — the same rule the SAP orders use above.
        if berth and berth != 'both':
            berth_inspection_ids = db.session.query(Inspection.id).join(
                Equipment, Inspection.equipment_id == Equipment.id
            ).filter(db.or_(Equipment.berth == berth, Equipment.berth == 'both',
                            Equipment.berth == None))  # noqa: E711
            defect_query = defect_query.filter(Defect.inspection_id.in_(berth_inspection_ids))

        defects = defect_query.order_by(Defect.created_at.desc()).all()
        result['defect_jobs'] = [{
            'defect': d.to_dict(language),
            'job_type': 'defect',
            'equipment': d.inspection.equipment.to_dict() if d.inspection and d.inspection.equipment else None
        } for d in defects]

    # Inspection assignments are NOT shown in the work-plan pool.
    # They have their own assignment system and appear in InspectionSummaryBar.
    # result['inspection_jobs'] stays empty.

    return jsonify({
        'status': 'success',
        **result
    }), 200


# ==================== TEMPLATES ====================

@bp.route('/templates/sap-import', methods=['GET'])
def download_sap_import_template():
    """
    Download Excel template for SAP work order import.
    """
    from flask import Response

    # Create sample data with all columns
    sample_data = {
        'order_number': ['SAP-2026-001', 'SAP-2026-002', 'SAP-2026-003'],
        'type': ['PRM', 'COM', 'INS'],
        'equipment_code': ['PUMP-001', 'CRANE-002', 'GEN-003'],
        'work_center': ['ELME', 'ELEC', 'MECH'],
        'date': ['2026-02-10', '2026-02-11', '2026-02-12'],
        'estimated_hours': [4, 6, 2],
        'description': ['Monthly pump maintenance', 'AC system service', 'Generator inspection'],
        'priority': ['normal', 'high', 'normal'],
        'berth': ['east', 'west', 'both'],
        'cycle_value': [250, '', ''],
        'cycle_unit': ['hours', '', ''],
        'maintenance_base': ['running_hours', 'calendar', ''],
        'overdue_value': [50, 10, ''],
        'overdue_unit': ['hours', 'days', ''],
        'planned_date': ['2026-02-05', '2026-02-08', ''],
        'note': ['Check bearings', 'Urgent - safety issue', ''],
    }

    import pandas as pd
    df = pd.DataFrame(sample_data)

    # Create Excel file in memory
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Work Orders', index=False)

        # Add instructions sheet
        instructions = pd.DataFrame({
            'Column': [
                'order_number', 'type', 'equipment_code', 'work_center', 'date', 'estimated_hours',
                'description', 'priority', 'berth', 'cycle_value', 'cycle_unit',
                'maintenance_base', 'overdue_value', 'overdue_unit', 'planned_date', 'note'
            ],
            'Required': [
                'Yes', 'Yes', 'Yes', 'No', 'Yes', 'No',
                'No', 'No', 'No', 'No', 'No',
                'No', 'No', 'No', 'No', 'No'
            ],
            'Description': [
                'SAP order number (unique identifier)',
                'Any SAP order type (e.g., PRM, COM, INS, PM01, PM02, CM01). Stored as-is.',
                'Equipment name or serial number (must exist in system)',
                'Work center: ELEC = electrical only, MECH = mechanical only, ELME = both teams. Defaults to ELME for PM, MECH for defects.',
                'SAP required/due date (YYYY-MM-DD). Jobs outside plan week go to first day.',
                'Estimated hours to complete',
                'Job description/notes',
                'low, normal, high, urgent',
                'east, west, or both',
                'Cycle value (e.g., 250, 500, 1000)',
                'hours, days, weeks, months',
                'running_hours, calendar, or condition',
                'How much the job is overdue',
                'hours or days',
                'Original planned date (YYYY-MM-DD)',
                'Additional notes'
            ]
        })
        instructions.to_excel(writer, sheet_name='Instructions', index=False)

    output.seek(0)

    return Response(
        output.getvalue(),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={
            'Content-Disposition': 'attachment; filename=sap_import_template.xlsx'
        }
    )


@bp.route('/templates/materials', methods=['GET'])
def download_materials_template():
    """
    Download Excel template for materials import.
    """
    from flask import Response

    # Create sample data
    sample_data = {
        'code': ['FLT-001', 'OIL-002', 'BRG-003'],
        'name': ['Oil Filter', 'Hydraulic Oil', 'Bearing 6205'],
        'name_ar': ['فلتر زيت', 'زيت هيدروليكي', 'رمان بلي 6205'],
        'category': ['filter', 'lubricant', 'bearing'],
        'unit': ['pcs', 'liter', 'pcs'],
        'current_stock': [50, 200, 30],
        'min_stock': [15, 50, 10],
    }

    import pandas as pd
    df = pd.DataFrame(sample_data)

    # Create Excel file in memory
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Materials', index=False)

        # Add instructions sheet
        instructions = pd.DataFrame({
            'Column': [
                'code', 'name', 'name_ar', 'category', 'unit', 'current_stock', 'min_stock'
            ],
            'Required': [
                'Yes', 'Yes', 'No', 'Yes', 'Yes', 'No', 'No'
            ],
            'Description': [
                'Unique material code (used to update existing records)',
                'Material name in English',
                'Material name in Arabic',
                'Category (filter, lubricant, bearing, seal, electrical, etc.)',
                'Unit of measure (pcs, liter, meter, kg, etc.)',
                'Current stock quantity (defaults to 0)',
                'Minimum stock level for alerts (defaults to 10)'
            ]
        })
        instructions.to_excel(writer, sheet_name='Instructions', index=False)

    output.seek(0)

    return Response(
        output.getvalue(),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={
            'Content-Disposition': 'attachment; filename=materials_import_template.xlsx'
        }
    )
