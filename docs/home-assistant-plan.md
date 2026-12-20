# Home Assistant plan: from here to testing

## What I found in the original app

The original pipeline was built for a Windows server:

```
USB webcam -> capture.py (Task Scheduler) -> latest.jpg -> Cowork task -> report.json -> Node dashboard + Web Push
```

**What worked well and carried over:**

- The analysis prompt and the report schema (status, summary, observations, flags with severity, recommendations, image quality).
- The idea of capture and analysis as separate steps, with a saved archive of photos.

**What didn't fit Home Assistant:**

- **Three schedulers that had to stay in sync.** Task Scheduler ran the capture at :00 and Cowork ran the analysis at :05, so a slow capture meant Claude read an old photo.
- **The Windows machine had to be on and signed in** for Cowork to run.
- **It ran 24/7, lights off included,** so night photos would come back "unusable" and send false alerts.
- **Claude only saw the photo.** It couldn't check a hunch like condensation against an actual humidity reading.
- **The notification stack was custom** (VAPID keys, a service worker, SMTP), and the Home Assistant phone app already does all of that.
- **The docs disagreed with each other.** The README said capture every 30 minutes, but the Cowork doc said hourly. The README's test report used plain-string flags, but the prompt asks for flag objects. Both are now fixed in the original docs.

## The new path

One custom integration (`custom_components/garden_monitor`) does the whole cycle inside Home Assistant:

```
Camera entity -> snapshot -> (resize) -> Claude API with photo + sensor readings + last 3 summaries
             -> report -> entities + event + files on the NAS
```

- **Capture:** any Home Assistant camera. For example, a Tapo C110 or Reolink E1 through their built-in integrations, or an ESP32-CAM through ESPHome.
- **Analysis:** straight to the Claude API with your API key. No Windows machine or Cowork needed.
- **Grow light gate:** checks are skipped while a chosen light, switch or light sensor is off. The "Analyze now" action ignores the gate.
- **Sensors in the prompt:** temperature, humidity, reservoir level and so on are sent to Claude with each photo.
- **Trends:** the last three summaries go along with each photo, so Claude can notice stalled growth or a problem getting worse.
- **Storage:** writes `latest.jpg`, `report.json`, `history.json` and a monthly `archive/` folder to a configurable path. Point it at a NAS share for redundant storage and time-lapses.
- **Restart safe:** if the saved report is newer than the interval, restarting Home Assistant doesn't spend an API call.
- **Entities:**
  - Status (good, warning or alert, with the full report as attributes)
  - Summary
  - Flags count
  - Last analyzed
  - Needs attention (problem sensor)
  - Latest capture (image)
- **Event:** `garden_monitor_report` fires after every analysis, for notifications or anything else.
- **Bad key handling:** a rejected API key opens Home Assistant's re-authentication prompt instead of failing silently.

**Cost:** each check is one photo, resized to at most 1568 px, plus about 1,000 tokens of prompt. With a Sonnet-class model that's roughly 1 to 2 cents per check. At every 30 minutes with the lights on 16 hours, that's about 32 checks a day, or roughly 10 to 15 dollars a month. Checking hourly halves that, and a smaller model costs less. Run `tools/try_analysis.py` once and check the usage page in the Claude Console for real numbers.

The original `capture/`, `analysis/`, `app/` and `notifications/` code is unchanged. It still works on Windows and isn't used by the integration.

## Steps to testing

### Now, before any hardware (about 30 minutes)

1. **Create an API key** in the Claude Console (console.anthropic.com). Add a few dollars of credit and set a low monthly spend limit.
2. **Try the analysis on your computer** with a real photo of the tent:
   ```
   pip install aiohttp pillow
   set ANTHROPIC_API_KEY=sk-ant-...      (PowerShell: $env:ANTHROPIC_API_KEY="sk-ant-...")
   python tools/try_analysis.py tent.jpg --reading "Tent humidity=78 %" --reading "Tent temperature=79 °F"
   ```
   Tune the prompt in `analysis.py` until you're happy with the reports.
3. **Order the parts:**
   - Camera: Tapo C110 or Reolink E1.
   - The ESP32 sensor kit from the parts list.
   - A smart plug for the fan.

### Day 1 with the Green (about an hour)

4. **Set up Home Assistant** on the Green and install the Home Assistant phone app.
5. **Add the NAS share.** On the NAS, create a `garden` share with its own user. In Home Assistant, go to Settings > System > Storage > Add network storage, set Usage to **Media** and name it `garden`. It will show up as `/media/garden`.
6. **Install the integration** using one of these:
   - **HACS:** add this repo as a custom repository (type: Integration), install Garden Monitor, and restart.
   - **Manual:** copy `custom_components/garden_monitor` into `/config/custom_components/` with the Samba or File editor add-on, then restart.
7. **Test with a photo instead of a camera.** Add the camera from `home-assistant/test-camera.yaml` to `configuration.yaml`, upload a tent photo to `/media/garden_test/sample.jpg`, and restart Home Assistant.
8. **Add the integration.** Go to Settings > Devices & services > Add integration > Garden Monitor. Enter your API key, pick the test camera, and set the folder to `/media/garden`.
9. **Add the notification automation** from `home-assistant/automations.yaml`, with your phone's notify action filled in.
10. **Run Developer tools > Actions > Garden Monitor: Analyze now.** Then check four things:
    - The status sensor has a report in its attributes.
    - The Latest capture image shows the photo.
    - `latest.jpg` and `report.json` appear on the NAS.
    - The notification reaches your phone. The test photo may come back "good", which sends nothing. To test the notification, use a photo with an obvious problem, like yellow leaves.

### When the parts arrive

11. **Camera:**
    - Set up the Tapo or Reolink in its own app first. For Tapo, enable "Camera account" so it can stream locally.
    - Add it in Home Assistant.
    - Change the integration's camera: delete the test entry and add a new one with the real camera.
12. **Sensors:**
    - Flash the ESP32 with `home-assistant/esphome-tent-sensors.yaml` through the ESPHome add-on.
    - Add the board in Home Assistant.
    - In Garden Monitor's Configure screen, pick the temperature, humidity and reservoir sensors, and set the light sensor as the grow light gate. The default threshold is 50 lux. A grow light reads far above that, so the default works unless the room light alone crosses it.
13. **Fan:** add the smart plug and enable the humidity fan automations. Change `sensor.tent_humidity` and `switch.tent_exhaust_fan` in them if your entity IDs differ.
14. **Run it for a week at every 30 minutes.** Read the reports against what you see in the tent, then adjust the prompt and the flag thresholds.

## Troubleshooting

| What you see | What to check |
|---|---|
| Status is unavailable and nothing has run | The grow light gate is off. See the `skipped_reason` attribute on the Status sensor, or run Analyze now. |
| "Could not get a snapshot" in the logs | The camera entity is offline. Home Assistant retries on the next interval. |
| Garden Monitor asks you to re-authenticate under Devices & services | The API key was rejected. Enter a new one there. |
| "reply was not valid JSON" in the logs | Claude didn't follow the format. This is rare, and the next check usually works. If it repeats, check the prompt changes in `analysis.py`. |
| No files on the NAS | "Could not save garden files" in the logs means the folder isn't writable. Check that the network storage is mounted and that the folder path starts with `/media/`. |

Logs are under Settings > System > Logs. Search for `garden_monitor`.

## Developing

```
pip install -r requirements_test.txt
pytest
```

The tests run the integration inside a real Home Assistant test instance, with the camera and the Claude API mocked. They cover:

- the config flow
- a full capture and analysis cycle
- the grow light gate
- restart reuse
- a rejected key
- an offline camera

GitHub Actions runs them on every pull request.
