"""Test setup: load custom_components from this repo."""

import io

import pytest
from PIL import Image

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (3000, 2000), (40, 140, 60)).save(buf, format="JPEG")
    return buf.getvalue()
