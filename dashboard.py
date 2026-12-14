import json
import os
import smtplib
import sqlite3
import sys
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

import keyring
from flask import Flask, flash, redirect, render_template, request, url_for

# =====================================
# PATHS & USER DATA DIRECTORY
# =====================================

if getattr(sys, "frozen", False):
    TEMPLATE_DIR = Path(sys._MEIPASS) / "templates"
else:
    TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

APP_DATA_DIR = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home()))
) / "FugroWindMonitor"
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_FILE = APP_DATA_DIR / "monitor_history.db"
SETTINGS_FILE = APP_DATA_DIR / "monitor_settings.json"
METIS_META_FILE = APP_DATA_DIR / "metis_meta.json"

METIS_KEYRING_SERVICE = "FugroMetis"
SMTP_KEYRING_SERVICE = "FugroSMTP"

app = Flask(__name__, template_folder=str(TEMPLATE_DIR))
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "fugro-wind-monitor-local-key")


# =====================================
# DATABASE & SETTINGS HELPERS
# =====================================

def ensure_database():
    with sqlite3.connect(DATABASE_FILE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS monitoring_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                check_time TEXT NOT NULL,
                measurement_time TEXT,
                wind_speed REAL,
                wind_direction TEXT,
                data_age TEXT,
                result TEXT NOT NULL,
                email_sent INTEGER DEFAULT 0,
                details TEXT
            )
        """)


def load_monitor_settings():
    defaults = {
        "smtp_server": "",
        "smtp_port": 465,
        "sender_email": "",
        "receiver_email": "",
        "data_expiry_minutes": 240,
        "saved_at": None,
    }
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        return {**defaults, **saved}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return defaults


def save_monitor_settings(settings_dict):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings_dict, f, indent=2)


def format_display_datetime(iso_value):
    if not iso_value:
        return None
    try:
        dt = datetime.fromisoformat(iso_value)
        return dt.strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return iso_value


def parse_iso_local(iso_value):
    if not iso_value:
        return None
    try:
        dt = datetime.fromisoformat(iso_value)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt
    except ValueError:
        return None


def build_weekly_matrix(records):
    now = datetime.now().astimezone()
    today = now.date()

    # Map (date_str, hour_int) -> latest matching record tuple for inspector
    # Inspector expects: [check_time, measurement_time, data_age, result, email_sent, details]
    slot_map = {}
    for row in records:
        check_time, meas_time, _speed, _dir, data_age, result, email_sent, details = row
        dt = parse_iso_local(check_time)
        if dt is None:
            continue
        key = (dt.date().isoformat(), dt.hour)
        if key not in slot_map:
            slot_map[key] = [
                check_time,
                meas_time,
                data_age,
                result,
                email_sent,
                details,
            ]

    weekly_matrix = []
    for offset in range(7):
        day_date = today - timedelta(days=offset)
        day_str = day_date.isoformat()
        is_today = (offset == 0)
        hours = []

        for h in range(24):
            key = (day_str, h)
            rec = slot_map.get(key)
            if rec is not None:
                slot_status = "ok" if rec[3] == "NORMAL" else "inactive"
            elif is_today and h > now.hour:
                slot_status = "future"
            else:
                slot_status = "no_data"

            hours.append({
                "hour": h,
                "status": slot_status,
                "record": rec,
            })

        weekly_matrix.append({
            "date": day_str,
            "date_label": day_date.strftime("%a, %d %b"),
            "is_today": is_today,
            "hours": hours,
        })

    return weekly_matrix


# =====================================
# ROUTES
# =====================================

@app.route("/")
def index():
    ensure_database()

    with sqlite3.connect(DATABASE_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT check_time, measurement_time, wind_speed, wind_direction,
                   data_age, result, email_sent, details
            FROM monitoring_history
            ORDER BY id DESC
            LIMIT 500
        """)
        rows = cursor.fetchall()

    latest = rows[0] if rows else None
    weekly_matrix = build_weekly_matrix(rows)

    history_rows = [
        (
            format_display_datetime(r[0]) or r[0],
            format_display_datetime(r[1]) if r[1] else None,
            r[2],
            r[3],
            r[4],
            r[5],
            r[6],
        )
        for r in rows[:50]
    ]

    return render_template(
        "index.html",
        status=latest[5] if latest else "UNKNOWN",
        wind_speed=latest[2] if latest else None,
        wind_direction=latest[3] if latest else None,
        data_age=latest[4] if latest else None,
        measurement_time=format_display_datetime(latest[1]) if latest else None,
        check_time=format_display_datetime(latest[0]) if latest else None,
        details=latest[7] if latest else None,
        weekly_matrix=weekly_matrix,
        history=history_rows,
    )


@app.route("/metis-settings", methods=["GET", "POST"])
def metis_settings():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not username or not password:
            flash("Please enter both username and password.")
            return redirect(url_for("metis_settings"))

        keyring.set_password(METIS_KEYRING_SERVICE, "username", username)
        keyring.set_password(METIS_KEYRING_SERVICE, "password", password)

        now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
        with open(METIS_META_FILE, "w", encoding="utf-8") as f:
            json.dump({"saved_at": now_iso}, f, indent=2)

        flash("Metis credentials saved securely.")
        return redirect(url_for("metis_settings"))

    saved_user = keyring.get_password(METIS_KEYRING_SERVICE, "username")
    saved_pass = keyring.get_password(METIS_KEYRING_SERVICE, "password")
    credentials_saved = bool(saved_user and saved_pass)

    saved_at_display = None
    if METIS_META_FILE.exists():
        try:
            meta = json.loads(METIS_META_FILE.read_text(encoding="utf-8"))
            saved_at_display = format_display_datetime(meta.get("saved_at"))
        except (json.JSONDecodeError, OSError):
            pass

    return render_template(
        "metis_settings.html",
        credentials_saved=credentials_saved,
        saved_at_display=saved_at_display,
    )


@app.route("/monitor-settings", methods=["GET", "POST"])
def monitor_settings():
    settings = load_monitor_settings()

    if request.method == "POST":
        settings["smtp_server"] = request.form.get("smtp_server", "").strip()
        settings["smtp_port"] = int(request.form.get("smtp_port", 465))
        settings["sender_email"] = request.form.get("sender_email", "").strip()
        settings["receiver_email"] = request.form.get("receiver_email", "").strip()
        settings["data_expiry_minutes"] = int(
            request.form.get("data_expiry_minutes", 240)
        )
        settings["saved_at"] = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )

        smtp_password = request.form.get("smtp_password", "")
        if smtp_password:
            keyring.set_password(SMTP_KEYRING_SERVICE, "password", smtp_password)

        save_monitor_settings(settings)
        flash("Monitoring and email settings saved successfully.")
        return redirect(url_for("monitor_settings"))

    smtp_password_saved = bool(
        keyring.get_password(SMTP_KEYRING_SERVICE, "password")
    )
    saved_at_display = format_display_datetime(settings.get("saved_at"))

    return render_template(
        "monitor_settings.html",
        settings=settings,
        smtp_password_saved=smtp_password_saved,
        saved_at_display=saved_at_display,
    )


@app.route("/test-email", methods=["POST"])
def test_email():
    settings = load_monitor_settings()
    password = keyring.get_password(SMTP_KEYRING_SERVICE, "password")

    if not all([
        settings["smtp_server"],
        settings["smtp_port"],
        settings["sender_email"],
        settings["receiver_email"],
        password,
    ]):
        flash("Cannot send test email: please complete and save all SMTP settings first.")
        return redirect(url_for("monitor_settings"))

    msg = EmailMessage()
    msg["Subject"] = "Fugro Wind Monitor — Test Email"
    msg["From"] = settings["sender_email"]
    msg["To"] = settings["receiver_email"]
    msg.set_content(
        "This is a test notification from Fugro Wind Monitor.\n"
        "Your SMTP alert configuration is working properly."
    )

    try:
        port = int(settings["smtp_port"])
        if port == 465:
            with smtplib.SMTP_SSL(settings["smtp_server"], port, timeout=20) as server:
                server.login(settings["sender_email"], password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings["smtp_server"], port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(settings["sender_email"], password)
                server.send_message(msg)

        flash("Test email sent successfully!")
    except Exception as exc:
        flash(f"Failed to send test email: {exc}")

    return redirect(url_for("monitor_settings"))


if __name__ == "__main__":
    ensure_database()
    app.run(host="127.0.0.1", port=5000, debug=False)
