"""Common device and update wiring."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN


class RootDoseEntity(Entity):
    """An entity on the configured plant's watering controller."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, controller, key):
        self.controller = controller
        entry = controller.entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"{entry.title} RootDose",
            manufacturer="RootDose",
            model="Adaptive plant watering",
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(
            self.hass, self.controller.signal, self.async_write_ha_state
        ))
