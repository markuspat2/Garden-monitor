"""End-to-end tests inside a Home Assistant test instance (camera and Claude are mocked)."""

import json
import os
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.components.camera import Image
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.garden_monitor.analysis import API_URL, MODELS_URL
from custom_components.garden_monitor.const import (
    CONF_API_KEY,
    CONF_ARCHIVE,
    CONF_CAMERA,
    CONF_INTERVAL,
    CONF_LIGHT_ENTITY,
    CONF_LIGHT_THRESHOLD,
    CONF_MODEL,
    CONF_SENSORS,
    CONF_STORAGE_DIR,
    DOMAIN,
    EVENT_REPORT,
)

GET_IMAGE = "custom_components.garden_monitor.coordinator.async_get_image"

REPORT = {
    "overall_status": "good",
    "summary": "Lower leaves yellowing and the tent is humid.",
    "observations": ["Condensation on tent walls"],
    "flags": [{"severity": "medium", "issue": "Lower leaf yellowing", "detail": "Tips yellow"}],
    "recommendations": ["Check EC"],
    "image_quality": "good",
    "image_notes": "",
}

def claude_reply(report: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(report)}]}

def entry_data(tmp_path, **extra) -> dict:
    return {
        CONF_API_KEY: "sk-test",
        CONF_CAMERA: "camera.tent",
        CONF_INTERVAL: 30,
        CONF_MODEL: "claude-sonnet-5-5",
        CONF_STORAGE_DIR: str(tmp_path / "garden"),
        CONF_ARCHIVE: True,
        CONF_LIGHT_THRESHOLD: 50,
        CONF_SENSORS: ["sensor.tent_humidity"],
        **extra,
    }

async def test_config_flow_creates_entry(hass: HomeAssistant, aioclient_mock, tmp_path):
    aioclient_mock.get(MODELS_URL, json={"data": []})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.garden_monitor.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], entry_data(tmp_path)
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_CAMERA] == "camera.tent"

async def test_config_flow_bad_key(hass: HomeAssistant, aioclient_mock, tmp_path):
    aioclient_mock.get(MODELS_URL, status=401)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], entry_data(tmp_path))
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

async def test_full_cycle(hass: HomeAssistant, aioclient_mock, tmp_path, jpeg_bytes):
    hass.states.async_set(
        "sensor.tent_humidity", "78", {"unit_of_measurement": "%", "friendly_name": "Tent humidity"}
    )
    aioclient_mock.post(API_URL, json=claude_reply(REPORT))
    events = []
    hass.bus.async_listen(EVENT_REPORT, events.append)

    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(tmp_path), unique_id="camera.tent")
    entry.add_to_hass(hass)
    with patch(GET_IMAGE, return_value=Image("image/jpeg", jpeg_bytes)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    # Medium flag raises the model's "good" to "warning".
    status = hass.states.get("sensor.garden_monitor_status")
    assert status.state == "warning"
    assert status.attributes["sensor_readings"] == {"Tent humidity": "78 %"}
    assert hass.states.get("binary_sensor.garden_monitor_needs_attention").state == "on"
    assert hass.states.get("sensor.garden_monitor_flags").state == "1"
    assert hass.states.get("image.garden_monitor_latest_capture") is not None
    assert len(events) == 1

    # The request carried the downscaled photo and the sensor reading.
    sent = aioclient_mock.mock_calls[-1][2]
    assert sent["messages"][0]["content"][0]["type"] == "image"
    assert "Tent humidity: 78 %" in sent["messages"][0]["content"][1]["text"]

    # Files landed in the storage folder, archive included.
    garden = tmp_path / "garden"
    assert (garden / "latest.jpg").read_bytes() == jpeg_bytes
    assert json.loads((garden / "report.json").read_text())["overall_status"] == "warning"
    archived = [f for _, _, files in os.walk(garden / "archive") for f in files]
    assert any(f.endswith(".jpg") for f in archived) and any(f.endswith(".json") for f in archived)

async def test_light_off_skips_until_forced(
    hass: HomeAssistant, aioclient_mock, tmp_path, jpeg_bytes
):
    hass.states.async_set("switch.grow_light", "off")
    aioclient_mock.post(API_URL, json=claude_reply({**REPORT, "flags": []}))
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=entry_data(tmp_path, **{CONF_LIGHT_ENTITY: "switch.grow_light"}),
        unique_id="camera.tent",
    )
    entry.add_to_hass(hass)
    with patch(GET_IMAGE, return_value=Image("image/jpeg", jpeg_bytes)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert aioclient_mock.call_count == 0
        assert hass.states.get("sensor.garden_monitor_status").state == "unavailable"

        await hass.services.async_call(DOMAIN, "analyze_now", {}, blocking=True)
        await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1
    assert hass.states.get("sensor.garden_monitor_status").state == "good"

async def test_restart_reuses_recent_report(
    hass: HomeAssistant, aioclient_mock, tmp_path, jpeg_bytes
):
    aioclient_mock.post(API_URL, json=claude_reply(REPORT))
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(tmp_path), unique_id="camera.tent")
    entry.add_to_hass(hass)
    with patch(GET_IMAGE, return_value=Image("image/jpeg", jpeg_bytes)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1  # reload did not spend another API call
    assert hass.states.get("sensor.garden_monitor_status").state == "warning"

async def test_rejected_key_starts_reauth(
    hass: HomeAssistant, aioclient_mock, tmp_path, jpeg_bytes
):
    aioclient_mock.post(API_URL, status=401)
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(tmp_path), unique_id="camera.tent")
    entry.add_to_hass(hass)
    with patch(GET_IMAGE, return_value=Image("image/jpeg", jpeg_bytes)):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)

async def test_camera_failure_retries(hass: HomeAssistant, aioclient_mock, tmp_path):
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(tmp_path), unique_id="camera.tent")
    entry.add_to_hass(hass)
    with patch(GET_IMAGE, side_effect=HomeAssistantError("offline")):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert aioclient_mock.call_count == 0
