# Fugro Wind Monitor

Automated monitoring system and local web dashboard for **Fugro Metis — Wind at 160 m (`Wind Time Series`)**.

It logs into `metis.fugro.com` using Playwright, downloads the latest `Wind at 160 m` CSV readings, records history in SQLite, displays a 7-day × 24-hour status dashboard at `http://127.0.0.1:5000`, and sends automated SMTP email alerts when data exceeds the configured expiry threshold (default: 240 minutes / 4 hours).

---

## Project Structure

```text
Fugro_Wind_Monitor_Source/
├── monitor_wind.py                # Automated Playwright monitor + CSV check + SMTP alerts
├── dashboard.py                   # Local Flask web dashboard & settings UI (port 5000)
├── setup_database.py              # Initializes SQLite monitoring_history database
├── requirements.txt               # Python dependencies
├── templates/
│   ├── index.html                 # 7-day × 24-hour monitoring dashboard UI
│   ├── metis_settings.html        # Fugro Metis credential configuration page
│   └── monitor_settings.html      # SMTP & threshold settings page
├── installer_files/
│   ├── Create_Monitor_Task.ps1    # Registers 30-min Windows Task Scheduler job
│   ├── Start_Fugro_Wind_Monitor.bat
│   ├── Stop_Fugro_Wind_Monitor.bat
│   ├── Fugro_Wind_Monitor.ico
│   └── Fugro_Wind_Monitor_Close.ico
├── FugroWindMonitor.spec          # PyInstaller spec for monitor_wind.py
├── FugroWindMonitorDashboard.spec # PyInstaller spec for dashboard.py
├── FugroWindMonitor.iss           # Inno Setup Windows installer script
├── Fugro_Wind_Monitor.ico
└── Fugro_Wind_Monitor_Close.ico
```

---

## Running From Source (Development)

1. **Create a virtual environment & install dependencies:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   playwright install chromium
   ```

2. **Initialize the local SQLite database:**
   ```powershell
   python setup_database.py
   ```

3. **Launch the local dashboard:**
   ```powershell
   python dashboard.py
   ```
   Open http://127.0.0.1:5000 in your browser to configure **Metis Access Settings** and **Monitoring & Email Settings**.

4. **Run a monitoring check manually:**
   ```powershell
   python monitor_wind.py
   ```

---

## End-User Installation Guide (Compiled `.exe` Release)

1. Double-click **`Fugro_Wind_Monitor_Setup.exe`** to start the installer.
2. Follow the installation wizard, clicking **Next** until installation finishes.
   - A scheduled task is automatically registered in **Windows Task Scheduler** to run every **30 minutes**.
3. Launch **Fugro Wind Monitor** from the desktop shortcut.
4. Open **Metis Access Settings** and enter your Fugro Metis login credentials.
5. Open **Monitoring & Email Settings** to configure your SMTP server and data expiry threshold.
6. Confirm the dashboard displays wind monitoring data at http://127.0.0.1:5000.

---

## Security Notes
* Fugro Metis credentials (`FugroMetis`) and SMTP passwords (`FugroSMTP`) are stored locally in **Windows Credential Manager** via `keyring`—never inside the repository.
* Runtime data (`monitor_history.db`, `session.json`, `monitor_settings.json`, logs) is stored in `%LOCALAPPDATA%\FugroWindMonitor`.
