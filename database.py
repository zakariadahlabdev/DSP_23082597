import sqlite3
from config import DB_FILE


def get_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            mode TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            status TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            speed_kph REAL NOT NULL,
            rpm REAL NOT NULL,
            coolant_c REAL NOT NULL,
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            telemetry_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            message TEXT NOT NULL,
            severity TEXT NOT NULL,
            category TEXT NOT NULL,
            FOREIGN KEY (session_id) REFERENCES sessions(id),
            FOREIGN KEY (telemetry_id) REFERENCES telemetry(id)
        )
    """)

    conn.commit()
    conn.close()


def start_session(source, mode, started_at):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO sessions (source, mode, started_at, status)
        VALUES (?, ?, ?, ?)
    """, (source, mode, started_at, "active"))
    session_id = cur.lastrowid
    conn.commit()
    conn.close()
    return session_id


def end_session(session_id, ended_at):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE sessions
        SET ended_at = ?, status = ?
        WHERE id = ?
    """, (ended_at, "ended", session_id))
    conn.commit()
    conn.close()


def get_session(session_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_latest_session():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM sessions
        ORDER BY id DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_recent_sessions(limit=10):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM sessions
        ORDER BY id DESC
        LIMIT ?
    """, (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def insert_telemetry(session_id, row):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO telemetry (session_id, timestamp, speed_kph, rpm, coolant_c)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session_id,
        row["timestamp"],
        row["speed_kph"],
        row["rpm"],
        row["coolant_c"]
    ))
    telemetry_id = cur.lastrowid
    conn.commit()
    conn.close()
    return telemetry_id


def insert_alerts(session_id, telemetry_id, timestamp, alerts):
    if not alerts:
        return

    conn = get_connection()
    cur = conn.cursor()
    cur.executemany("""
        INSERT INTO alerts (session_id, telemetry_id, timestamp, message, severity, category)
        VALUES (?, ?, ?, ?, ?, ?)
    """, [
        (
            session_id,
            telemetry_id,
            timestamp,
            alert["message"],
            alert["severity"],
            alert["category"]
        )
        for alert in alerts
    ])
    conn.commit()
    conn.close()


def fetch_latest_telemetry():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM telemetry
        ORDER BY id DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def fetch_history(limit=60, session_id=None):
    conn = get_connection()
    cur = conn.cursor()

    if session_id is None:
        cur.execute("""
            SELECT * FROM telemetry
            ORDER BY id DESC
            LIMIT ?
        """, (limit,))
    else:
        cur.execute("""
            SELECT * FROM telemetry
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (session_id, limit))

    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in reversed(rows)]


def fetch_all_session_telemetry(session_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM telemetry
        WHERE session_id = ?
        ORDER BY id ASC
    """, (session_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def fetch_recent_alerts(limit=10, session_id=None):
    conn = get_connection()
    cur = conn.cursor()

    if session_id is None:
        cur.execute("""
            SELECT * FROM alerts
            ORDER BY id DESC
            LIMIT ?
        """, (limit,))
    else:
        cur.execute("""
            SELECT * FROM alerts
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (session_id, limit))

    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def fetch_session_alerts_filtered(session_id, severity=None, category=None, limit=200):
    conn = get_connection()
    cur = conn.cursor()

    query = "SELECT * FROM alerts WHERE session_id = ?"
    params = [session_id]

    if severity and severity != "all":
        query += " AND severity = ?"
        params.append(severity)

    if category and category != "all":
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    cur.execute(query, tuple(params))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def fetch_stats(session_id=None):
    conn = get_connection()
    cur = conn.cursor()

    if session_id is None:
        cur.execute("SELECT COUNT(*) as samples FROM telemetry")
        samples = cur.fetchone()["samples"]
        if samples == 0:
            conn.close()
            return None

        cur.execute("""
            SELECT
                AVG(speed_kph) as avg_speed_kph,
                MAX(speed_kph) as max_speed_kph,
                AVG(rpm) as avg_rpm,
                MAX(rpm) as max_rpm,
                AVG(coolant_c) as avg_coolant_c,
                MAX(coolant_c) as max_coolant_c
            FROM telemetry
        """)
    else:
        cur.execute("SELECT COUNT(*) as samples FROM telemetry WHERE session_id = ?", (session_id,))
        samples = cur.fetchone()["samples"]
        if samples == 0:
            conn.close()
            return None

        cur.execute("""
            SELECT
                AVG(speed_kph) as avg_speed_kph,
                MAX(speed_kph) as max_speed_kph,
                AVG(rpm) as avg_rpm,
                MAX(rpm) as max_rpm,
                AVG(coolant_c) as avg_coolant_c,
                MAX(coolant_c) as max_coolant_c
            FROM telemetry
            WHERE session_id = ?
        """, (session_id,))

    row = dict(cur.fetchone())
    row["samples"] = samples
    conn.close()
    return row


def fetch_previous_sessions_for_baseline(current_session_id, limit=5):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM sessions
        WHERE id < ?
        ORDER BY id DESC
        LIMIT ?
    """, (current_session_id, limit))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]