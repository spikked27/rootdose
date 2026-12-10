"""Recovery and recalibration controls."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .entity import RootDoseEntity


async def async_setup_entry(hass, entry, async_add_entities):
    controller = entry.runtime_data
    async_add_entities([
        ResumeButton(controller, "resume"),
        ResetButton(controller, "reset"),
    ])


class ResumeButton(RootDoseEntity, ButtonEntity):
    _attr_icon = "mdi:play-circle-outline"

    async def async_press(self):
        await self.controller.async_resume()


class ResetButton(RootDoseEntity, ButtonEntity):
    _attr_icon = "mdi:restore"
    _attr_entity_category = EntityCategory.CONFIG

    async def async_press(self):
        await self.controller.async_reset_learning()
