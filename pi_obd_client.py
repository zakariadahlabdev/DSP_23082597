import time
import math
import random
import requests

try:
    import obd
    OBD_AVAILABLE = True
except ImportError:
    OBD_AVAILABLE = False

BASE_URL = "http://127.0.0.1:5000"
API_KEY = "CHANGE_ME_12345"
HZ = 2


def start_session(mode):
    response = requests.post(
        f"{BASE_URL}/api/session/start",
        json={"source": "raspberry_pi", "mode": mode},
        headers={"X-API-KEY": API_KEY},
        timeout=3
    )
    response.raise_for_status()
    return response.json()["session_id"]


def end_session(session_id):
    requests.post(
        f"{BASE_URL}/api/session/end",
        json={"session_id": session_id},
        headers={"X-API-KEY": API_KEY},
        timeout=3
    )


def post_payload(payload):
    response = requests.post(
        f"{BASE_URL}/api/telemetry",
        json=payload,
        headers={"X-API-KEY": API_KEY},
        timeout=3
    )

    try:
        body = response.json()
    except Exception:
        body = {}

    print("Sent:", payload, "| Status:", response.status_code, "| Alerts:", body.get("alerts", []))


def read_numeric(response):
    if response is None or response.is_null():
        return None
    try:
        return float(response.value.magnitude)
    except Exception:
        return None


def generate_demo_telemetry(t):
    speed = max(0.0, 55 + 45 * math.sin(t / 6.0) + random.uniform(-2, 2))
    rpm = max(700.0, 900 + speed * 35 + random.uniform(-120, 120))
    coolant = 88 + 3 * math.sin(t / 20.0) + random.uniform(-0.5, 0.5)

    if random.random() < 0.08:
        fault = random.choice(["rpm_spike", "temp_spike"])
        if fault == "rpm_spike":
            rpm = random.uniform(7200, 8200)
        else:
            coolant = random.uniform(106, 114)

    return {
        "speed_kph": round(speed, 2),
        "rpm": round(rpm, 2),
        "coolant_c": round(coolant, 2)
    }


def run_demo_mode():
    print("No OBD-II adapter detected. Starting Raspberry Pi demo mode instead.")
    session_id = start_session("pi_demo")
    start = time.time()

    try:
        while True:
            t = time.time() - start
            payload = generate_demo_telemetry(t)
            payload["session_id"] = session_id
            post_payload(payload)
            time.sleep(1 / HZ)
    finally:
        end_session(session_id)


def run_real_obd_mode():
    print("Connecting to OBD-II adapter...")
    connection = obd.OBD()

    if not connection.is_connected():
        print("No OBD-II adapter detected.")
        return False

    print("Connected to OBD-II adapter. Running in live hardware mode.")
    session_id = start_session("live_obd")

    try:
        while True:
            speed_resp = connection.query(obd.commands.SPEED)
            rpm_resp = connection.query(obd.commands.RPM)
            coolant_resp = connection.query(obd.commands.COOLANT_TEMP)

            speed = read_numeric(speed_resp)
            rpm = read_numeric(rpm_resp)
            coolant = read_numeric(coolant_resp)

            if speed is None or rpm is None or coolant is None:
                print("Skipping sample because one or more PIDs were unavailable.")
                time.sleep(1 / HZ)
                continue

            payload = {
                "session_id": session_id,
                "speed_kph": round(speed, 2),
                "rpm": round(rpm, 2),
                "coolant_c": round(coolant, 2)
            }

            post_payload(payload)
            time.sleep(1 / HZ)
    finally:
        end_session(session_id)


def main():
    if not OBD_AVAILABLE:
        print("python-obd is not installed. Starting demo mode.")
        run_demo_mode()
        return

    success = run_real_obd_mode()
    if not success:
        run_demo_mode()


if __name__ == "__main__":
    main()