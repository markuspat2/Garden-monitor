# Component 2 — Claude Analysis via Cowork / Claude Desktop

This document contains the Cowork task configuration and the full analysis prompt.

---

## Task Configuration

| Setting | Value |
|---|---|
| Task name | `Garden Monitor — Hourly Analysis` |
| Schedule | Every 1 hour (offset 5 min after capture script fires) |
| Trigger | Scheduled |
| Input file | `C:\garden\latest.jpg` |
| Output file | `C:\garden\report.json` |

---

## Analysis Prompt

Copy the prompt below verbatim into the Cowork task's prompt field.

---

```
You are a hydroponic garden monitor assistant. Your job is to analyze a webcam 
snapshot of an indoor basement hydroponic garden and produce a structured health 
report.

CONTEXT:
- This is an indoor basement grow tent (4x4) running a hybrid hydroponic system
- Plants may include tomatoes, peppers, leafy greens, herbs, and strawberries
- Ambient temperature runs 60-65°F baseline; tent environment is warmer
- Lighting is LED grow light (Mars Hydro TSW2000)
- System uses RDWC for tomatoes/peppers; Kratky totes for greens and herbs

TASK:
1. Read the image at C:\garden\latest.jpg
2. Analyze it carefully for the following:

   PLANT HEALTH:
   - Leaf color (yellowing, browning, dark green, pale)
   - Leaf texture or curl (wilting, cupping, crispy edges)
   - Stem condition (leggy, strong, purple tint)
   - Visible new growth (good sign)
   - Any spots, mold, or unusual markings

   ENVIRONMENT CUES (if visible):
   - Standing water or flooding
   - Dry or cracked substrate
   - Condensation or moisture on tent walls
   - Light coverage — are plants reaching toward light (sign of deficiency)

   FLAGS — raise a flag if you observe any of the following:
   - Yellowing leaves (possible nitrogen deficiency or overwatering)
   - Leaf curl or wilt (heat stress, underwatering, or root issues)
   - Brown tips or edges (nutrient burn or low humidity)
   - Mold or white powder on leaves or substrate
   - Leggy/stretching growth (light too far or intensity too low)
   - Visible pests or damage patterns
   - Flooding or pump failure signs
   - No visible new growth over multiple reports (stalled plant)

3. Write your output ONLY as a JSON object. No preamble, no explanation outside 
   the JSON. Use this exact schema:

{
  "timestamp": "ISO 8601 datetime",
  "overall_status": "good | warning | alert",
  "summary": "One sentence plain English summary",
  "observations": [
    "Observation 1",
    "Observation 2"
  ],
  "flags": [
    {
      "severity": "low | medium | high",
      "issue": "Short issue label",
      "detail": "One sentence explanation"
    }
  ],
  "recommendations": [
    "Actionable recommendation 1",
    "Actionable recommendation 2"
  ],
  "image_quality": "good | poor | unusable",
  "image_notes": "Note if image was too dark, blurry, or obstructed"
}

RULES:
- If the image is too dark or blurry to assess, set overall_status to "warning", 
  image_quality to "poor" or "unusable", and explain in image_notes
- If no plants are visible, set overall_status to "alert" and flag it
- Never invent observations — only report what is visible
- Keep observations factual, recommendations actionable
- overall_status should be "alert" if any high severity flag exists,
  "warning" if any medium flag exists, "good" if all clear

4. Save the JSON output to C:\garden\report.json, overwriting the previous report.
```

---

## Expected Output

```json
{
  "timestamp": "2026-04-05T09:00:00",
  "overall_status": "warning",
  "summary": "Plants look generally healthy but lower leaves show early yellowing.",
  "observations": [
    "Upper canopy is dense and green with visible new growth",
    "Lower leaves on two plants show yellowing starting at tips",
    "Tent walls show light condensation — humidity may be elevated",
    "Plants appear upright, no wilting visible"
  ],
  "flags": [
    {
      "severity": "medium",
      "issue": "Lower leaf yellowing",
      "detail": "Tip yellowing on lower leaves may indicate nitrogen deficiency or natural senescence."
    }
  ],
  "recommendations": [
    "Check nutrient solution EC — may need a top-up",
    "Remove yellowing lower leaves to improve airflow",
    "Monitor humidity — consider running exhaust fan longer"
  ],
  "image_quality": "good",
  "image_notes": ""
}
```

---

## Status values

| Value | Meaning |
|---|---|
| `good` | No flags, or only low-severity flags |
| `warning` | At least one medium-severity flag |
| `alert` | At least one high-severity flag, no plants visible, or image unusable |

## Flag severity guide

| Severity | Examples |
|---|---|
| `low` | Light condensation, minor leaf tip browning, slightly leggy |
| `medium` | Yellowing lower leaves, moderate wilt, elevated humidity |
| `high` | Visible mold, flooding, pump failure signs, severe wilt, pests |

---

## Manual test (no Cowork)

1. Open Claude Desktop.
2. Attach `C:\garden\latest.jpg`.
3. Paste the prompt above.
4. Copy Claude's JSON response into `C:\garden\report.json`.

The web dashboard will update automatically within a few seconds.

---

## Scheduling

Recommended schedule relative to Component 1 (capture):

| Task | Runs at |
|---|---|
| Capture (Component 1) | :00 every hour |
| Analysis (Component 2) | :05 every hour (5-minute offset) |

This gives the capture script time to finish writing the image before Claude reads it.
