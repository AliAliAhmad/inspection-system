"""GET /api/sap-stock — SAP's stock on hand (mb52) for the Materials page.

Ali, 2026-12-10: shown BESIDE the app's own stock, never overwriting it
(app/services/sap_stock.py). Read-only. Open to any signed-in user, the same as
GET /api/materials, which this sits beside.
"""

from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.services.sap_stock import current_stock

bp = Blueprint("sap_stock", __name__)


@bp.route("", methods=["GET"])
@jwt_required()
def get_sap_stock():
    return jsonify({"status": "success", "data": current_stock()}), 200
