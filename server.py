from flask import Flask, request, jsonify
import csv
import os
from datetime import datetime
from statistics import mean

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(BASE_DIR, "telemetry_log.csv")

FIELDS = ["timestamp", "speed_kph", "rpm", "coolant_c"]


MAX_SPEED_KPH = 180
MIN_RPM = 500
MAX_RPM = 7000
HIGH_COOLANT_C = 105


def ensure_csv_exists():
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()


def read_all_rows():
    if not os.path.exists(CSV_FILE):
        return []

    with open(CSV_FILE, "r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def safe_float(value, field_name):
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid numeric value for '{field_name}'")


def detect_alerts(row):
    alerts = []

    speed = float(row["speed_kph"])
    rpm = float(row["rpm"])
    coolant = float(row["coolant_c"])

    if speed < 0 or speed > MAX_SPEED_KPH:
        alerts.append("Unrealistic vehicle speed detected")

    if rpm < MIN_RPM:
        alerts.append("RPM below expected idle range")

    if rpm > MAX_RPM:
        alerts.append("RPM above safe threshold")

    if coolant >= HIGH_COOLANT_C:
        alerts.append("Coolant temperature is too high")

    return alerts


@app.route("/telemetry", methods=["POST"])
def telemetry():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Expected JSON object"}), 400

    required_fields = ["speed_kph", "rpm", "coolant_c"]
    missing = [field for field in required_fields if field not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), 400

    try:
        row = {
            "timestamp": datetime.utcnow().isoformat(),
            "speed_kph": round(safe_float(data["speed_kph"], "speed_kph"), 2),
            "rpm": round(safe_float(data["rpm"], "rpm"), 2),
            "coolant_c": round(safe_float(data["coolant_c"], "coolant_c"), 2),
        }
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    ensure_csv_exists()
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writerow(row)

    alerts = detect_alerts(row)

    print("Received:", row, "| Alerts:", alerts)

    return jsonify({
        "status": "ok",
        "alerts": alerts
    }), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "running"}), 200


@app.route("/latest", methods=["GET"])
def latest():
    try:
        rows = read_all_rows()
        if not rows:
            return jsonify({"error": "No telemetry yet"}), 404

        latest_row = rows[-1]
        latest_row["alerts"] = detect_alerts(latest_row)

        return jsonify(latest_row), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/history", methods=["GET"])
def history():
    try:
        n = int(request.args.get("n", 50))
        if n <= 0:
            return jsonify({"error": "n must be greater than 0"}), 400

        rows = read_all_rows()
        return jsonify(rows[-n:]), 200

    except ValueError:
        return jsonify({"error": "n must be an integer"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/stats", methods=["GET"])
def stats():
    try:
        rows = read_all_rows()
        if not rows:
            return jsonify({"error": "No telemetry yet"}), 404

        speeds = [float(r["speed_kph"]) for r in rows]
        rpms = [float(r["rpm"]) for r in rows]
        coolants = [float(r["coolant_c"]) for r in rows]

        return jsonify({
            "samples": len(rows),
            "avg_speed_kph": round(mean(speeds), 2),
            "max_speed_kph": round(max(speeds), 2),
            "avg_rpm": round(mean(rpms), 2),
            "max_rpm": round(max(rpms), 2),
            "avg_coolant_c": round(mean(coolants), 2),
            "max_coolant_c": round(max(coolants), 2),
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/", methods=["GET"])
def dashboard():
    return """
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8">
      <title>Vehicle Telemetry Dashboard</title>
      <style>
        body {
          font-family: Arial, sans-serif;
          margin: 24px;
          background: #f7f8fc;
          color: #1a1a1a;
        }
        h1 {
          margin-bottom: 8px;
        }
        .muted {
          color: #666;
          font-size: 14px;
          margin-bottom: 20px;
        }
        .grid {
          display: grid;
          grid-template-columns: repeat(2, minmax(320px, 1fr));
          gap: 16px;
          margin-bottom: 16px;
        }
        .card {
          background: white;
          border: 1px solid #ddd;
          border-radius: 14px;
          padding: 16px;
          box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }
        .row {
          display: flex;
          justify-content: space-between;
          padding: 8px 0;
          border-bottom: 1px solid #f0f0f0;
        }
        .row:last-child {
          border-bottom: none;
        }
        .label {
          color: #444;
        }
        .value {
          font-weight: bold;
        }
        .big {
          font-size: 28px;
          font-weight: bold;
        }
        .alert-box {
          margin-top: 12px;
          padding: 12px;
          border-radius: 10px;
          background: #fff4f4;
          border: 1px solid #f0b4b4;
          color: #a12626;
          display: none;
        }
        .ok-box {
          margin-top: 12px;
          padding: 12px;
          border-radius: 10px;
          background: #f3fff5;
          border: 1px solid #b9e6c1;
          color: #1d6b2a;
        }
        canvas {
          width: 100%;
          height: 300px;
        }
      </style>
      <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    </head>
    <body>
      <h1>Vehicle Telemetry Dashboard</h1>
      <p class="muted">Live values refresh every second. This version includes simple rule-based alerting and summary statistics.</p>

      <div class="grid">
        <div class="card">
          <h3>Live Values</h3>
          <div class="row"><span class="label">Timestamp (UTC)</span><span class="value" id="ts">-</span></div>
          <div class="row"><span class="label">Speed (kph)</span><span class="value" id="speed">-</span></div>
          <div class="row"><span class="label">RPM</span><span class="value" id="rpm">-</span></div>
          <div class="row"><span class="label">Coolant (°C)</span><span class="value" id="coolant">-</span></div>

          <div id="okBox" class="ok-box">No active alerts</div>
          <div id="alertBox" class="alert-box"></div>
        </div>

        <div class="card">
          <h3>Session Statistics</h3>
          <div class="row"><span class="label">Samples</span><span class="value" id="samples">-</span></div>
          <div class="row"><span class="label">Average Speed</span><span class="value" id="avgSpeed">-</span></div>
          <div class="row"><span class="label">Max Speed</span><span class="value" id="maxSpeed">-</span></div>
          <div class="row"><span class="label">Average RPM</span><span class="value" id="avgRpm">-</span></div>
          <div class="row"><span class="label">Max Coolant</span><span class="value" id="maxCoolant">-</span></div>
        </div>

        <div class="card">
          <h3>Speed Trend</h3>
          <canvas id="speedChart"></canvas>
        </div>

        <div class="card">
          <h3>Coolant Trend</h3>
          <canvas id="coolantChart"></canvas>
        </div>
      </div>

      <script>
        let speedChart;
        let coolantChart;

        function makeLineChart(canvasId, labelText, labels, values) {
          const ctx = document.getElementById(canvasId);
          return new Chart(ctx, {
            type: 'line',
            data: {
              labels: labels,
              datasets: [{
                label: labelText,
                data: values,
                tension: 0.25,
                pointRadius: 0
              }]
            },
            options: {
              animation: false,
              responsive: true,
              scales: {
                x: { display: true },
                y: { display: true }
              }
            }
          });
        }

        async function refresh() {
          // latest
          const latestRes = await fetch('/latest');
          const latest = await latestRes.json();

          if (!latest.error) {
            document.getElementById('ts').textContent = latest.timestamp ?? '-';
            document.getElementById('speed').textContent = latest.speed_kph ?? '-';
            document.getElementById('rpm').textContent = latest.rpm ?? '-';
            document.getElementById('coolant').textContent = latest.coolant_c ?? '-';

            const alertBox = document.getElementById('alertBox');
            const okBox = document.getElementById('okBox');

            if (latest.alerts && latest.alerts.length > 0) {
              alertBox.style.display = 'block';
              okBox.style.display = 'none';
              alertBox.innerHTML = "<strong>Active alerts:</strong><br>" + latest.alerts.join("<br>");
            } else {
              alertBox.style.display = 'none';
              okBox.style.display = 'block';
            }
          }

          // stats
          const statsRes = await fetch('/stats');
          const stats = await statsRes.json();

          if (!stats.error) {
            document.getElementById('samples').textContent = stats.samples;
            document.getElementById('avgSpeed').textContent = stats.avg_speed_kph + " kph";
            document.getElementById('maxSpeed').textContent = stats.max_speed_kph + " kph";
            document.getElementById('avgRpm').textContent = stats.avg_rpm;
            document.getElementById('maxCoolant').textContent = stats.max_coolant_c + " °C";
          }

          // history
          const histRes = await fetch('/history?n=60');
          const rows = await histRes.json();

          const labels = rows.map(r => (r.timestamp || '').slice(11, 19));
          const speeds = rows.map(r => Number(r.speed_kph));
          const coolants = rows.map(r => Number(r.coolant_c));

          if (!speedChart) {
            speedChart = makeLineChart('speedChart', 'Speed (kph)', labels, speeds);
          } else {
            speedChart.data.labels = labels;
            speedChart.data.datasets[0].data = speeds;
            speedChart.update();
          }

          if (!coolantChart) {
            coolantChart = makeLineChart('coolantChart', 'Coolant (°C)', labels, coolants);
          } else {
            coolantChart.data.labels = labels;
            coolantChart.data.datasets[0].data = coolants;
            coolantChart.update();
          }
        }

        refresh();
        setInterval(refresh, 1000);
      </script>
    </body>
    </html>
    """


if __name__ == "__main__":
    ensure_csv_exists()
    app.run(host="0.0.0.0", port=5000, debug=True)
