"""Constants for the Garden Monitor integration."""

DOMAIN = "garden_monitor"

CONF_API_KEY = "api_key"
CONF_CAMERA = "camera_entity"
CONF_MODEL = "model"
CONF_INTERVAL = "interval_minutes"
CONF_STORAGE_DIR = "storage_dir"
CONF_LIGHT_ENTITY = "light_entity"
CONF_LIGHT_THRESHOLD = "light_threshold"
CONF_SENSORS = "sensor_entities"
CONF_ARCHIVE = "archive"

DEFAULT_NAME = "Garden Monitor"
DEFAULT_MODEL = "claude-sonnet-5-5"
DEFAULT_INTERVAL = 30
DEFAULT_STORAGE_DIR = "/media/garden_monitor"
DEFAULT_LIGHT_THRESHOLD = 50.0
DEFAULT_ARCHIVE = True

EVENT_REPORT = f"{DOMAIN}_report"
SERVICE_ANALYZE_NOW = "analyze_now"

STATUSES = ["good", "warning", "alert"]
