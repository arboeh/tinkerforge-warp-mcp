# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Parsers from raw MQTT payloads to typed models.

All parsers raise :class:`ParseError` with a readable message instead of leaking
``KeyError``/``TypeError``; unknown or malformed single fields become ``None``.
"""

from __future__ import annotations

import json
import math

from . import topics
from .models import ChargeLimits, EvseState, MeterSnapshot, PowerManagerState, Triple

_MILLI = 1000


class ParseError(ValueError):
    """Raised when a payload cannot be interpreted."""


def load_json(payload: bytes) -> object:
    """Decode a JSON payload."""
    try:
        return json.loads(payload)
    except (ValueError, RecursionError) as err:  # incl. decode errors, 4300-digit int limit
        raise ParseError(f"Ungültiges JSON: {err}") from err


def parse_evse_state(payload: bytes) -> EvseState:
    data = _object(payload, topics.EVSE_STATE)
    milliamps = _number(data.get("allowed_charging_current"))
    return EvseState(
        iec61851_state=_integer(data.get("iec61851_state")),
        charger_state=_integer(data.get("charger_state")),
        allowed_current_a=None if milliamps is None else milliamps / _MILLI,
        error_state=_integer(data.get("error_state")),
    )


def parse_power_manager_state(payload: bytes) -> PowerManagerState:
    data = _object(payload, topics.POWER_MANAGER_STATE)
    is_3phase = data.get("is_3phase")
    return PowerManagerState(
        is_3phase=is_3phase if isinstance(is_3phase, bool) else None,
        external_control=_integer(data.get("external_control")),
        config_error_flags=_integer(data.get("config_error_flags")),
    )


def parse_charge_limits(payload: bytes) -> ChargeLimits:
    data = _object(payload, topics.CHARGE_LIMITS_STATE)
    return ChargeLimits(
        start_timestamp_ms=_integer(data.get("start_timestamp_ms")),
        target_timestamp_ms=_integer(data.get("target_timestamp_ms")),
        start_energy_kwh=_number(data.get("start_energy_kwh")),
        target_energy_kwh=_number(data.get("target_energy_kwh")),
    )


def parse_meter(value_ids_payload: bytes, values_payload: bytes) -> MeterSnapshot:
    """Combine ``value_ids`` and ``values``; each value is looked up by its ID."""
    ids = load_json(value_ids_payload)
    values = load_json(values_payload)
    if not isinstance(ids, list) or not isinstance(values, list):
        raise ParseError("Zählerdaten unvollständig: value_ids und values müssen Listen sein.")
    if len(ids) != len(values):
        raise ParseError(
            f"Zählerdaten unvollständig: {len(ids)} value_ids, aber {len(values)} values."
        )
    by_id: dict[int, float | None] = {}
    for raw_id, raw_value in zip(ids, values, strict=True):
        value_id = _integer(raw_id)
        if value_id is None:
            raise ParseError(f"Zählerdaten unvollständig: ungültige value_id {raw_id!r}.")
        by_id[value_id] = _number(raw_value)
    return MeterSnapshot(
        voltage_v=_triple(by_id, topics.METER_VOLTAGE_IDS),
        current_a=_triple(by_id, topics.METER_CURRENT_IDS),
        power_w=_triple(by_id, topics.METER_POWER_IDS),
        power_total_w=by_id.get(topics.METER_POWER_TOTAL_ID),
        energy_total_kwh=by_id.get(topics.METER_ENERGY_TOTAL_ID),
    )


def _triple(by_id: dict[int, float | None], ids: tuple[int, int, int]) -> Triple:
    return (by_id.get(ids[0]), by_id.get(ids[1]), by_id.get(ids[2]))


def _object(payload: bytes, topic: str) -> dict[str, object]:
    data = load_json(payload)
    if not isinstance(data, dict):
        raise ParseError(f"Unerwartetes Format auf {topic}: JSON-Objekt erwartet.")
    return data


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:  # integer literal too large for a float
        return None
    return number if math.isfinite(number) else None


def _integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None
