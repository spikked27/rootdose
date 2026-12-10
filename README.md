<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/spikked27/rootdose/main/custom_components/rootdose/brand/dark_logo.png">
  <img alt="RootDose" width="390" src="https://raw.githubusercontent.com/spikked27/rootdose/main/custom_components/rootdose/brand/logo.png">
</picture>

# RootDose

RootDose waters one indoor plant from its soil probe and learns how long its pump needs to run. It reads the moisture limits you already maintain in Home Assistant Plant Monitor and tracks the response of the individual pot.

## Installation

Add `https://github.com/spikked27/rootdose` as a custom integration in **Settings → Marketplace → Add from link**. Install, restart Home Assistant, then add **RootDose** under **Devices & services**.

For manual installation, copy `custom_components/rootdose` into your Home Assistant configuration directory and restart.

## Setup

1. Select the plant, the underlying soil sensor, the associated minimum and maximum soil-moisture numbers, and the pump switch. Use the actual sensor so RootDose can check that the probe has reported recently.
2. Pick a settled moisture target between the configured limits. Use the reading from a normally watered pot as a starting reference. Enter conservative pump times for the installed ring or emitters.
3. Give RootDose sole automatic control of the pump. If you are migrating an existing automation, you can select its last-attempt helper so the minimum interval applies to the previous watering too.

Automatic watering starts enabled. The default setup starts with eight seconds, waits 30 minutes between doses, caps a session at 20 pump seconds and starts at most one session in 24 hours. The controller also checks its watering window before each pulse. The optional reservoir sensor uses **On** to mean the tank is empty.

## Learning

The plant profile determines when the soil is dry. RootDose confirms that condition, runs a short pulse and checks for a fresh reading after soaking. It may use short follow-up pulses up to the session limit. RootDose records the confirmed response and smooths an estimate of the next starting dose, changing the learned value by at most two seconds per session. Dose is expressed in pump seconds. A small difference in starting moisture can change the initial pulse within the configured limits.

Watering frequency follows the live dry threshold and minimum interval. The time from a successful target-reaching session to the next dry soil becomes a separate diagnostic, so you can see how the pot dries through the year. A failed, interrupted, or unconfirmed watering does not train the dose. **Resume after fault** clears a watering pause after you have checked the probe and reservoir. **Reset learned dose** restarts calibration after a repot, probe move or hardware change.

## Pump control

RootDose uses Home Assistant switch actions and checks the reported switch state. A recovery journal records pending pump commands so the controller can attempt shutoff after a restart. Pump timing and shutoff rely on Home Assistant being able to reach the switch. For an independent shutoff during an outage, use a switch or pump with a built-in run limit.

## Development

Run `python -m pytest -q` with Home Assistant installed in the environment. Editable brand SVGs are in `brand/`. Run `node tools/render-brand.cjs` with Sharp installed to regenerate the release PNGs.
