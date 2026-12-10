"""Regression tests for bounded learning and hardware control."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.rootdose.controller import RootDoseController, SessionFault
from custom_components.rootdose.learning import Lesson, initial_dose, next_dose

NOW = datetime(2026, 12, 10, 13, tzinfo=UTC)


def controller():
    hass = Mock()
    hass.services.async_call = AsyncMock()
    with patch("custom_components.rootdose.controller.Store"):
        ctl = RootDoseController(hass, SimpleNamespace(
            entry_id="one", title="Plant", options={},
            data={"pump": "switch.pump", "probe": "sensor.probe", "plant": "plant.plant"},
        ))
    ctl.storage = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
    ctl._notify = Mock()
    ctl._limits = Mock(return_value=(17.0, 20.0))
    ctl._window = Mock(return_value=True)
    ctl.live = True
    return ctl


def test_learning_is_bounded_and_ignores_noise():
    assert next_dose(8, Lesson(15, 16, 20), 20, 3, 20) == 8
    assert next_dose(8, Lesson(15, 18, 20), 20, 3, 20) == 10
    assert next_dose(8, Lesson(15, 27, 8), 20, 3, 20) == 6
    assert next_dose(20, Lesson(15, 18, 60), 20, 3, 20) == 20
    assert initial_dose(20, 1, 17, 20, 3, 20) == 20


@pytest.mark.parametrize(
    ("readings", "doses", "lessons", "fault"),
    [
        ([21], [8], 1, None),
        ([17, 18, 20], [8, 4, 4], 1, None),
        ([15, 15, 15], [8, 4, 4], 0, "no_response"),
        ([SessionFault("no_fresh_reading")], [8], 0, "no_fresh_reading"),
    ],
)
def test_water_uses_feedback_within_session_budget(readings, doses, lessons, fault):
    async def scenario():
        ctl = controller()
        await ctl.async_load()
        ctl._pulse = AsyncMock()
        ctl._settled = AsyncMock(side_effect=readings)
        await ctl._water(NOW, 15, 17, 20)
        assert [call.args[0] for call in ctl._pulse.await_args_list] == doses
        assert ctl.state["lessons"] == lessons
        assert ctl.state["fault"] == fault
        assert ctl.state["session_open"] is False
    asyncio.run(scenario())


def test_all_pulses_honor_total_budget_and_restore_after_restart():
    async def scenario():
        ctl = controller()
        ctl.config["session_seconds"] = 10
        await ctl.async_load()
        ctl._pulse = AsyncMock()
        ctl._settled = AsyncMock(return_value=17)
        await ctl._water(NOW, 15, 17, 20)
        ctl._pulse.assert_awaited_once_with(8)
        saved = dict(ctl.state, session_open=True, pump_pending=True)
        ctl.storage.async_load.return_value = saved
        await ctl.async_load()
        assert ctl.state["fault"] == "interrupted"
        assert ctl.state["last_attempt"] == NOW.timestamp()
        ctl._turn_off = AsyncMock(return_value=True)
        await ctl._evaluate(NOW)
        ctl._turn_off.assert_awaited_once()
        assert ctl.state["pump_pending"] is False
    asyncio.run(scenario())


def test_pulse_uses_only_the_switch_entity_and_sends_explicit_off():
    async def scenario():
        ctl = controller()
        await ctl.async_load()
        ctl._call = AsyncMock()
        with patch("custom_components.rootdose.controller.asyncio.sleep", AsyncMock()):
            await ctl._pulse(8)
        assert [call.args for call in ctl._call.await_args_list] == [
            ("switch", "turn_on", {"entity_id": "switch.pump"}),
            ("switch", "turn_off", {"entity_id": "switch.pump"}),
        ]
        assert ctl.state["pump_pending"] is False
    asyncio.run(scenario())
