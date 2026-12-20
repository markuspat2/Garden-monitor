# Garden Monitor

## Home Assistant integration (recommended)

`custom_components/garden_monitor` runs the whole loop inside Home Assistant. It snapshots any camera on a schedule while the grow light is on. It sends the photo, your tent sensor readings and recent summaries straight to Claude through the API. Then it turns the report into Home Assistant entities and saves photos and reports to a folder such as a NAS share.

- **Entities:** Status (good, warning or alert, with the full report as attributes), Summary, Flags, Last analyzed, Needs attention, Latest capture image
- **Action:** `garden_monitor.analyze_now`
- **Event:** `garden_monitor_report`, for notifications
- **Install:** with HACS (add this repo as a custom repository), or copy `custom_components/garden_monitor` into `/config/custom_components/`
- **Try the analysis before you have hardware:** `python tools/try_analysis.py photo.jpg`

See **[docs/home-assistant-plan.md](docs/home-assistant-plan.md)** for the full setup and testing steps. Example automations, a test camera and an ESPHome sensor config are in [`home-assistant/`](home-assistant/).

---

## Original Windows version

Everything below documents the original version: a fully local, no-cloud DIY garden monitoring system running on a Windows home server.

A USB webcam captures your garden on a schedule. Claude analyses each photo and writes a structured health report. A local web app displays the photo, report, and flag badges, and pushes browser notifications to your phone when problems are detected.

```
capture/ ──(latest.jpg)──> analysis/ ──(report.json)──> app/ ──> phone
```

---

## Components

| # | Component | What it does |
|---|-----------|-------------|
| 1 | `capture/capture.py` | Fires the webcam, saves `latest.jpg` |
| 2 | `analysis/cowork-prompt.md` | Claude analyses the image, writes `report.json` |
| 3 | `app/server.js` | Local web dashboard, live updates via SSE |
| 4 | `app/public/sw.js` + `notifications/push.js` | Web Push notifications to phone |

---

## Quick-start (fresh Windows machine)

### 1. Prerequisites

| Tool | Where to get it | Version |
|------|----------------|---------|
| Python | python.org | 3.10 + |
| Node.js | nodejs.org | 18 + |
| Claude Desktop + Cowork | anthropic.com | latest |
| USB webcam | n/a | any OpenCV-compatible |

### 2. Clone / copy the project

```powershell
# Example: adjust path to taste
cd C:\
git clone <repo-url> garden-monitor
# or just copy the folder to C:\garden-monitor
```

### 3. Create the garden data directory

```powershell
New-Item -ItemType Directory -Force C:\garden
New-Item -ItemType Directory -Force C:\garden\archive
```

### 4. Install Python dependencies

```powershell
cd C:\garden-monitor\capture
pip install -r requirements.txt
```

### 5. Install Node dependencies

```powershell
cd C:\garden-monitor\app
npm install
```

### 6. Test the webcam script

```powershell
python C:\garden-monitor\capture\capture.py
# Should create C:\garden\latest.jpg
# Check capture.log in the same folder for details
```

Pass `--camera 1` (or `2`, etc.) if camera index 0 is not your garden cam.

### 7. Start the web app

```powershell
cd C:\garden-monitor\app
node server.js
```

Open **http://localhost:3000** in your browser. You should see the dashboard (no report yet, which is fine).

To access from your phone: find your PC's local IP address (`ipconfig`) and open **http://192.168.1.X:3000**.

### 8. Set up the Cowork analysis task

Follow the instructions in `analysis/cowork-prompt.md`:

- Create a Cowork task in Claude Desktop
- Point it at `C:\garden\latest.jpg`
- Paste in the prompt from that file
- Set it to write output to `C:\garden\report.json`
- Schedule it 5 minutes after the capture task

Once Claude runs, the dashboard will automatically update and push notifications will fire if any flags are detected.

### 9. Schedule the webcam capture

Follow `capture/scheduler-setup.md` to create a Windows Task Scheduler task.

Recommended schedule: every 30 minutes starting at :00 (capture at :00/:30, analysis at :05/:35).

### 10. Enable push notifications

1. Open the dashboard on your **phone's browser** (Chrome or Firefox recommended).
2. Click **Enable Alerts**.
3. Accept the browser permission prompt.

You'll now receive a notification whenever Claude detects a flag (leaf curl, dry substrate, etc.).

---

## File layout

```
garden-monitor/
├── capture/
│   ├── capture.py           # Webcam script
│   ├── requirements.txt     # pip dependencies
│   ├── capture.log          # auto-created on first run
│   └── scheduler-setup.md   # Task Scheduler instructions
├── analysis/
│   └── cowork-prompt.md     # Cowork task config + analysis prompt
├── app/
│   ├── server.js            # Web server (Components 3 + 4)
│   ├── package.json
│   ├── vapid-keys.json      # auto-generated on first server start
│   ├── subscriptions.json   # auto-created when first browser subscribes
│   └── public/
│       ├── index.html       # Dashboard UI
│       └── sw.js            # Service worker (Web Push)
├── notifications/
│   └── push.js              # CLI tool to manually trigger notifications
└── README.md
```

Data files written at runtime (not in the repo):

```
C:\garden\
├── latest.jpg       # most recent capture (overwritten each cycle)
├── report.json      # most recent Claude analysis
└── archive\
    └── garden_YYYYMMDD_HHMMSS.jpg   # timestamped captures
```

---

## Configuration

### Webcam script

| Method | Variable | Default |
|--------|----------|---------|
| CLI arg | `--camera N` | `0` |
| CLI arg | `--output PATH` | `C:\garden\latest.jpg` |
| CLI arg | `--archive-dir PATH` | `C:\garden\archive` |
| CLI arg | `--no-archive` | archive enabled |
| Env var | `GARDEN_CAMERA` | `0` |
| Env var | `GARDEN_LATEST` | `C:\garden\latest.jpg` |
| Env var | `GARDEN_ARCHIVE` | `C:\garden\archive` |

### Web server

| Env var | Default | Purpose |
|---------|---------|---------|
| `PORT` | `3000` | HTTP port |
| `GARDEN_DIR` | `C:\garden` | Path to data directory |
| `VAPID_EMAIL` | `admin@localhost` | Contact for VAPID |
| `NOTIFY_EMAIL_TO` | (none) | Email address for fallback alerts |
| `SMTP_HOST` | `localhost` | SMTP server host |
| `SMTP_PORT` | `25` | SMTP server port |
| `SMTP_USER` | (none) | SMTP username |
| `SMTP_PASS` | (none) | SMTP password |

Set environment variables in Windows: **System Properties → Advanced → Environment Variables**.

---

## Running as a Windows service (optional)

To keep the web server running after you log out, use [NSSM](https://nssm.cc):

```powershell
# Download nssm.exe and put it on your PATH, then:
nssm install "Garden Monitor Web" node "C:\garden-monitor\app\server.js"
nssm set "Garden Monitor Web" AppDirectory "C:\garden-monitor\app"
nssm start "Garden Monitor Web"
```

---

## Email alerts (optional, off-network)

Install nodemailer and configure SMTP environment variables:

```powershell
cd C:\garden-monitor\app
npm install nodemailer
```

Set `NOTIFY_EMAIL_TO`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` as environment variables, then restart the server. An email will be sent whenever Claude flags a problem.

---

## Manual testing without a camera

1. Copy any `.jpg` to `C:\garden\latest.jpg`.
2. Create a test `C:\garden\report.json`:

```json
{
  "timestamp": "2025-06-01T12:00:00",
  "overall_status": "warning",
  "observations": ["Test observation"],
  "flags": [
    {"severity": "medium", "issue": "Dry substrate", "detail": "Top of the media looks dry."}
  ],
  "recommendations": ["Water the plants"]
}
```

3. The dashboard will update automatically within a few seconds.
4. Test push manually: `node C:\garden-monitor\notifications\push.js --test`

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `Camera index 0 could not be opened` | Try `--camera 1` or `--camera 2`; check USB connection |
| Dashboard shows "No image captured yet" | Run `capture.py` manually first |
| Dashboard shows "No report yet" | Run the Cowork task manually (see `cowork-prompt.md`) |
| Push notifications not arriving | Make sure you opened the dashboard on the phone and clicked Enable Alerts; check the browser allows notifications for the site |
| Port 3000 in use | Set `PORT=3001` (or any free port) before starting the server |
| `npm install` fails | Ensure Node 18+ is installed: `node --version` |

---

## Architecture notes

- **No cloud, no external services.** Everything runs on your LAN.
- **No Anthropic API key.** Claude access is via Claude Desktop's Cowork feature.
- **Atomic image writes.** `capture.py` writes to a `.tmp` file then renames it, so the web app never reads a half-written image.
- **SSE for live updates.** The dashboard uses Server-Sent Events so it updates instantly when `report.json` changes, with no polling.
- **Web Push without a push service.** VAPID keys are generated locally; the browser's built-in push infrastructure is used, but no third-party notification service is involved.
