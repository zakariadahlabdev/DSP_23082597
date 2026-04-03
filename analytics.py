from collections import Counter, defaultdict
from statistics import mean
import io
import csv
import numpy as np
from sklearn.ensemble import IsolationForest

MIN_ML_ROWS = 80


def _f(v):
    return float(v)


def classify_driving_state(current_row, previous_row=None):
    speed = _f(current_row["speed_kph"])
    rpm = _f(current_row["rpm"])
    coolant = _f(current_row["coolant_c"])

    delta_speed = 0.0 if previous_row is None else speed - _f(previous_row["speed_kph"])
    delta_rpm = 0.0 if previous_row is None else rpm - _f(previous_row["rpm"])

    if speed < 3 and 650 <= rpm <= 1100:
        return "idle"

    if speed < 15 and rpm > 1800:
        return "stop_start_load"

    if delta_speed > 8 and delta_rpm > 400:
        return "accelerating"

    if speed >= 70 and abs(delta_speed) < 5 and rpm < 3200:
        return "cruising"

    if rpm > 4500 and speed > 40:
        return "high_load"

    if coolant >= 100:
        return "thermal_stress"

    return "mixed"


def build_feature_matrix(rows):
    features = []
    prev = None

    for row in rows:
        speed = _f(row["speed_kph"])
        rpm = _f(row["rpm"])
        coolant = _f(row["coolant_c"])

        if prev is None:
            d_speed = 0.0
            d_rpm = 0.0
            d_coolant = 0.0
        else:
            d_speed = speed - prev[0]
            d_rpm = rpm - prev[1]
            d_coolant = coolant - prev[2]

        features.append([speed, rpm, coolant, d_speed, d_rpm, d_coolant])
        prev = (speed, rpm, coolant)

    return np.array(features, dtype=float)


def analyse_anomaly(rows):
    if len(rows) < MIN_ML_ROWS:
        return {
            "enabled": False,
            "anomaly_detected": False,
            "anomaly_score": None,
            "confidence": None,
            "message": f"Not enough data for ML yet (need at least {MIN_ML_ROWS} samples)"
        }

    X = build_feature_matrix(rows)
    train_X = X[:-1] if len(X) > 1 else X
    latest_X = X[-1].reshape(1, -1)

    model = IsolationForest(
        n_estimators=200,
        contamination=0.05,
        random_state=42
    )
    model.fit(train_X)

    prediction = int(model.predict(latest_X)[0])
    score = float(model.decision_function(latest_X)[0])
    anomaly_detected = prediction == -1

    confidence = round(min(100.0, max(0.0, 50 + (-score * 300))), 1)

    return {
        "enabled": True,
        "anomaly_detected": anomaly_detected,
        "anomaly_score": round(score, 5),
        "confidence": confidence,
        "message": "Latest sample is unusual compared with recent session history"
        if anomaly_detected else
        "Latest sample looks consistent with recent session history"
    }


def analyse_overheat_trend(rows, window=12):
    if len(rows) < window:
        return {
            "enabled": False,
            "predicted_issue": False,
            "risk_level": "unknown",
            "slope": None,
            "message": f"Not enough data for coolant trend analysis (need {window} samples)"
        }

    recent = [_f(r["coolant_c"]) for r in rows[-window:]]
    x = np.arange(window, dtype=float)
    slope = float(np.polyfit(x, recent, 1)[0])
    current = recent[-1]

    if current >= 100:
        return {
            "enabled": True,
            "predicted_issue": True,
            "risk_level": "critical",
            "slope": round(slope, 4),
            "message": "Coolant temperature is already in a dangerous range"
        }

    if current >= 95 and slope > 0.12:
        return {
            "enabled": True,
            "predicted_issue": True,
            "risk_level": "warning",
            "slope": round(slope, 4),
            "message": "Coolant trend suggests possible overheating soon"
        }

    if current >= 92 and slope > 0.18:
        return {
            "enabled": True,
            "predicted_issue": True,
            "risk_level": "watch",
            "slope": round(slope, 4),
            "message": "Coolant is rising faster than expected"
        }

    return {
        "enabled": True,
        "predicted_issue": False,
        "risk_level": "low",
        "slope": round(slope, 4),
        "message": "No immediate overheating trend detected"
    }


def classify_fault_categories(rows, latest_row, ml_result, trend_result, rule_alerts):
    categories = set()

    rpm = _f(latest_row["rpm"])
    speed = _f(latest_row["speed_kph"])
    coolant = _f(latest_row["coolant_c"])

    for alert in rule_alerts:
        categories.add(alert["category"])

    if trend_result.get("predicted_issue"):
        categories.add("cooling_risk")

    if ml_result.get("anomaly_detected"):
        categories.add("unknown_anomaly")

    if rpm > 6500:
        categories.add("engine_stress")

    if speed < 3 and rpm > 1800:
        categories.add("unstable_idle_or_load")

    if coolant > 95 and speed < 20:
        categories.add("cooling_efficiency")

    return sorted(categories)


def build_recommendation(latest_row, fault_categories, ml_result, trend_result):
    rpm = _f(latest_row["rpm"])
    coolant = _f(latest_row["coolant_c"])
    speed = _f(latest_row["speed_kph"])

    if "overheating" in fault_categories or trend_result.get("risk_level") == "critical":
        return "Critical thermal warning: stop safely, let the engine cool, and inspect coolant level, fan operation, radiator flow, and hoses."

    if "cooling_risk" in fault_categories or "cooling_efficiency" in fault_categories:
        return "Cooling-system warning: reduce heavy load and inspect coolant condition, radiator fan behaviour, and airflow."

    if "engine_stress" in fault_categories and rpm > 6500:
        return "High engine-stress pattern detected: avoid sustained high RPM and inspect for aggressive load or drivetrain strain."

    if "unstable_idle_or_load" in fault_categories:
        return "Idle/load irregularity detected: inspect idle stability, intake behaviour, and sensor consistency."

    if "sensor_or_speed" in fault_categories or speed > 180:
        return "Sensor plausibility warning: verify OBD readings and check whether the adapter or PID data is behaving correctly."

    if ml_result.get("anomaly_detected"):
        return "Unusual telemetry pattern detected: review recent session data and inspect for abnormal operating conditions."

    return "System state appears normal. Continue monitoring."


def build_health_score(rows, rule_alerts, ml_result, trend_result):
    score = 100

    for alert in rule_alerts:
        score -= 18 if alert["severity"] == "high" else 8

    if ml_result.get("anomaly_detected"):
        score -= 15

    risk = trend_result.get("risk_level")
    if risk == "critical":
        score -= 30
    elif risk == "warning":
        score -= 18
    elif risk == "watch":
        score -= 10

    if rows:
        latest = rows[-1]
        rpm = _f(latest["rpm"])
        coolant = _f(latest["coolant_c"])
        if rpm > 6000:
            score -= 8
        if coolant > 98:
            score -= 10

    return max(0, min(100, score))


def build_overall_status(health_score):
    if health_score >= 80:
        return "healthy"
    if health_score >= 55:
        return "warning"
    return "critical"


def build_state_distribution(rows):
    counts = Counter()
    prev = None
    for row in rows:
        state = classify_driving_state(row, prev)
        counts[state] += 1
        prev = row
    return dict(counts)


def build_session_summary(session, rows, alerts):
    if not rows:
        return None

    speeds = [_f(r["speed_kph"]) for r in rows]
    rpms = [_f(r["rpm"]) for r in rows]
    coolants = [_f(r["coolant_c"]) for r in rows]

    state_distribution = build_state_distribution(rows)
    alert_categories = Counter(a["category"] for a in alerts)
    alert_severity = Counter(a["severity"] for a in alerts)

    latest = rows[-1]
    prev = rows[-2] if len(rows) > 1 else None
    state_now = classify_driving_state(latest, prev)

    ml_result = analyse_anomaly(rows)
    trend_result = analyse_overheat_trend(rows)
    fault_categories = classify_fault_categories(rows, latest, ml_result, trend_result, [])
    health_score = build_health_score(rows, [], ml_result, trend_result)
    overall_status = build_overall_status(health_score)
    recommendation = build_recommendation(latest, fault_categories, ml_result, trend_result)

    return {
        "session": session,
        "duration_samples": len(rows),
        "driving_state_now": state_now,
        "state_distribution": state_distribution,
        "avg_speed_kph": round(mean(speeds), 2),
        "max_speed_kph": round(max(speeds), 2),
        "avg_rpm": round(mean(rpms), 2),
        "max_rpm": round(max(rpms), 2),
        "avg_coolant_c": round(mean(coolants), 2),
        "max_coolant_c": round(max(coolants), 2),
        "alert_count": len(alerts),
        "alert_categories": dict(alert_categories),
        "alert_severity": dict(alert_severity),
        "health_score": health_score,
        "overall_status": overall_status,
        "fault_categories": fault_categories,
        "ml": ml_result,
        "trend": trend_result,
        "recommendation": recommendation
    }


def compare_to_baseline(current_summary, previous_summaries):
    if not previous_summaries:
        return {
            "available": False,
            "message": "No previous sessions available for baseline comparison"
        }

    avg_speed_base = mean(s["avg_speed_kph"] for s in previous_summaries)
    avg_rpm_base = mean(s["avg_rpm"] for s in previous_summaries)
    avg_coolant_base = mean(s["avg_coolant_c"] for s in previous_summaries)
    alert_base = mean(s["alert_count"] for s in previous_summaries)
    health_base = mean(s["health_score"] for s in previous_summaries)

    return {
        "available": True,
        "avg_speed_delta": round(current_summary["avg_speed_kph"] - avg_speed_base, 2),
        "avg_rpm_delta": round(current_summary["avg_rpm"] - avg_rpm_base, 2),
        "avg_coolant_delta": round(current_summary["avg_coolant_c"] - avg_coolant_base, 2),
        "alert_count_delta": round(current_summary["alert_count"] - alert_base, 2),
        "health_score_delta": round(current_summary["health_score"] - health_base, 2),
        "message": "Current session compared with recent baseline sessions"
    }


def build_system_insights(rows, latest_row, rule_alerts):
    ml_result = analyse_anomaly(rows)
    trend_result = analyse_overheat_trend(rows)
    prev = rows[-2] if len(rows) > 1 else None
    driving_state = classify_driving_state(latest_row, prev)
    fault_categories = classify_fault_categories(rows, latest_row, ml_result, trend_result, rule_alerts)
    health_score = build_health_score(rows, rule_alerts, ml_result, trend_result)
    overall_status = build_overall_status(health_score)
    recommendation = build_recommendation(latest_row, fault_categories, ml_result, trend_result)

    return {
        "overall_status": overall_status,
        "health_score": health_score,
        "driving_state": driving_state,
        "rule_alert_count": len(rule_alerts),
        "rule_alerts": rule_alerts,
        "fault_categories": fault_categories,
        "ml": ml_result,
        "trend": trend_result,
        "recommendation": recommendation
    }


def summary_to_csv_text(summary, baseline):
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    writer.writerow(["Field", "Value"])
    writer.writerow(["Session ID", summary["session"]["id"]])
    writer.writerow(["Source", summary["session"]["source"]])
    writer.writerow(["Mode", summary["session"]["mode"]])
    writer.writerow(["Started At", summary["session"]["started_at"]])
    writer.writerow(["Ended At", summary["session"]["ended_at"]])
    writer.writerow(["Overall Status", summary["overall_status"]])
    writer.writerow(["Health Score", summary["health_score"]])
    writer.writerow(["Current Driving State", summary["driving_state_now"]])
    writer.writerow(["Average Speed (kph)", summary["avg_speed_kph"]])
    writer.writerow(["Max Speed (kph)", summary["max_speed_kph"]])
    writer.writerow(["Average RPM", summary["avg_rpm"]])
    writer.writerow(["Max RPM", summary["max_rpm"]])
    writer.writerow(["Average Coolant (C)", summary["avg_coolant_c"]])
    writer.writerow(["Max Coolant (C)", summary["max_coolant_c"]])
    writer.writerow(["Alert Count", summary["alert_count"]])
    writer.writerow(["Fault Categories", ", ".join(summary["fault_categories"])])
    writer.writerow(["Recommendation", summary["recommendation"]])

    writer.writerow([])
    writer.writerow(["State Distribution"])
    for k, v in summary["state_distribution"].items():
        writer.writerow([k, v])

    writer.writerow([])
    writer.writerow(["Alert Categories"])
    for k, v in summary["alert_categories"].items():
        writer.writerow([k, v])

    writer.writerow([])
    writer.writerow(["Baseline Comparison"])
    if baseline.get("available"):
        for k, v in baseline.items():
            if k != "available":
                writer.writerow([k, v])
    else:
        writer.writerow(["message", baseline["message"]])

    return buffer.getvalue()