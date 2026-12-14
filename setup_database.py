
import os
import sqlite3
from pathlib import Path

# =====================================
# USER DATA DIRECTORY
# =====================================

APP_DATA_DIR = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home()))
) / "FugroWindMonitor"

APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE = APP_DATA_DIR / "monitor_history.db"

# =====================================
# CREATE DATABASE
# =====================================

connection = sqlite3.connect(str(DATABASE))
cursor = connection.cursor()

cursor.execute("""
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

connection.commit()
connection.close()

print("Database created successfully!")
print(f"File: {DATABASE}")
