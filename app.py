from flask import Flask, request, jsonify, render_template, Response
from datetime import datetime
from pdf_report import build_diagnostic_pdf
from config import API_KEY, DEFAULT_HISTORY_LIMIT, RECENT_ALERT_LIMIT, BASELINE_SESSION_COUNT
from database import (
    init_db,
    start_session,
    end_session,
    get_session,
    get_latest_session,
    get_recent_sessions,
    insert_telemetry,
    insert_alerts,
    fetch_latest_telemetry,
    fetch_history,
    fetch_all_session_telemetry,
    fetch_recent_alerts,
    fetch_session_alerts_filtered,
    fetch_stats,
    fetch_previous_sessions_for_baseline
)
from detector import detect_alerts
from analytics import (
    build_system_insights,
    build_session_summary,
    compare_to_baseline,
    summary_to_csv_text
)

app = Flask(__name__)


def safe_float(value, field_name):
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid numeric value for '{field_name}'")


def require_api_key(req):
    return req.headers.get("X-API-KEY") == API_KEY


def build_summary_package(session_id):
    session = get_session(session_id)
    if not session:
        return None, None, None

    rows = fetch_all_session_telemetry(session_id)
    alerts = fetch_recent_alerts(1000, session_id)
    summary = build_session_summary(session, rows, alerts)

    if not summary:
        return session, None, None

    prev_sessions = fetch_previous_sessions_for_baseline(session["id"], BASELINE_SESSION_COUNT)
    prev_summaries = []
    for s in prev_sessions:
        s_rows = fetch_all_session_telemetry(s["id"])
        s_alerts = fetch_recent_alerts(1000, s["id"])
        s_summary = build_session_summary(s, s_rows, s_alerts)
        if s_summary:
            prev_summaries.append(s_summary)

    baseline = compare_to_baseline(summary, prev_summaries)
    return session, summary, baseline


@app.route("/")
def dashboard():
    return render_template("dashboard.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "running"}), 200


@app.route("/api/session/start", methods=["POST"])
def api_start_session():
    if not require_api_key(request):
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    source = data.get("source", "unknown")
    mode = data.get("mode", "live")

    session_id = start_session(
        source=source,
        mode=mode,
        started_at=datetime.utcnow().isoformat()
    )

    return jsonify({"status": "ok", "session_id": session_id}), 200


@app.route("/api/session/end", methods=["POST"])
def api_end_session():
    if not require_api_key(request):
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")

    if not session_id:
        return jsonify({"error": "session_id is required"}), 400

    session = get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    end_session(session_id, datetime.utcnow().isoformat())
    return jsonify({"status": "ok"}), 200


@app.route("/api/session/current")
def api_session_current():
    session = get_latest_session()
    if not session:
        return jsonify({"error": "No sessions yet"}), 404
    return jsonify(session), 200


@app.route("/api/sessions")
def api_sessions():
    return jsonify(get_recent_sessions(20)), 200


@app.route("/api/session/<int:session_id>")
def api_session_by_id(session_id):
    session = get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404
    return jsonify(session), 200


@app.route("/api/session/<int:session_id>/history")
def api_session_history(session_id):
    session = get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    rows = fetch_all_session_telemetry(session_id)
    return jsonify(rows), 200


@app.route("/api/session/<int:session_id>/alerts")
def api_session_alerts(session_id):
    session = get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    severity = request.args.get("severity", "all")
    category = request.args.get("category", "all")
    alerts = fetch_session_alerts_filtered(session_id, severity=severity, category=category, limit=300)
    return jsonify(alerts), 200


@app.route("/api/session/<int:session_id>/summary")
def api_session_summary(session_id):
    session, summary, baseline = build_summary_package(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404
    if not summary:
        return jsonify({"error": "No telemetry for this session"}), 404

    return jsonify({
        "summary": summary,
        "baseline": baseline
    }), 200


@app.route("/api/telemetry", methods=["POST"])
def telemetry():
    if not require_api_key(request):
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected JSON object"}), 400

    required_fields = ["session_id", "speed_kph", "rpm", "coolant_c"]
    missing = [field for field in required_fields if field not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), 400

    session = get_session(data["session_id"])
    if not session:
        return jsonify({"error": "Invalid session_id"}), 400

    try:
        row = {
            "timestamp": datetime.utcnow().isoformat(),
            "speed_kph": round(safe_float(data["speed_kph"], "speed_kph"), 2),
            "rpm": round(safe_float(data["rpm"], "rpm"), 2),
            "coolant_c": round(safe_float(data["coolant_c"], "coolant_c"), 2),
        }
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    rule_alerts = detect_alerts(row)

    telemetry_id = insert_telemetry(data["session_id"], row)
    insert_alerts(data["session_id"], telemetry_id, row["timestamp"], rule_alerts)

    return jsonify({"status": "ok", "alerts": rule_alerts}), 200


@app.route("/api/latest")
def latest():
    row = fetch_latest_telemetry()
    if not row:
        return jsonify({"error": "No telemetry yet"}), 404
    row["alerts"] = detect_alerts(row)
    return jsonify(row), 200


@app.route("/api/history")
def history():
    try:
        limit = int(request.args.get("n", DEFAULT_HISTORY_LIMIT))
        if limit <= 0:
            return jsonify({"error": "n must be greater than 0"}), 400
    except ValueError:
        return jsonify({"error": "n must be an integer"}), 400

    session = get_latest_session()
    session_id = session["id"] if session else None
    return jsonify(fetch_history(limit, session_id=session_id)), 200


@app.route("/api/stats")
def stats():
    session = get_latest_session()
    if not session:
        return jsonify({"error": "No telemetry yet"}), 404

    row = fetch_stats(session["id"])
    if not row:
        return jsonify({"error": "No telemetry yet"}), 404

    return jsonify(row), 200


@app.route("/api/alerts")
def alerts():
    session = get_latest_session()
    if not session:
        return jsonify([]), 200
    return jsonify(fetch_recent_alerts(RECENT_ALERT_LIMIT, session["id"])), 200


@app.route("/api/insights")
def insights():
    session = get_latest_session()
    if not session:
        return jsonify({"error": "No telemetry yet"}), 404

    rows = fetch_all_session_telemetry(session["id"])
    if not rows:
        return jsonify({"error": "No telemetry yet"}), 404

    latest_row = rows[-1]
    rule_alerts = detect_alerts(latest_row)
    insight = build_system_insights(rows, latest_row, rule_alerts)

    return jsonify(insight), 200


@app.route("/api/session/latest/summary")
def latest_summary():
    session = get_latest_session()
    if not session:
        return jsonify({"error": "No sessions yet"}), 404

    _, summary, baseline = build_summary_package(session["id"])
    if not summary:
        return jsonify({"error": "No telemetry for this session"}), 404

    return jsonify({
        "summary": summary,
        "baseline": baseline
    }), 200


@app.route("/api/session/latest/report.pdf")
def latest_report_pdf():
    session = get_latest_session()
    if not session:
        return jsonify({"error": "No sessions yet"}), 404

    _, summary, baseline = build_summary_package(session["id"])
    if not summary:
        return jsonify({"error": "No telemetry for this session"}), 404

    pdf_bytes = build_diagnostic_pdf(summary, baseline)

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=diagnostic_report.pdf"}
    )


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)