# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""MQTT topic suffixes and meter value IDs.

Suffixes are relative to the configured base topic (``WARP_BASE_TOPIC``). Which of
them are verified against a reference implementation is listed in
``docs/mqtt-topics.md``.
"""

from typing import Final

# --- Subscribed state topics -------------------------------------------------
EVSE_STATE: Final = "evse/state"
METERS_VALUES: Final = "meters/1/values"
METERS_VALUE_IDS: Final = "meters/1/value_ids"
POWER_MANAGER_STATE: Final = "power_manager/state"
CHARGE_LIMITS_STATE: Final = "charge_limits/state"

# --- Command topics ----------------------------------------------------------
EVSE_SET_EXTERNAL_CURRENT: Final = "evse/set_external_current"  # {"current": <mA>}
EVSE_START_CHARGING: Final = "evse/start_charging"  # payload "null"
EVSE_STOP_CHARGING: Final = "evse/stop_charging"  # payload "null"
# UNVERIFIED: taken from the WARP API documentation, not exercised on hardware.
POWER_MANAGER_EXTERNAL_CONTROL_UPDATE: Final = "power_manager/external_control_update"

# Topics we publish to; the broker echoes them back on the ``<base>/#`` subscription.
COMMAND_TOPICS: Final = frozenset(
    {
        EVSE_SET_EXTERNAL_CURRENT,
        EVSE_START_CHARGING,
        EVSE_STOP_CHARGING,
        POWER_MANAGER_EXTERNAL_CONTROL_UPDATE,
    }
)

# --- Meter value IDs (meters/1/value_ids) ------------------------------------
METER_VOLTAGE_IDS: Final = (1, 2, 3)
METER_CURRENT_IDS: Final = (13, 17, 21)
METER_POWER_IDS: Final = (39, 48, 57)
METER_POWER_TOTAL_ID: Final = 74
METER_ENERGY_TOTAL_ID: Final = 213


def full_topic(base: str, suffix: str) -> str:
    """Join the base topic and a topic suffix."""
    return f"{base}/{suffix}"


def relative_topic(base: str, topic: str) -> str | None:
    """Return the suffix of ``topic`` below ``base``, or ``None`` if it is outside."""
    prefix = f"{base}/"
    if not topic.startswith(prefix):
        return None
    return topic[len(prefix) :]
