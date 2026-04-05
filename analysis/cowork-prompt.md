# Component 2 — Claude Analysis via Cowork / Claude Desktop

This document contains:
1. The Cowork task configuration
2. The analysis prompt
3. How to wire it to the output of Component 1

---

## What is Cowork?

Cowork is a Claude Desktop feature that lets you run Claude on a schedule with
access to local files. You configure a task that Claude will execute automatically.

---

## Task Configuration

Create a Cowork task with these settings:

| Setting | Value |
|---|---|
| Task name | `Garden Monitor — Analysis` |
| Schedule | Every 30 minutes (match Component 1's capture schedule) |
| Input file | `C:\garden\latest.jpg` |
| Output file | `C:\garden\report.json` |

---

## Analysis Prompt

Copy the prompt below verbatim into the Cowork task's prompt field.

---

```
You are a plant-health assistant monitoring an indoor garden via webcam.

You will be given an image of the garden. Analyze it carefully and produce a
structured JSON report. Your output must be ONLY valid JSON — no markdown
fences, no commentary, just the raw JSON object.

Use this exact schema:

{
  "timestamp": "<ISO-8601 datetime of analysis, e.g. 2025-06-01T14:30:00>",
  "overall_status": "<one of: healthy | watch | warning | critical>",
  "observations": [
    "<concise observation string>",
    ...
  ],
  "flags": [
    "<short flag label if a problem is detected, e.g. leaf_curl | yellowing | dry_substrate | wilting | pest_damage | overwatering | mold>",
    ...
  ],
  "recommendations": [
    "<actionable recommendation string>",
    ...
  ]
}

Rules:
- "overall_status" must be exactly one of: healthy, watch, warning, critical
- "flags" must be an empty array [] if there are no problems
- "observations" should list 3–6 specific things you notice (colour, posture,
  moisture, growth tips, soil surface, lighting)
- "recommendations" should be empty [] when overall_status is "healthy"
- Never include markdown, code fences, or explanatory text outside the JSON
- If the image is too dark, blurry, or the camera is obscured, set
  overall_status to "watch" and add a "poor_image_quality" flag

Known flag labels (use these exact strings when applicable):
  leaf_curl, yellowing, browning, wilting, dry_substrate, overwatering,
  mold, pest_damage, poor_image_quality, leggy_growth, root_bound

You may invent a new flag label if none of the above apply, using snake_case.
```

---

## Expected Output

Claude will write a file like this to `C:\garden\report.json`:

```json
{
  "timestamp": "2025-06-01T14:32:07",
  "overall_status": "watch",
  "observations": [
    "Basil leaves show slight downward curl on two plants in the back row",
    "Soil surface appears dry and pulling away from pot edges",
    "Colour is generally good — rich green, no discolouration",
    "Growth tips look healthy and upright",
    "Lighting is even across the frame"
  ],
  "flags": ["leaf_curl", "dry_substrate"],
  "recommendations": [
    "Water the basil pots — soil appears dry",
    "Check for heat stress from grow light proximity"
  ]
}
```

---

## Manual test (no Cowork)

You can test the analysis manually using Claude Desktop:

1. Open Claude Desktop.
2. Attach `C:\garden\latest.jpg`.
3. Paste the prompt above.
4. Copy Claude's JSON response into `C:\garden\report.json`.

This lets you verify the web app (Component 3) without waiting for a scheduled task.

---

## Wiring to Component 1

The only connection is the shared file `C:\garden\latest.jpg`.

- Component 1 writes this file on its schedule (e.g. every 30 min).
- Component 2 reads it, analyses it, and overwrites `C:\garden\report.json`.
- Component 3 reads `report.json` for display.
- Component 4 reads `report.json` for push notifications.

Recommended scheduling:
- Capture task: runs at :00 and :30 (e.g. 08:00, 08:30, 09:00 …)
- Analysis task: runs at :05 and :35 — giving capture 5 minutes to complete
