"""Configuration keys and commissioning defaults."""

DOMAIN = "rootdose"
PUMP = "pump"
PROBE = "probe"
PLANT = "plant"
DRY = "dry_limit"
WET = "wet_limit"
RESERVOIR = "reservoir_empty"
PREVIOUS_WATERING = "previous_watering"

DEFAULTS = {
    "target": 20.0,
    "starter_seconds": 8,
    "session_seconds": 20,
    "soak_minutes": 30,
    "minimum_hours": 24,
    "confirm_minutes": 30,
    "fresh_minutes": 240,
    "window_start": "08:00:00",
    "window_end": "16:00:00",
}

PULSE_LIMIT = 20
MAX_PULSES = 3
