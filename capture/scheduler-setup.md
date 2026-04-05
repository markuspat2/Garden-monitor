# Windows Task Scheduler Setup — Webcam Capture

These steps configure Task Scheduler to run `capture.py` on a recurring schedule
(e.g. every 30 minutes) so a fresh garden photo is always available.

---

## Prerequisites

1. Python 3.10+ installed and on the system PATH.
2. OpenCV installed in that Python environment:
   ```
   pip install opencv-python
   ```
3. `C:\garden\` directory exists (or will be created by the script on first run).

---

## Create the Task (GUI method)

1. Open **Task Scheduler** (`taskschd.msc`).
2. Click **Create Task** (not "Basic Task").

### General tab
| Field | Value |
|-------|-------|
| Name | `Garden Monitor — Capture` |
| Description | Captures a webcam frame for the garden monitor system. |
| Run whether user is logged on or not | ✓ (if you want headless) |
| Run with highest privileges | ✓ (avoids UAC camera permission issues) |

### Triggers tab
- Click **New…**
- Begin the task: **On a schedule**
- Settings: **Daily**, repeat every **30 minutes** for **1 day**
- Enabled: ✓

### Actions tab
- Click **New…**
- Action: **Start a program**
- Program/script: `pythonw.exe` *(use `pythonw` to suppress the console window)*
  - Full path example: `C:\Users\YourName\AppData\Local\Programs\Python\Python311\pythonw.exe`
- Add arguments: `C:\garden-monitor\capture\capture.py`
- Start in: `C:\garden-monitor\capture\`

### Conditions tab
- Uncheck **Start the task only if the computer is on AC power** (optional, for laptops).

### Settings tab
- If the task is already running: **Do not start a new instance**

Click **OK** and enter your Windows password if prompted.

---

## Create the Task (PowerShell method — run as Administrator)

```powershell
$python   = "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python311\pythonw.exe"
$script   = "C:\garden-monitor\capture\capture.py"
$workDir  = "C:\garden-monitor\capture"
$taskName = "Garden Monitor - Capture"

$action  = New-ScheduledTaskAction -Execute $python -Argument $script -WorkingDirectory $workDir
$trigger = New-ScheduledTaskTrigger -RepetitionInterval (New-TimeSpan -Minutes 30) `
               -Once -At (Get-Date)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $taskName `
    -Action $action -Trigger $trigger -Settings $settings `
    -RunLevel Highest -Force
```

Adjust the Python path to match your actual installation.

---

## Verify it works

Run it manually from PowerShell:
```powershell
python C:\garden-monitor\capture\capture.py
```

Check for `C:\garden\latest.jpg` and review `capture.log` in the same folder.

---

## Environment variables (optional)

Set these in Windows System Properties → Environment Variables to override defaults
without touching the script:

| Variable | Default | Purpose |
|---|---|---|
| `GARDEN_LATEST` | `C:\garden\latest.jpg` | Path for latest image |
| `GARDEN_ARCHIVE` | `C:\garden\archive` | Archive directory |
| `GARDEN_CAMERA` | `0` | Camera index |
