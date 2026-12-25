# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Topic suffixes (MQTT topics and HTTP paths) and meter value IDs.

Suffixes are relative to the configured base topic (``WARP_BASE_TOPIC``). Which of
them are verified against a reference implementation is listed in
``docs/mqtt-topics.md``.
"""

from typing import Final

# --- State topics (read) -----------------------------------------------------
EVSE_STATE: Final = "evse/state"
METERS_VALUES: Final = "meters/1/values"
METERS_VALUE_IDS: Final = "meters/1/value_ids"
POWER_MANAGER_STATE: Final = "power_manager/state"
CHARGE_LIMITS_STATE: Final = "charge_limits/state"
LAST_CHARGES: Final = "charge_tracker/last_charges"
CURRENT_CHARGE: Final = "charge_tracker/current_charge"
EVSE_SLOTS: Final = "evse/slots"
# 48 h of power values; an HTTP handler of the firmware, never published over MQTT.
POWER_HISTORY: Final = "meters/1/history"
# Debug object of the firmware, but the only place that reports ``is_3phase``.
POWER_MANAGER_LOW_LEVEL_STATE: Final = "power_manager/low_level_state"

#: Everything that may be read on demand. HTTP must never GET anything else: the firmware
#: runs commands without payload on GET.
STATE_TOPICS: Final = frozenset(
    {
        EVSE_STATE,
        METERS_VALUES,
        METERS_VALUE_IDS,
        POWER_MANAGER_STATE,
        POWER_MANAGER_LOW_LEVEL_STATE,
        CHARGE_LIMITS_STATE,
        LAST_CHARGES,
        CURRENT_CHARGE,
        EVSE_SLOTS,
        POWER_HISTORY,
    }
)

# --- Command topics ----------------------------------------------------------
EVSE_SET_EXTERNAL_CURRENT: Final = "evse/external_current_update"  # {"current": <mA>}
EVSE_START_CHARGING: Final = "evse/start_charging"  # payload "null"
EVSE_STOP_CHARGING: Final = "evse/stop_charging"  # payload "null"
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
METER_ENERGY_IMPORT_ID: Final = 209  # used when 213 is missing (Shelly Pro 3EM)


def full_topic(base: str, suffix: str) -> str:
    """Join the base topic and a topic suffix."""
    return f"{base}/{suffix}"


def relative_topic(base: str, topic: str) -> str | None:
    """Return the suffix of ``topic`` below ``base``, or ``None`` if it is outside."""
    prefix = f"{base}/"
    if not topic.startswith(prefix):
        return None
    return topic[len(prefix) :]
