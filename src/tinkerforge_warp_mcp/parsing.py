# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Parsers from raw wallbox payloads (MQTT or HTTP) to typed models.

All parsers raise :class:`ParseError` with a readable message instead of leaking
``KeyError``/``TypeError``; unknown or malformed single fields become ``None``.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta

from . import topics
from .models import (
    SLOT_NAMES,
    ChargeLimits,
    ChargeSession,
    ChargingSlot,
    CurrentCharge,
    EvseState,
    MeterSnapshot,
    PowerHour,
    PowerManagerState,
    Triple,
)

_MILLI = 1000
_HISTORY_INTERVAL = timedelta(minutes=4)  # HISTORY_MINUTE_INTERVAL of the firmware
_SAMPLES_PER_HOUR = 15
_MAX_HISTORY_OFFSET_MS = 7 * 24 * 3600 * _MILLI
_MAX_SAMPLE_W = 10_000_000  # far above any wallbox; larger values are garbage
_MAX_SLOTS = 32  # the firmware has 18


class ParseError(ValueError):
    """Raised when a payload cannot be interpreted."""


def printable(text: str, max_chars: int) -> str:
    """One printable line of at most ``max_chars``: for text that a device controls."""
    cleaned = "".join(char if char.isprintable() or char.isspace() else "" for char in text)
    return " ".join(cleaned.split())[:max_chars]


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


def parse_power_manager_state(payload: bytes, low_level: bytes | None = None) -> PowerManagerState:
    """``is_3phase`` comes from the low level state; older firmware had it in the state."""
    data = _object(payload, topics.POWER_MANAGER_STATE)
    is_3phase = data.get("is_3phase")
    if low_level is not None:
        try:
            details = _object(low_level, topics.POWER_MANAGER_LOW_LEVEL_STATE)
        except ParseError:
            details = {}
        is_3phase = details.get("is_3phase", is_3phase)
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
            raise ParseError(
                f"Zählerdaten unvollständig: ungültige value_id {printable(repr(raw_id), 40)}."
            )
        by_id[value_id] = _number(raw_value)
    energy_total_kwh = by_id.get(topics.METER_ENERGY_TOTAL_ID)
    if energy_total_kwh is None:  # missing or null
        energy_total_kwh = by_id.get(topics.METER_ENERGY_IMPORT_ID)
    return MeterSnapshot(
        voltage_v=_triple(by_id, topics.METER_VOLTAGE_IDS),
        current_a=_triple(by_id, topics.METER_CURRENT_IDS),
        power_w=_triple(by_id, topics.METER_POWER_IDS),
        power_total_w=by_id.get(topics.METER_POWER_TOTAL_ID),
        energy_total_kwh=energy_total_kwh,
    )


def parse_charge_history(payload: bytes, limit: int) -> tuple[ChargeSession, ...]:
    """Newest ``limit`` charges; the firmware appends, so the list is read backwards."""
    data = load_json(payload)
    if not isinstance(data, list):
        raise ParseError(f"Unerwartetes Format auf {topics.LAST_CHARGES}: Liste erwartet.")
    entries = [entry for entry in reversed(data) if isinstance(entry, dict)]
    return tuple(_charge_session(entry) for entry in entries[:limit])


def parse_charging_slots(payload: bytes) -> tuple[ChargingSlot, ...]:
    """``evse/slots``: the position in the list says where a limit comes from."""
    data = load_json(payload)
    if (
        not isinstance(data, list)
        or not 0 < len(data) <= _MAX_SLOTS
        or not all(isinstance(e, dict) and isinstance(e.get("active"), bool) for e in data)
    ):
        raise ParseError(
            f"Unerwartetes Format auf {topics.EVSE_SLOTS}: Liste mit 1 bis {_MAX_SLOTS} "
            "Einträgen und active je Eintrag erwartet."
        )
    slots = []
    for index, entry in enumerate(data):
        milliamps = _number(entry.get("max_current"))
        clear = entry.get("clear_on_disconnect")
        slots.append(
            ChargingSlot(
                name=SLOT_NAMES[index] if index < len(SLOT_NAMES) else f"slot_{index}",
                max_current_a=None if milliamps is None else milliamps / _MILLI,
                active=entry["active"],
                clear_on_disconnect=clear if isinstance(clear, bool) else None,
            )
        )
    return tuple(slots)


def parse_current_charge(payload: bytes) -> CurrentCharge | None:
    """``None`` if no charge is open: the firmware then reports ``user_id`` -1."""
    data = _object(payload, topics.CURRENT_CHARGE)
    user_id = _integer(data.get("user_id"))
    if user_id is None:
        raise ParseError(f"Unerwartetes Format auf {topics.CURRENT_CHARGE}: user_id fehlt.")
    if user_id < 0:
        return None
    minutes = _integer(data.get("timestamp_minutes"))
    start = _iso_from_minutes(minutes)
    return CurrentCharge(
        start=start,
        start_minutes=None if start is None else minutes,
        user_id=user_id,
        meter_start_kwh=_number(data.get("meter_start")),
    )


def parse_power_history(payload: bytes, hours: int, now: datetime) -> tuple[PowerHour, ...]:
    """``meters/1/history`` condensed to the newest ``hours`` hours, oldest first.

    ``samples`` are watts in steps of four minutes, oldest first; ``offset`` is the age of
    the newest one in milliseconds, ``now`` the time the answer was received.
    """
    data = _object(payload, topics.POWER_HISTORY)
    samples = data.get("samples")
    offset_ms = _number(data.get("offset"))
    if (
        not isinstance(samples, list)
        or offset_ms is None
        or not 0 <= offset_ms <= _MAX_HISTORY_OFFSET_MS
    ):
        raise ParseError(f"Unerwartetes Format auf {topics.POWER_HISTORY}.")
    newest = now - timedelta(milliseconds=offset_ms)
    result = []
    for hour in range(hours):
        stop = len(samples) - hour * _SAMPLES_PER_HOUR
        if stop <= 0:
            break
        chunk = samples[max(0, stop - _SAMPLES_PER_HOUR) : stop]
        values = [
            number
            for raw in chunk
            if (number := _number(raw)) is not None and abs(number) <= _MAX_SAMPLE_W
        ]
        end = newest - hour * _SAMPLES_PER_HOUR * _HISTORY_INTERVAL
        result.append(
            PowerHour(
                end=end.astimezone().isoformat(timespec="seconds"),
                avg_w=round(sum(values) / len(values)) if values else None,
                max_w=round(max(values)) if values else None,
                samples=len(values),
            )
        )
    return tuple(reversed(result))


def _charge_session(entry: dict[str, object]) -> ChargeSession:
    return ChargeSession(
        start=_iso_from_minutes(_integer(entry.get("timestamp_minutes"))),
        duration_s=_integer(entry.get("charge_duration")),
        energy_kwh=_number(entry.get("energy_charged")),
        user_id=_integer(entry.get("user_id")),
    )


def _iso_from_minutes(minutes: int | None) -> str | None:
    """Unix minutes as local ISO 8601; 0 means the wallbox had no clock."""
    if not minutes or minutes < 0:
        return None
    try:
        return datetime.fromtimestamp(minutes * 60, tz=UTC).astimezone().isoformat()
    except (OverflowError, OSError, ValueError):
        return None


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
