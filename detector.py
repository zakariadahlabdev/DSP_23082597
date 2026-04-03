from config import MAX_SPEED_KPH, MIN_RPM, MAX_RPM, HIGH_COOLANT_C


def detect_alerts(row):
    alerts = []

    speed = float(row["speed_kph"])
    rpm = float(row["rpm"])
    coolant = float(row["coolant_c"])

    if speed < 0 or speed > MAX_SPEED_KPH:
        alerts.append({
            "message": "Vehicle speed reading is outside the expected range",
            "severity": "high",
            "category": "sensor_or_speed"
        })

    if rpm < MIN_RPM:
        alerts.append({
            "message": "RPM is below expected idle range",
            "severity": "medium",
            "category": "idle_stability"
        })

    if rpm > MAX_RPM:
        alerts.append({
            "message": "RPM exceeds the safe threshold",
            "severity": "high",
            "category": "engine_stress"
        })

    if coolant >= HIGH_COOLANT_C:
        alerts.append({
            "message": "Coolant temperature is too high",
            "severity": "high",
            "category": "overheating"
        })

    return alerts