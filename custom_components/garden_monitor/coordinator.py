"""Coordinator: snapshot the camera, ask Claude, save the results."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.camera import async_get_image
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .analysis import (
    AnalysisError,
    AuthError,
    build_request,
    build_user_text,
    call_claude,
    parse_report,
    prepare_image,
)
from .const import (
    CONF_API_KEY,
    CONF_ARCHIVE,
    CONF_CAMERA,
    CONF_INTERVAL,
    CONF_LIGHT_ENTITY,
    CONF_LIGHT_THRESHOLD,
    CONF_MODEL,
    CONF_SENSORS,
    CONF_STORAGE_DIR,
    DEFAULT_ARCHIVE,
    DEFAULT_INTERVAL,
    DEFAULT_LIGHT_THRESHOLD,
    DEFAULT_MODEL,
    DEFAULT_STORAGE_DIR,
    DOMAIN,
    EVENT_REPORT,
)

_LOGGER = logging.getLogger(__name__)

HISTORY_LEN = 3
LATEST_IMAGE = "latest.jpg"
LATEST_REPORT = "report.json"
HISTORY_FILE = "history.json"


@dataclass
class GardenData:
    """What the entities read."""

    report: dict[str, Any] | None = None
    image: bytes | None = None
    image_time: datetime | None = None
    skipped_reason: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)


def merged_config(entry: ConfigEntry) -> dict[str, Any]:
    return {**entry.data, **entry.options}


class GardenCoordinator(DataUpdateCoordinator[GardenData]):
    """Runs one capture + analysis cycle per update interval."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.conf = merged_config(entry)
        minutes = int(self.conf.get(CONF_INTERVAL, DEFAULT_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=minutes),
        )
        self.storage_dir: str = self.conf.get(CONF_STORAGE_DIR) or DEFAULT_STORAGE_DIR

    # ---------------------------------------------------------------- startup
    async def async_load_saved(self) -> None:
        """Load the last report from disk so a restart doesn't spend an API call."""
        saved = await self.hass.async_add_executor_job(self._read_saved)
        if saved is None:
            return
        data, analyzed = saved
        self.data = data
        age = dt_util.utcnow() - analyzed
        if age < self.update_interval:
            self._skip_first = True

    _skip_first = False

    def _read_saved(self) -> tuple[GardenData, datetime] | None:
        report_path = os.path.join(self.storage_dir, LATEST_REPORT)
        image_path = os.path.join(self.storage_dir, LATEST_IMAGE)
        try:
            with open(report_path, encoding="utf-8") as fh:
                report = json.load(fh)
            analyzed = dt_util.parse_datetime(report.get("analyzed_at", ""))
            if analyzed is None:
                return None
            image = None
            if os.path.exists(image_path):
                with open(image_path, "rb") as fh:
                    image = fh.read()
            history: list[dict[str, Any]] = []
            history_path = os.path.join(self.storage_dir, HISTORY_FILE)
            if os.path.exists(history_path):
                with open(history_path, encoding="utf-8") as fh:
                    history = json.load(fh)[-HISTORY_LEN:]
        except (OSError, ValueError) as err:
            _LOGGER.debug("No saved report loaded: %s", err)
            return None
        return GardenData(report, image, analyzed, None, history), analyzed

    # ---------------------------------------------------------------- updates
    async def _async_update_data(self) -> GardenData:
        if self._skip_first and self.data is not None:
            self._skip_first = False
            return self.data
        return await self._run(force=False)

    async def async_analyze_now(self) -> None:
        """Run a cycle immediately, ignoring the grow-light check."""
        try:
            data = await self._run(force=True)
        except ConfigEntryAuthFailed:
            self.entry.async_start_reauth(self.hass)
            raise HomeAssistantError("The Claude API key was rejected") from None
        except UpdateFailed as err:
            raise HomeAssistantError(str(err)) from err
        self.async_set_updated_data(data)

    def _light_is_off(self) -> str | None:
        entity_id = self.conf.get(CONF_LIGHT_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return None  # can't tell: run anyway rather than silently stop
        if state.domain == "sensor":
            try:
                lux = float(state.state)
            except ValueError:
                return None
            threshold = float(self.conf.get(CONF_LIGHT_THRESHOLD, DEFAULT_LIGHT_THRESHOLD))
            return None if lux >= threshold else f"Grow light off ({lux:g} below {threshold:g})"
        return None if state.state == "on" else "Grow light off"

    def _sensor_readings(self) -> dict[str, str]:
        readings: dict[str, str] = {}
        for entity_id in self.conf.get(CONF_SENSORS) or []:
            state = self.hass.states.get(entity_id)
            if state is None or state.state in ("unknown", "unavailable"):
                continue
            name = state.attributes.get("friendly_name", entity_id)
            unit = state.attributes.get("unit_of_measurement", "")
            readings[name] = f"{state.state} {unit}".strip()
        return readings

    async def _run(self, force: bool) -> GardenData:
        previous = self.data or GardenData()
        if not force and (reason := self._light_is_off()):
            _LOGGER.debug("Skipping analysis: %s", reason)
            return replace(previous, skipped_reason=reason)

        camera = self.conf[CONF_CAMERA]
        try:
            snapshot = await async_get_image(self.hass, camera, timeout=20)
        except HomeAssistantError as err:
            raise UpdateFailed(f"Could not get a snapshot from {camera}: {err}") from err

        now = dt_util.utcnow()
        small = await self.hass.async_add_executor_job(prepare_image, snapshot.content)
        text = build_user_text(self._sensor_readings(), previous.history, now)
        payload = build_request(self.conf.get(CONF_MODEL) or DEFAULT_MODEL, small, text)

        session = async_get_clientsession(self.hass)
        try:
            reply = await call_claude(session, self.conf[CONF_API_KEY], payload)
            report = parse_report(reply, now)
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AnalysisError as err:
            raise UpdateFailed(str(err)) from err

        report["sensor_readings"] = self._sensor_readings()
        history = (previous.history + [_history_item(report)])[-HISTORY_LEN:]
        await self.hass.async_add_executor_job(
            self._save, snapshot.content, report, history, now
        )
        self.hass.bus.async_fire(
            EVENT_REPORT, {"config_entry_id": self.entry.entry_id, **report}
        )
        _LOGGER.info("Garden report: %s - %s", report["overall_status"], report["summary"])
        return GardenData(report, snapshot.content, now, None, history)

    # ---------------------------------------------------------------- storage
    def _save(
        self, image: bytes, report: dict[str, Any], history: list[dict[str, Any]], now: datetime
    ) -> None:
        """Write latest files and the archive. Failures are logged, not fatal."""
        try:
            os.makedirs(self.storage_dir, exist_ok=True)
            _atomic_write(os.path.join(self.storage_dir, LATEST_IMAGE), image)
            report_bytes = json.dumps(report, indent=2).encode()
            _atomic_write(os.path.join(self.storage_dir, LATEST_REPORT), report_bytes)
            _atomic_write(
                os.path.join(self.storage_dir, HISTORY_FILE), json.dumps(history).encode()
            )
            if self.conf.get(CONF_ARCHIVE, DEFAULT_ARCHIVE):
                archive = os.path.join(self.storage_dir, "archive", now.strftime("%Y-%m"))
                os.makedirs(archive, exist_ok=True)
                stamp = dt_util.as_local(now).strftime("garden_%Y%m%d_%H%M%S")
                _atomic_write(os.path.join(archive, f"{stamp}.jpg"), image)
                _atomic_write(os.path.join(archive, f"{stamp}.json"), report_bytes)
        except OSError as err:
            _LOGGER.warning("Could not save garden files to %s: %s", self.storage_dir, err)


def _history_item(report: dict[str, Any]) -> dict[str, Any]:
    return {k: report[k] for k in ("analyzed_at", "overall_status", "summary")}


def _atomic_write(path: str, data: bytes) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
