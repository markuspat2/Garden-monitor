"""Claude analysis for Garden Monitor.

This module has no Home Assistant imports so it can be unit tested and run
from the command line (see tools/try_analysis.py).
"""

from __future__ import annotations

import base64
import io
import json
import re
from datetime import datetime, timezone
from typing import Any

API_URL = "https://api.anthropic.com/v1/messages"
MODELS_URL = "https://api.anthropic.com/v1/models"
API_VERSION = "2023-06-01"
MAX_IMAGE_EDGE = 1568  # larger images are downscaled by the API anyway
MAX_TOKENS = 1500

STATUS_RANK = {"good": 0, "warning": 1, "alert": 2}
SEVERITY_TO_STATUS = {"low": "good", "medium": "warning", "high": "alert"}

SYSTEM_PROMPT = """You are a hydroponic garden monitor assistant. Your job is to analyze a \
camera snapshot of an indoor basement hydroponic garden and produce a structured health report.

CONTEXT:
- This is an indoor basement grow tent (4x4) running a hybrid hydroponic system
- Plants may include tomatoes, peppers, leafy greens, herbs, and strawberries
- Ambient temperature runs 60-65°F baseline; tent environment is warmer
- Lighting is LED grow light (Mars Hydro TSW2000)
- System uses RDWC for tomatoes/peppers; Kratky totes for greens and herbs
- You may be given live sensor readings and summaries of recent reports. Use the readings
  to confirm or rule out what the photo suggests (for example condensation plus high
  humidity), and use recent reports to spot stalled growth or worsening trends.

ANALYZE:
PLANT HEALTH: leaf color (yellowing, browning, dark green, pale); leaf texture or curl
(wilting, cupping, crispy edges); stem condition (leggy, strong, purple tint); visible new
growth; any spots, mold, or unusual markings.
ENVIRONMENT: standing water or flooding; dry or cracked substrate; condensation on tent
walls; light coverage and stretching toward the light; sensor readings out of a healthy range.

RAISE A FLAG for: yellowing leaves; leaf curl or wilt; brown tips or edges; mold or white
powder; leggy/stretching growth; visible pests or damage; flooding or pump failure signs;
no visible new growth over multiple reports; sensor readings that indicate a problem
(for example humidity above 75%, temperature above 85°F, or a low reservoir).

OUTPUT: respond with ONLY a JSON object, no preamble and no code fences, using this schema:
{
  "overall_status": "good | warning | alert",
  "summary": "One sentence plain English summary",
  "observations": ["..."],
  "flags": [{"severity": "low | medium | high", "issue": "Short issue label", "detail": "One sentence"}],
  "recommendations": ["..."],
  "image_quality": "good | poor | unusable",
  "image_notes": "Note if image was too dark, blurry, or obstructed"
}

RULES:
- If the image is too dark or blurry to assess, set overall_status to "warning",
  image_quality to "poor" or "unusable", and explain in image_notes
- If no plants are visible, set overall_status to "alert" and flag it
- Never invent observations; only report what is visible or measured
- Keep observations factual and recommendations actionable
- overall_status is "alert" if any high severity flag exists, "warning" if any medium
  flag exists, otherwise "good"
"""


class AnalysisError(Exception):
    """The analysis call failed or returned something unusable."""


class AuthError(AnalysisError):
    """The API key was rejected."""


def prepare_image(data: bytes, max_edge: int = MAX_IMAGE_EDGE) -> bytes:
    """Downscale and re-encode as JPEG to keep API cost down. Falls back to input."""
    try:
        from PIL import Image  # Pillow ships with Home Assistant
    except ImportError:
        return data
    try:
        with Image.open(io.BytesIO(data)) as img:
            img = img.convert("RGB")
            if max(img.size) > max_edge:
                img.thumbnail((max_edge, max_edge))
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=85)
            return out.getvalue()
    except Exception:  # noqa: BLE001 - any decode issue: send the original
        return data


def build_user_text(
    readings: dict[str, str] | None = None,
    history: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> str:
    """Text that accompanies the image."""
    now = now or datetime.now(timezone.utc)
    lines = [f"Snapshot taken at {now.isoformat(timespec='seconds')}."]
    if readings:
        lines.append("\nCurrent sensor readings:")
        lines += [f"- {name}: {value}" for name, value in readings.items()]
    else:
        lines.append("\nNo sensor readings are available.")
    if history:
        lines.append("\nRecent reports (oldest first):")
        for item in history:
            lines.append(
                f"- {item.get('analyzed_at', '?')}: {item.get('overall_status', '?')}"
                f" - {item.get('summary', '')}"
            )
    lines.append("\nAnalyze the attached photo and return the JSON report.")
    return "\n".join(lines)


def build_request(model: str, image: bytes, text: str) -> dict[str, Any]:
    """Messages API payload."""
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": base64.b64encode(image).decode("ascii"),
                        },
                    },
                    {"type": "text", "text": text},
                ],
            }
        ],
    }


def _timeout(seconds: int):
    import aiohttp

    return aiohttp.ClientTimeout(total=seconds)


def headers(api_key: str) -> dict[str, str]:
    return {
        "x-api-key": api_key,
        "anthropic-version": API_VERSION,
        "content-type": "application/json",
    }


async def call_claude(session, api_key: str, payload: dict[str, Any]) -> str:
    """POST to the Messages API with an aiohttp session; return the text reply."""
    try:
        async with session.post(
            API_URL, json=payload, headers=headers(api_key), timeout=_timeout(120)
        ) as resp:
            body = await resp.text()
            if resp.status in (401, 403):
                raise AuthError(f"API key rejected ({resp.status})")
            if resp.status != 200:
                raise AnalysisError(f"API error {resp.status}: {body[:300]}")
    except AnalysisError:
        raise
    except Exception as err:  # network errors, timeouts
        raise AnalysisError(f"Could not reach the Claude API: {err}") from err
    data = json.loads(body)
    text = "".join(
        block.get("text", "") for block in data.get("content", []) if block.get("type") == "text"
    )
    if not text.strip():
        raise AnalysisError("Claude returned an empty reply")
    return text


async def validate_key(session, api_key: str) -> None:
    """Raise AuthError/AnalysisError if the key can't be used."""
    try:
        async with session.get(MODELS_URL, headers=headers(api_key), timeout=_timeout(20)) as resp:
            if resp.status in (401, 403):
                raise AuthError("API key rejected")
            if resp.status != 200:
                raise AnalysisError(f"API error {resp.status}")
    except AnalysisError:
        raise
    except Exception as err:
        raise AnalysisError(f"Could not reach the Claude API: {err}") from err


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise AnalysisError("No JSON object in Claude's reply")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as err:
        raise AnalysisError(f"Claude's reply was not valid JSON: {err}") from err
    if not isinstance(data, dict):
        raise AnalysisError("Claude's reply was not a JSON object")
    return data


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value if str(v).strip()]


def _normalize_flag(flag: Any) -> dict[str, str]:
    if isinstance(flag, dict):
        severity = str(flag.get("severity", "medium")).lower()
        return {
            "severity": severity if severity in SEVERITY_TO_STATUS else "medium",
            "issue": str(flag.get("issue", "Unlabelled issue")),
            "detail": str(flag.get("detail", "")),
        }
    return {"severity": "medium", "issue": str(flag), "detail": ""}


def parse_report(text: str, now: datetime | None = None) -> dict[str, Any]:
    """Parse and normalize Claude's reply into a report dict."""
    raw = _extract_json(text)
    flags = [_normalize_flag(f) for f in (raw.get("flags") or [])]
    quality = str(raw.get("image_quality", "good")).lower()
    if quality not in ("good", "poor", "unusable"):
        quality = "good"

    # Status is never lower than what the flags and image quality imply.
    status = str(raw.get("overall_status", "good")).lower()
    if status not in STATUS_RANK:
        status = "warning"
    implied = [SEVERITY_TO_STATUS[f["severity"]] for f in flags]
    if quality != "good":
        implied.append("warning")
    for candidate in implied:
        if STATUS_RANK[candidate] > STATUS_RANK[status]:
            status = candidate

    return {
        "analyzed_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "overall_status": status,
        "summary": str(raw.get("summary", "")).strip(),
        "observations": _as_list(raw.get("observations")),
        "flags": flags,
        "recommendations": _as_list(raw.get("recommendations")),
        "image_quality": quality,
        "image_notes": str(raw.get("image_notes", "") or ""),
    }
