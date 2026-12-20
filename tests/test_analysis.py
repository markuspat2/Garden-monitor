"""Unit tests for the Home Assistant-free analysis module."""

import base64
import io
import json
from datetime import datetime, timezone

import pytest
from PIL import Image

from custom_components.garden_monitor.analysis import (
    AnalysisError,
    build_request,
    build_user_text,
    parse_report,
    prepare_image,
)

NOW = datetime(2027, 1, 10, 15, 0, tzinfo=timezone.utc)


def test_parse_clean_json():
    reply = json.dumps(
        {
            "overall_status": "good",
            "summary": "Healthy canopy.",
            "observations": ["Dense green growth"],
            "flags": [],
            "recommendations": [],
            "image_quality": "good",
            "image_notes": "",
        }
    )
    report = parse_report(reply, NOW)
    assert report["overall_status"] == "good"
    assert report["analyzed_at"] == "2027-01-10T15:00:00+00:00"
    assert report["observations"] == ["Dense green growth"]


def test_parse_code_fence_and_preamble():
    reply = 'Here you go:\n```json\n{"overall_status": "good", "summary": "ok"}\n```'
    assert parse_report(reply, NOW)["summary"] == "ok"


def test_status_raised_to_match_flags():
    reply = json.dumps(
        {
            "overall_status": "good",
            "flags": [{"severity": "high", "issue": "Mold", "detail": "White powder"}],
        }
    )
    assert parse_report(reply, NOW)["overall_status"] == "alert"


def test_string_flags_and_bad_values_normalized():
    reply = json.dumps(
        {"overall_status": "weird", "flags": ["dry_substrate"], "image_quality": "meh"}
    )
    report = parse_report(reply, NOW)
    assert report["flags"] == [{"severity": "medium", "issue": "dry_substrate", "detail": ""}]
    assert report["overall_status"] == "warning"
    assert report["image_quality"] == "good"


def test_poor_image_is_at_least_warning():
    reply = json.dumps({"overall_status": "good", "image_quality": "poor"})
    assert parse_report(reply, NOW)["overall_status"] == "warning"


def test_no_json_raises():
    with pytest.raises(AnalysisError):
        parse_report("I could not see the image.", NOW)


def test_prepare_image_downscales(jpeg_bytes):
    small = prepare_image(jpeg_bytes)
    with Image.open(io.BytesIO(small)) as img:
        assert max(img.size) == 1568


def test_prepare_image_passes_through_garbage():
    assert prepare_image(b"not an image") == b"not an image"


def test_user_text_includes_readings_and_history():
    text = build_user_text(
        {"Tent humidity": "78 %", "Tent temperature": "79 °F"},
        [{"analyzed_at": "2027-01-10T14:30:00+00:00", "overall_status": "good", "summary": "Fine"}],
        NOW,
    )
    assert "Tent humidity: 78 %" in text
    assert "good - Fine" in text


def test_build_request_shape():
    payload = build_request("claude-sonnet-5-5", b"\xff\xd8abc", "hello")
    content = payload["messages"][0]["content"]
    assert content[0]["source"]["media_type"] == "image/jpeg"
    assert base64.b64decode(content[0]["source"]["data"]) == b"\xff\xd8abc"
    assert content[1]["text"] == "hello"
    assert "JSON" in payload["system"]
