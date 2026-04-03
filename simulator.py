import time
import math
import random
import requests

BASE_URL = "http://127.0.0.1:5000"
API_KEY = "CHANGE_ME_12345"
HZ = 2


def start_session(mode):
    response = requests.post(
        f"{BASE_URL}/api/session/start",
        json={"source": "simulator", "mode": mode},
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


def generate_normal(t):
    speed = max(0.0, 55 + 40 * math.sin(t / 6.0) + random.uniform(-2, 2))
    rpm = max(700.0, 900 + speed * 35 + random.uniform(-120, 120))
    coolant = 88 + 3 * math.sin(t / 20.0) + random.uniform(-0.5, 0.5)
    return speed, rpm, coolant


def generate_urban(t):
    speed = max(0.0, 25 + 25 * math.sin(t / 2.5) + random.uniform(-4, 4))
    rpm = max(700.0, 1000 + speed * 45 + random.uniform(-200, 200))
    coolant = 90 + 2 * math.sin(t / 14.0) + random.uniform(-0.7, 0.7)
    return speed, rpm, coolant


def generate_motorway(t):
    speed = max(0.0, 90 + 8 * math.sin(t / 8.0) + random.uniform(-1, 1))
    rpm = max(1200.0, 2200 + speed * 12 + random.uniform(-60, 60))
    coolant = 92 + 2 * math.sin(t / 25.0) + random.uniform(-0.3, 0.3)
    return speed, rpm, coolant


def generate_overheat(t):
    speed, rpm, coolant = generate_normal(t)
    coolant += min(20, t / 3)
    return speed, rpm, coolant


def generate_faulty(t):
    speed, rpm, coolant = generate_normal(t)
    if random.random() < 0.18:
        fault = random.choice(["rpm_spike", "speed_spike", "temp_spike"])
        if fault == "rpm_spike":
            rpm = random.uniform(7200, 8400)
        elif fault == "speed_spike":
            speed = random.uniform(185, 220)
        else:
            coolant = random.uniform(106, 116)
    return speed, rpm, coolant


def generate_telemetry(t, mode):
    if mode == "urban":
        speed, rpm, coolant = generate_urban(t)
    elif mode == "motorway":
        speed, rpm, coolant = generate_motorway(t)
    elif mode == "overheat":
        speed, rpm, coolant = generate_overheat(t)
    elif mode == "faulty":
        speed, rpm, coolant = generate_faulty(t)
    else:
        speed, rpm, coolant = generate_normal(t)

    return {
        "speed_kph": round(speed, 2),
        "rpm": round(rpm, 0),
        "coolant_c": round(coolant, 2)
    }


def main():
    mode = input("Mode (normal/urban/motorway/overheat/faulty): ").strip().lower()
    if mode not in {"normal", "urban", "motorway", "overheat", "faulty"}:
        mode = "normal"

    session_id = start_session(mode)
    print(f"Session started: {session_id} | Mode: {mode}")

    start = time.time()

    try:
        while True:
            t = time.time() - start
            payload = generate_telemetry(t, mode)
            payload["session_id"] = session_id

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
            time.sleep(1 / HZ)

    except KeyboardInterrupt:
        print("Stopping simulator...")

    finally:
        end_session(session_id)
        print("Session ended.")
        

if __name__ == "__main__":
    main()
