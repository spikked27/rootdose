"""Home Assistant setup and tuning forms."""

from datetime import time

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import (
    DEFAULTS, DOMAIN, DRY, PLANT, PREVIOUS_WATERING, PROBE, PUMP, RESERVOIR, WET,
)


def entity(domain):
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))


def quantity(low, high, unit, step=1):
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low, max=high, step=step, unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def tuning(values):
    fields = {
        "target": quantity(2, 95, "%", 0.5),
        "starter_seconds": quantity(3, 20, "s"),
        "session_seconds": quantity(3, 60, "s"),
        "soak_minutes": quantity(5, 120, "min"),
        "minimum_hours": quantity(8, 168, "h"),
        "confirm_minutes": quantity(5, 120, "min"),
        "fresh_minutes": quantity(15, 720, "min"),
        "window_start": selector.TimeSelector(),
        "window_end": selector.TimeSelector(),
    }
    return {
        vol.Required(key, default=values.get(key, DEFAULTS[key])): field
        for key, field in fields.items()
    }


def errors_for(hass, sources, values):
    errors = {}
    if values["starter_seconds"] > values["session_seconds"]:
        errors["session_seconds"] = "budget"
    if time.fromisoformat(values["window_start"]) >= time.fromisoformat(values["window_end"]):
        errors["window_end"] = "window"
    try:
        dry = float(hass.states.get(sources[DRY]).state)
        wet = float(hass.states.get(sources[WET]).state)
        if not 0 <= dry < values["target"] < wet <= 100:
            errors["target"] = "target"
    except (AttributeError, KeyError, TypeError, ValueError):
        errors["target"] = "limits"
    return errors


class RootDoseConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Bind the physical entities and configure the first controlled dose."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            if user_input[DRY] == user_input[WET]:
                errors[WET] = "same_limit"
            if not errors:
                self._async_abort_entries_match({PUMP: user_input[PUMP]})
                self.sources = user_input
                return await self.async_step_control()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required("name"): selector.TextSelector(),
                vol.Required(PLANT): entity("plant"),
                vol.Required(PROBE): entity("sensor"),
                vol.Required(PUMP): entity("switch"),
                vol.Required(DRY): entity("number"),
                vol.Required(WET): entity("number"),
                vol.Optional(RESERVOIR): entity("binary_sensor"),
                vol.Optional(PREVIOUS_WATERING): entity(["input_datetime", "sensor"]),
            }),
            errors=errors,
        )

    async def async_step_control(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = errors_for(self.hass, self.sources, user_input)
            if not errors:
                self._async_abort_entries_match({PUMP: self.sources[PUMP]})
                title = self.sources["name"].strip() or "Plant"
                return self.async_create_entry(
                    title=title, data={**self.sources, **user_input}
                )
        return self.async_show_form(
            step_id="control", data_schema=vol.Schema(tuning(user_input or {})),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return RootDoseOptions()


class RootDoseOptions(config_entries.OptionsFlowWithReload):
    """Tune dosing in the Home Assistant UI."""

    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = errors_for(self.hass, self.config_entry.data, user_input)
            if not errors:
                return self.async_create_entry(title="", data=user_input)
        values = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(tuning(user_input or values)),
            errors=errors,
        )
