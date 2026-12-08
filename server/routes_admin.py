import os
import requests
from flask import Blueprint, current_app, request, jsonify, render_template

admin_bp = Blueprint("admin_bp", __name__, template_folder="templates", static_folder="static")

# Serve an unlinked admin page (not referenced from index)
@admin_bp.route("/admin", methods=["GET"])
def admin_page():
    return render_template("admin.html")

# Protected action: trigger the host's next-round behavior
@admin_bp.route("/admin/next_round", methods=["POST"])
def admin_next_round():
    """
    No auth. Forwards the request to /host/next_round with force=True so the
    round will advance even if some expected players haven't submitted.
    """
    try:
        host_next_url = request.host_url.rstrip("/") + "/host/next_round"

        # Forward with force flag so host endpoint does not return the 'missing' response
        r = requests.post(host_next_url, json={"force": True}, timeout=5)

        content_type = r.headers.get("Content-Type", "")
        if "application/json" in content_type:
            return jsonify(r.json()), r.status_code
        else:
            return r.text, r.status_code
    except Exception as exc:
        current_app.logger.exception("Admin next_round forward failed")
        return jsonify({"error": str(exc)}), 500