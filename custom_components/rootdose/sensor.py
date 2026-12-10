"""Watering results and learned dose."""

from datetime import UTC, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory, UnitOfTime

from .entity import RootDoseEntity

STATUSES = [
    "starting", "evaluating", "paused", "waiting_for_probe", "check_limits",
    "soil_moist", "confirming_dry", "reservoir_empty", "reservoir_unavailable",
    "minimum_interval", "outside_window", "pump_unavailable", "watering",
    "soaking", "target_reached", "dose_limit", "no_response",
    "no_fresh_reading", "pump_unconfirmed", "interrupted",
]


async def async_setup_entry(hass, entry, async_add_entities):
    controller = entry.runtime_data
    async_add_entities([
        StatusSensor(controller, "status"),
        DoseSensor(controller, "starting_dose"),
        LastWateredSensor(controller, "last_success"),
        DrybackSensor(controller, "dryback"),
    ])


class StatusSensor(RootDoseEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUSES
    _attr_icon = "mdi:sprout"

    @property
    def native_value(self):
        return self.controller.status

    @property
    def extra_state_attributes(self):
        ctl = self.controller
        return {
            "species": ctl.species,
            "moisture_sensor": ctl.probe,
            "pump": ctl.pump,
            "target_moisture": ctl.config["target"],
            "verified_sessions": ctl.state["lessons"],
            "paused_for": ctl.state["fault"],
            "last_session": ctl.state["last_run"],
            "last_attempt": (
                datetime.fromtimestamp(attempt, UTC).isoformat()
                if (attempt := ctl.state["last_attempt"]) else None
            ),
        }


class DoseSensor(RootDoseEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    @property
    def native_value(self):
        return self.controller.learned


class LastWateredSensor(RootDoseEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:water-check"

    @property
    def native_value(self):
        if stamp := self.controller.state["last_success"]:
            return datetime.fromtimestamp(stamp, UTC)
        return None


class DrybackSensor(RootDoseEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        return self.controller.state["dryback_hours"]
