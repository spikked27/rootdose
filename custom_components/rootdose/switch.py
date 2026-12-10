"""Automatic watering control switch."""

from homeassistant.components.switch import SwitchEntity

from .entity import RootDoseEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ControlSwitch(entry.runtime_data, "control")])


class ControlSwitch(RootDoseEntity, SwitchEntity):
    _attr_icon = "mdi:watering-can"

    @property
    def is_on(self):
        return self.controller.state["enabled"]

    async def async_turn_on(self, **kwargs):
        await self.controller.async_set_enabled(True)

    async def async_turn_off(self, **kwargs):
        await self.controller.async_set_enabled(False)
