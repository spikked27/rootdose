"""Schedule, apply and verify conservative doses."""

import asyncio
from contextlib import suppress
from datetime import time, timedelta
import logging
from math import isfinite

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DEFAULTS, DOMAIN, DRY, MAX_PULSES, PLANT, PREVIOUS_WATERING, PROBE,
    PULSE_LIMIT, PUMP, RESERVOIR, WET,
)
from .learning import Lesson, initial_dose, next_dose

_LOGGER = logging.getLogger(__name__)
MAX_REPORT_WAIT = timedelta(minutes=15)


class SessionFault(Exception):
    """A session could not be safely verified."""


class RootDoseController:
    """One controller per plant and pump."""

    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.config = {**DEFAULTS, **entry.data, **entry.options}
        self.signal = f"{DOMAIN}_{entry.entry_id}"
        self.storage = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.pump = self.config[PUMP]
        self.probe = self.config[PROBE]
        self.status = "starting"
        self.state = {}
        self.task = None
        self.dry_since = None
        self.interference = False
        self.live = False
        self._unsubscribe = []

    def setting(self, key):
        return int(self.config[key])

    @property
    def max_pulse(self):
        return min(PULSE_LIMIT, self.setting("session_seconds"))

    @property
    def learned(self):
        baseline = (
            self.state["learned_seconds"] if self.state["lessons"]
            else self.setting("starter_seconds")
        )
        return max(3, min(self.max_pulse, baseline))

    @property
    def species(self):
        plant = self.hass.states.get(self.config[PLANT])
        return plant.attributes.get("species") if plant else None

    async def async_load(self):
        previous = self.config.get(PREVIOUS_WATERING)
        source = self.hass.states.get(previous) if previous else None
        last_attempt = dt_util.parse_datetime(source.state) if source else None
        if last_attempt and last_attempt.tzinfo is None:
            last_attempt = last_attempt.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
        self.state = {
            "enabled": True,
            "last_attempt": (
                last_attempt.timestamp()
                if last_attempt and last_attempt <= dt_util.utcnow() else None
            ),
            "last_success": None,
            "learned_seconds": self.setting("starter_seconds"),
            "lessons": 0,
            "dryback_hours": None,
            "dryback_pending": None,
            "last_run": None,
            "fault": None,
            "session_open": False,
            "pump_pending": False,
            **(await self.storage.async_load() or {}),
        }
        if self.state["session_open"]:
            self.state.update(session_open=False, fault="interrupted")
            await self._save()

    @callback
    def async_start(self):
        self.live = True
        self._unsubscribe = [
            async_track_time_interval(self.hass, self._tick, timedelta(minutes=2)),
            async_track_state_change_event(self.hass, [self.pump], self._pump_changed),
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._shutdown),
        ]
        self._tick(dt_util.utcnow())

    async def _shutdown(self, _event):
        await self.async_stop()

    async def async_stop(self):
        self.live = False
        for remove in self._unsubscribe:
            remove()
        self._unsubscribe.clear()
        if self.task and not self.task.done():
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task

    def _notify(self, status=None):
        if status is not None:
            self.status = status
        async_dispatcher_send(self.hass, self.signal)

    async def _save(self):
        await self.storage.async_save(dict(self.state))

    @callback
    def _tick(self, now):
        if self.live and (self.task is None or self.task.done()):
            self.task = self.hass.async_create_background_task(
                self._evaluate(now), f"{DOMAIN} {self.entry.entry_id} watering"
            )

    @callback
    def _pump_changed(self, event):
        state = event.data["new_state"]
        if (
            state is not None and state.state == "on"
            and self.state["session_open"] and not self.state["pump_pending"]
        ):
            self.interference = True

    def _number(self, entity, earliest=None):
        source = self.hass.states.get(entity)
        if source is None:
            return None
        if earliest is not None and source.last_reported < earliest:
            return None
        try:
            value = float(source.state)
        except ValueError:
            return None
        return value if isfinite(value) and 0 <= value <= 100 else None

    def _limits(self):
        dry = self._number(self.config[DRY])
        wet = self._number(self.config[WET])
        target = float(self.config["target"])
        if dry is None or wet is None or not dry < target < wet:
            return None
        return dry, target

    def _reservoir_status(self):
        reservoir = self.config.get(RESERVOIR)
        if not reservoir or self.hass.states.is_state(reservoir, "off"):
            return None
        if self.hass.states.is_state(reservoir, "on"):
            return "reservoir_empty"
        return "reservoir_unavailable"

    def _window(self, now):
        local = dt_util.as_local(now).time()
        return (
            time.fromisoformat(self.config["window_start"]) <= local
            < time.fromisoformat(self.config["window_end"])
        )

    async def _evaluate(self, now):
        if self.state["pump_pending"]:
            if await self._turn_off():
                self.state["pump_pending"] = False
                await self._save()
            else:
                self._notify("pump_unconfirmed")
                return
        if not self.state["enabled"]:
            self._notify("paused")
            return
        if self.state["fault"]:
            self._notify(self.state["fault"])
            return
        limits = self._limits()
        level = self._number(self.probe, now - timedelta(minutes=self.setting("fresh_minutes")))
        if limits is None or level is None:
            self.dry_since = None
            self._notify("waiting_for_probe" if limits else "check_limits")
            return
        dry, target = limits
        if level >= dry:
            self.dry_since = None
            self._notify("soil_moist")
            return
        self.dry_since = self.dry_since or now
        if now - self.dry_since < timedelta(minutes=self.setting("confirm_minutes")):
            self._notify("confirming_dry")
            return
        if dryback_start := self.state["dryback_pending"]:
            duration = (now.timestamp() - dryback_start) / 3600
            if duration >= 1:
                average = self.state["dryback_hours"]
                blended = duration if average is None else average * 0.7 + duration * 0.3
                self.state["dryback_hours"] = round(blended, 1)
            self.state["dryback_pending"] = None
            await self._save()
        reservoir_status = self._reservoir_status()
        if reservoir_status:
            self._notify(reservoir_status)
            return
        last_attempt = self.state["last_attempt"]
        if last_attempt and now.timestamp() - last_attempt < 3600 * self.setting("minimum_hours"):
            self._notify("minimum_interval")
            return
        if not self._window(now):
            self._notify("outside_window")
            return
        if not self.hass.states.is_state(self.pump, "off"):
            self._notify("pump_unavailable")
            return
        await self._water(now, level, dry, target)

    async def _water(self, now, before, dry, target):
        if not self.state["enabled"] or not self.live:
            return
        self.interference = False
        self.state.update(last_attempt=now.timestamp(), session_open=True)
        seconds = 0
        level = before
        outcome = "dose_limit"
        try:
            await self._save()
            if self.state["lessons"]:
                pulse = initial_dose(self.learned, before, dry, target, 3, self.max_pulse)
            else:
                pulse = self.learned
            for _ in range(MAX_PULSES):
                if (
                    self._limits() != (dry, target) or self._reservoir_status()
                    or not self._window(dt_util.utcnow()) or self.interference
                ):
                    raise SessionFault("interrupted")
                if not self.hass.states.is_state(self.pump, "off"):
                    raise SessionFault("pump_unconfirmed")
                self._notify("watering")
                await self._pulse(pulse)
                seconds += pulse
                closed_at = dt_util.utcnow()
                self._notify("soaking")
                level = await self._settled(closed_at)
                if self.interference or self._reservoir_status():
                    raise SessionFault("interrupted")
                if level >= target:
                    outcome = "target_reached"
                    break
                budget = self.setting("session_seconds") - seconds
                if budget < 3:
                    break
                pulse = min(max(3, self.setting("starter_seconds") // 2), budget)
            if level - before < 2 and level < target:
                raise SessionFault("no_response")
            self._learn(before, level, seconds, target)
        except SessionFault as exc:
            outcome = str(exc)
            self.state["fault"] = outcome
        except asyncio.CancelledError:
            outcome = "interrupted"
            self.state["fault"] = outcome
            raise
        except (HomeAssistantError, OSError, TimeoutError):
            _LOGGER.exception("RootDose could not verify a watering for %s", self.entry.title)
            outcome = "pump_unconfirmed"
            self.state["fault"] = outcome
        finally:
            if self.state["pump_pending"] and await self._turn_off():
                self.state["pump_pending"] = False
            self.state.update(
                session_open=False,
                last_run={"before": before, "after": level, "seconds": seconds, "outcome": outcome},
            )
            await self._save()
            self._notify(outcome)
            if self.state["fault"] and self.live:
                await self.hass.services.async_call(
                    "persistent_notification", "create",
                    {"title": f"RootDose · {self.entry.title}", "message": (
                        f"Watering paused ({outcome.replace('_', ' ')}). Check the "
                        "reservoir and probe, then use Resume after fault in RootDose."
                    ), "notification_id": self.signal},
                )

    def _learn(self, before, level, seconds, target):
        if level - before < 2:  # Probe resolution and brief fluctuations.
            return
        self.state.update(
            learned_seconds=next_dose(
                self.learned, Lesson(before, level, seconds), target, 3, self.max_pulse
            ),
            lessons=self.state["lessons"] + 1,
            last_success=dt_util.utcnow().timestamp(),
            dryback_pending=dt_util.utcnow().timestamp() if level >= target else None,
        )

    async def _settled(self, closed_at):
        if self.interference:
            raise SessionFault("interrupted")
        await asyncio.sleep(60 * self.setting("soak_minutes"))
        deadline = dt_util.utcnow() + MAX_REPORT_WAIT
        while dt_util.utcnow() <= deadline:
            if self.interference or self._reservoir_status():
                raise SessionFault("interrupted")
            recent = dt_util.utcnow() - timedelta(minutes=10)
            level = self._number(self.probe, max(closed_at, recent))
            if level is not None:
                return level
            await asyncio.sleep(30)
        raise SessionFault("no_fresh_reading")

    async def _call(self, domain, service, data):
        async with asyncio.timeout(5):
            await self.hass.services.async_call(domain, service, data, blocking=True)

    async def _switch(self, service):
        await self._call("switch", service, {"entity_id": self.pump})

    async def _turn_off(self):
        for _ in range(2):
            try:
                # Always send OFF since the ON command may have raced the state report.
                await self._switch("turn_off")
            except (HomeAssistantError, OSError, TimeoutError):
                continue
            for _ in range(10):
                if self.hass.states.is_state(self.pump, "off"):
                    return True
                await asyncio.sleep(0.2)
        return False

    async def _pulse(self, seconds):
        self.state["pump_pending"] = True
        await self._save()
        loop = asyncio.get_running_loop()
        began = loop.time()
        try:
            await self._switch("turn_on")
            confirmation = began + min(3, seconds)
            while loop.time() < confirmation and not self.hass.states.is_state(self.pump, "on"):
                await asyncio.sleep(0.15)
            if not self.hass.states.is_state(self.pump, "on"):
                raise SessionFault("pump_unconfirmed")
            await asyncio.sleep(max(0, began + seconds - loop.time()))
        finally:
            if await self._turn_off():
                self.state["pump_pending"] = False
                await self._save()
        if self.state["pump_pending"]:
            raise SessionFault("pump_unconfirmed")

    async def async_set_enabled(self, enabled):
        self.state["enabled"] = enabled
        if not enabled and self.task and not self.task.done() and self.state["session_open"]:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        await self._save()
        self._notify("evaluating" if enabled else "paused")
        self._tick(dt_util.utcnow())

    async def async_resume(self):
        if self.state["session_open"] or self.state["pump_pending"]:
            raise HomeAssistantError("Wait until RootDose confirms the pump is off")
        self.state["fault"] = None
        self.dry_since = None
        await self._save()
        self._notify("evaluating" if self.state["enabled"] else "paused")
        await self.hass.services.async_call(
            "persistent_notification", "dismiss", {"notification_id": self.signal}
        )
        self._tick(dt_util.utcnow())

    async def async_reset_learning(self):
        if self.state["session_open"] or self.state["pump_pending"]:
            raise HomeAssistantError("Pause watering before resetting its learned dose")
        self.state.update(
            learned_seconds=self.setting("starter_seconds"), lessons=0,
            dryback_hours=None, dryback_pending=None,
        )
        await self._save()
        self._notify()
