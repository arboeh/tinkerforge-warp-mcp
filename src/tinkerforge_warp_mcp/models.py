# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Immutable, typed views of the charger state."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

#: IEC 61851 control pilot states as reported in ``evse/state``.
IEC_61851_LABELS: Final = MappingProxyType(
    {
        0: "A - kein Fahrzeug verbunden",
        1: "B - Fahrzeug verbunden, lädt nicht",
        2: "C - Fahrzeug lädt",
        3: "D - Fahrzeug lädt mit Belüftung",
        4: "Fehler",
    }
)

Triple = tuple[float | None, float | None, float | None]


def iec_label(state: int | None) -> str:
    """Plain-text label for an IEC 61851 state, including the raw value if unknown."""
    if state is None:
        return "unbekannt"
    return IEC_61851_LABELS.get(state, f"unbekannt (Rohwert {state})")


@dataclass(frozen=True, slots=True)
class EvseState:
    """Content of ``evse/state``."""

    iec61851_state: int | None
    charger_state: int | None
    allowed_current_a: float | None
    error_state: int | None

    def as_dict(self) -> dict[str, object]:
        return {
            "iec61851_state": self.iec61851_state,
            "iec61851_label": iec_label(self.iec61851_state),
            "charger_state": self.charger_state,
            "allowed_current_a": self.allowed_current_a,
            "error_state": self.error_state,
        }


@dataclass(frozen=True, slots=True)
class MeterSnapshot:
    """Meter values assigned by value ID (never by array position)."""

    voltage_v: Triple
    current_a: Triple
    power_w: Triple
    power_total_w: float | None
    energy_total_kwh: float | None

    @property
    def power_total_kw(self) -> float | None:
        return None if self.power_total_w is None else self.power_total_w / 1000

    def as_dict(self) -> dict[str, object]:
        phases = [
            {
                "phase": index + 1,
                "voltage_v": self.voltage_v[index],
                "current_a": self.current_a[index],
                "power_w": self.power_w[index],
            }
            for index in range(3)
        ]
        return {
            "phases": phases,
            "power_total_w": self.power_total_w,
            "power_total_kw": _rounded(self.power_total_kw),
            "energy_total_kwh": self.energy_total_kwh,
        }


@dataclass(frozen=True, slots=True)
class PowerManagerState:
    """Content of ``power_manager/state`` (fields used by this server)."""

    is_3phase: bool | None
    external_control: int | None
    config_error_flags: int | None

    def as_dict(self) -> dict[str, object]:
        phases: int | None = None if self.is_3phase is None else (3 if self.is_3phase else 1)
        return {
            "phases_active": phases,
            "external_control": self.external_control,
            "config_error_flags": self.config_error_flags,
        }


@dataclass(frozen=True, slots=True)
class ChargeLimits:
    """Content of ``charge_limits/state``."""

    start_timestamp_ms: int | None
    target_timestamp_ms: int | None
    start_energy_kwh: float | None
    target_energy_kwh: float | None

    def as_dict(self) -> dict[str, object]:
        return {
            "start_timestamp_ms": self.start_timestamp_ms,
            "target_timestamp_ms": self.target_timestamp_ms,
            "start_energy_kwh": self.start_energy_kwh,
            "target_energy_kwh": self.target_energy_kwh,
        }


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


@dataclass(frozen=True, slots=True)
class ChargeSession:
    """One finished charge from ``charge_tracker/last_charges``."""

    start: str | None
    duration_s: int | None
    energy_kwh: float | None
    user_id: int | None

    def as_dict(self) -> dict[str, object]:
        return {
            "start": self.start,
            "duration_s": self.duration_s,
            "energy_kwh": self.energy_kwh,
            "user_id": self.user_id,
        }
