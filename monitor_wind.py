
import csv
import logging
import sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta
import keyring
import smtplib
from email.message import EmailMessage
import json
import os
import sys


# =====================================
# PACKAGED PLAYWRIGHT BROWSER LOCATION
# =====================================

if getattr(sys, "frozen", False):
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(
        Path(sys.executable).resolve().parent / "ms-playwright"
    )

from playwright.sync_api import sync_playwright

# =====================================
# CONFIGURATION
# =====================================

# =====================================
# USER DATA DIRECTORY
# =====================================

APP_DATA_DIR = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home()))
) / "FugroWindMonitor"

APP_DATA_DIR.mkdir(parents=True, exist_ok=True)


# =====================================
# FILE LOCATIONS
# =====================================

CSV_FILE = APP_DATA_DIR / "wind_160m.csv"
LOG_FILE = APP_DATA_DIR / "wind_monitor.log"
STATUS_FILE = APP_DATA_DIR / "monitor_status.txt"
DATABASE_FILE = APP_DATA_DIR / "monitor_history.db"
ALERT_STATE_FILE = APP_DATA_DIR / "alert_state.txt"
SETTINGS_FILE = APP_DATA_DIR / "monitor_settings.json"
SESSION_FILE = APP_DATA_DIR / "session.json"

SMTP_KEYRING_SERVICE = "FugroSMTP"
DEFAULT_DATA_EXPIRY_HOURS = 4


def load_monitor_settings():

    defaults = {
        "smtp_server": "",
        "smtp_port": 465,
        "sender_email": "",
        "receiver_email": "",
        "data_expiry_minutes": 240
    }

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
            saved_settings = json.load(file)

        return {**defaults, **saved_settings}

    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return defaults


MONITOR_SETTINGS = load_monitor_settings()

MAX_DATA_AGE = timedelta(
    minutes=int(MONITOR_SETTINGS["data_expiry_minutes"])
)

SMTP_SERVER = MONITOR_SETTINGS["smtp_server"]
SMTP_PORT = int(MONITOR_SETTINGS["smtp_port"])

SENDER_EMAIL = MONITOR_SETTINGS["sender_email"]
RECEIVER_EMAIL = MONITOR_SETTINGS["receiver_email"]

SMTP_PASSWORD = keyring.get_password(
    SMTP_KEYRING_SERVICE,
    "password"
)


# =====================================
# LOGGING CONFIGURATION
# =====================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger("WindMonitor")

def log_last_success():

    if STATUS_FILE.exists():

        last_success = STATUS_FILE.read_text(
            encoding="utf-8"
        ).strip()

        logger.info(
            "Last successful measurement: %s",
            last_success
        )

    else:

        logger.warning(
            "No previous successful measurement recorded"
        )



def send_alert(subject, message):

    password = keyring.get_password(
        SMTP_KEYRING_SERVICE,
        "password"
    )

    if not all([
        SMTP_SERVER,
        SMTP_PORT,
        SENDER_EMAIL,
        RECEIVER_EMAIL,
        password
    ]):
        logger.error(
            "Email alert not sent: SMTP settings are incomplete."
        )
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECEIVER_EMAIL
    msg.set_content(message)

    try:

        if SMTP_PORT == 465:

            with smtplib.SMTP_SSL(
                SMTP_SERVER,
                SMTP_PORT,
                timeout=20
            ) as server:

                server.login(SENDER_EMAIL, password)
                server.send_message(msg)

        else:

            with smtplib.SMTP(
                SMTP_SERVER,
                SMTP_PORT,
                timeout=20
            ) as server:

                server.ehlo()
                server.starttls()
                server.ehlo()

                server.login(SENDER_EMAIL, password)
                server.send_message(msg)

        logger.info("Alert email sent successfully")
        return True

    except Exception:

        logger.exception("Failed to send alert email")
        return False



def notify_once(alert_key, subject, message):

    # Avoid sending the same alert repeatedly
    if ALERT_STATE_FILE.exists():

        current_alert = ALERT_STATE_FILE.read_text(
            encoding="utf-8"
        ).strip()

        if current_alert == alert_key:
            logger.info("Alert already sent. Skipping duplicate email.")
            return

    if send_alert(subject, message):

        ALERT_STATE_FILE.write_text(
            alert_key,
            encoding="utf-8"
        )


def clear_alert_state():

    if ALERT_STATE_FILE.exists():

        ALERT_STATE_FILE.unlink()

        logger.info("Previous alert cleared. Monitoring recovered.")


def save_monitoring_record(
    measurement_time,
    wind_speed,
    wind_direction,
    age,
    result,
    email_sent,
    details
):
    try:
        check_time = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )

        measurement_timestamp = (
            measurement_time.isoformat()
            if measurement_time else None
        )

        with sqlite3.connect(DATABASE_FILE) as connection:
            connection.execute("""
                INSERT INTO monitoring_history (
                    check_time,
                    measurement_time,
                    wind_speed,
                    wind_direction,
                    data_age,
                    result,
                    email_sent,
                    details
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                check_time,
                measurement_timestamp,
                float(wind_speed) if wind_speed is not None else None,
                str(wind_direction) if wind_direction is not None else None,
                str(age) if age is not None else None,
                result,
                1 if email_sent else 0,
                details
            ))

        logger.info("Monitoring result saved to database")

    except Exception:
        logger.exception("Failed to save monitoring result to database")


# =====================================
# MAIN MONITORING
# =====================================

browser = None

try:
    logger.info("========== STARTING WIND MONITOR ==========")

    with sync_playwright() as p:

        browser = p.chromium.launch(headless=True)

        context = browser.new_context(
            storage_state=str(SESSION_FILE) if SESSION_FILE.exists() else None,
            viewport={"width": 1920, "height": 1080},
            accept_downloads=True
        )

        page = context.new_page()

        logger.info("Opening Fugro Metis website")

        page.goto(
            "https://metis.fugro.com",
            wait_until="domcontentloaded",
            timeout=60000
        )

        page.wait_for_timeout(5000)

        logger.info("Fugro website opened")

        
        # =====================================
        # CHECK AND REFRESH METIS LOGIN
        # =====================================

        password_field = page.locator('input[type="password"]').first
        login_success = True

        if password_field.count() > 0 and password_field.is_visible():

            logger.warning("Metis session expired. Starting automatic login.")
            login_success = False

            try:
                # Close the expired session
                context.close()

                # Create a fresh browser context
                context = browser.new_context(
                    viewport={"width": 1920, "height": 1080},
                    accept_downloads=True
                )

                page = context.new_page()

                # Retrieve credentials securely
                username = keyring.get_password(
                    "FugroMetis", "username"
                )

                password = keyring.get_password(
                    "FugroMetis", "password"
                )

                if not username or not password:
                    raise Exception(
                        "Metis credentials not found in Windows Credential Manager"
                    )

                logger.info("Opening Metis login page")

                page.goto(
                    "https://metis.fugro.com",
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                # Wait for login fields
                page.locator(
                    'input[name="login-form-username"]'
                ).wait_for(state="visible", timeout=30000)

                # Enter credentials
                page.locator(
                    'input[name="login-form-username"]'
                ).fill(username)

                page.locator(
                    'input[name="login-form-password"]'
                ).fill(password)

                # Submit login
                page.get_by_role(
                    "button",
                    name="Login",
                    exact=True
                ).click()

                logger.info("Login submitted. Waiting for Metis dashboard.")

                # Wait for successful login
                page.get_by_text(
                    "Data Dashboards",
                    exact=True
                ).wait_for(state="visible", timeout=60000)

                # Save refreshed session
                context.storage_state(path=str(SESSION_FILE))

                logger.info("Automatic Metis login successful.")

                login_success = True

            except Exception as error:

                logger.exception(
                    "Automatic Metis login failed: %s",
                    error
                )

                log_last_success()

                notify_once(
                    "LOGIN_REQUIRED",
                    "URGENT: Fugro Wind Monitor Login Failed",
                    """
                    Automatic login to Fugro Metis failed.

                    Wind monitoring could not continue.

                    Please check the Metis credentials and login status.
                    """
                )

        else:

            logger.info("No login form detected")

        # Continue monitoring only if login is successful
        if login_success:

            logger.info("Searching for Wind at 160 m")


            target = page.get_by_text(
                "Wind at 160 m",
                exact=True
            )

            for attempt in range(30):
                if target.count() > 0:
                    break

                logger.info(
                    "Checking dashboard... %s/30",
                    attempt + 1
                )

                page.wait_for_timeout(2000)

            if target.count() == 0:

                logger.error(
                    "Wind at 160 m widget not found"
                )

                logger.error(
                    "Possible session issue or dashboard loading problem"
                )

            else:

                logger.info(
                    "Wind at 160 m widget found successfully"
                )

                wind_card = page.locator(
                    ".dashboardItem"
                ).filter(
                    has_text="Wind at 160 m"
                ).first

                download_button = wind_card.get_by_title(
                    "Download Data (CSV)"
                )

                downloads = []

                page.on(
                    "download",
                    lambda download: downloads.append(download)
                )

                logger.info("Starting CSV download")

                download_button.click()

                page.wait_for_timeout(5000)

                if not downloads:

                    logger.error("CSV download failed")

                else:

                    download = downloads[0]

                    download.save_as(
                        str(CSV_FILE.resolve())
                    )

                    logger.info("CSV downloaded successfully")

                    # Read wind measurements
                    latest_time = None
                    latest_speed = None
                    latest_direction = None

                    with open(
                        CSV_FILE,
                        "r",
                        encoding="utf-8-sig"
                    ) as file:

                        reader = csv.DictReader(file)

                        next(reader, None)  # Skip units row

                        for row in reader:

                            if not row.get("Time"):
                                continue

                            timestamp = datetime.strptime(
                                row["Time"],
                                "%Y-%b-%d %H:%M:%S%z"
                            )

                            if (
                                latest_time is None
                                or timestamp > latest_time
                            ):

                                latest_time = timestamp

                                latest_speed = row[
                                    "wind_speed(altitude=160)"
                                ]

                                latest_direction = row[
                                    "wind_from_direction(altitude=160)"
                                ]

                    if latest_time is None:

                        logger.error(
                            "No wind measurements found in CSV"
                        )

                    else:

                        now = datetime.now(timezone.utc)

                        age = (
                            now - latest_time.astimezone(timezone.utc)
                        )

                        logger.info(
                            "Latest timestamp: %s",
                            latest_time
                        )

                        STATUS_FILE.write_text(
                            latest_time.strftime("%Y-%m-%d %H:%M:%S %z"),
                            encoding="utf-8"
                        )

                        logger.info(
                            "Last successful measurement saved"
                        )

                        logger.info(
                            "Wind speed: %s m/s",
                            latest_speed
                        )

                        logger.info(
                            "Wind direction: %s degrees",
                            latest_direction
                        )

                        logger.info(
                            "Wind data age: %s",
                            age
                        )

                        if age > MAX_DATA_AGE:

                            logger.error(
                                "ALERT: Wind data is older than %s minutes",
                                MONITOR_SETTINGS["data_expiry_minutes"]
                            )

                            email_sent = send_alert(
                                "WARNING: Fugro Wind Data Is Outdated",
                                f"""
                                Permitted threshold: {MONITOR_SETTINGS['data_expiry_minutes']} minutes.

                                Wind data at 160 m is outdated.

                                Latest measurement: {latest_time}
                                Wind speed: {latest_speed} m/s
                                Wind direction: {latest_direction} degrees
                                Data age: {age}

                                Please check Fugro Metis.
                                """
                            )

                            save_monitoring_record(
                                latest_time,
                                latest_speed,
                                latest_direction,
                                age,
                                "OUTDATED",
                                email_sent,
                                "Wind data is older than the permitted threshold"
                            )

                        else:

                            logger.info(
                                "OK: Wind data is up to date"
                            )

                            clear_alert_state()

                            save_monitoring_record(
                                latest_time,
                                latest_speed,
                                latest_direction,
                                age,
                                "NORMAL",
                                False,
                                "Wind data is up to date"
                            )

        logger.info("========== MONITORING COMPLETED ==========")

except Exception:

    logger.exception(
        "UNEXPECTED ERROR during wind monitoring"
    )

    


