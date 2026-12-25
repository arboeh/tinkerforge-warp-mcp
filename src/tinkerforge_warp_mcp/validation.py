# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Guardrails for everything that is written to the wallbox."""

from __future__ import annotations

import math
from typing import Final

from .config import ABSOLUTE_MAX_CURRENT_A, MIN_CHARGE_CURRENT_A

ALLOWED_PHASES: Final = (1, 3)
ALLOWED_ACTIONS: Final = ("start", "stop")
MAX_HISTORY_ENTRIES: Final = 30  # size of charge_tracker/last_charges
MAX_HISTORY_HOURS: Final = 48
_MILLI = 1000


class ValidationError(ValueError):
    """Raised for a rejected tool argument; the message is meant for the LLM."""


def effective_max_current_a(configured_max_a: float) -> float:
    """Highest accepted current: configured limit, never above the absolute ceiling."""
    return min(configured_max_a, ABSOLUTE_MAX_CURRENT_A)


def validate_current_a(value: object, max_a: float) -> int:
    """Return the current in mA for ``value`` ampere.

    Accepted: ``0`` (stop charging) or ``MIN_CHARGE_CURRENT_A`` up to ``max_a``.
    """
    ceiling = effective_max_current_a(max_a)
    allowed = f"erlaubt sind 0 (Laden stoppen) oder {MIN_CHARGE_CURRENT_A:g} bis {ceiling:g} A"
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValidationError(
            f"Ungültiger Ladestrom {value!r}: eine Zahl in Ampere ist nötig, {allowed}."
        )
    if not math.isfinite(value):
        raise ValidationError(f"Ungültiger Ladestrom {value!r}: kein endlicher Wert, {allowed}.")
    if value != 0 and not MIN_CHARGE_CURRENT_A <= value <= ceiling:
        raise ValidationError(f"Ladestrom {value:g} A außerhalb des Bereichs: {allowed}.")
    return round(value * _MILLI)


def validate_phases(value: object) -> int:
    """Return ``1`` or ``3``; reject everything else (including ``True``)."""
    if isinstance(value, bool) or not isinstance(value, int) or value not in ALLOWED_PHASES:
        raise ValidationError(f"Ungültige Phasenzahl {value!r}: erlaubt sind nur 1 oder 3.")
    return value


def validate_action(value: object) -> str:
    """Return ``"start"`` or ``"stop"``; reject everything else."""
    if not isinstance(value, str) or value not in ALLOWED_ACTIONS:
        raise ValidationError(f"Ungültige Aktion {value!r}: erlaubt sind nur 'start' oder 'stop'.")
    return value


def validate_hours(value: object) -> int:
    """Return a history span from 1 to :data:`MAX_HISTORY_HOURS` hours."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"Ungültige Stundenzahl {value!r}: eine ganze Zahl ist nötig.")
    if not 1 <= value <= MAX_HISTORY_HOURS:
        raise ValidationError(f"Stundenzahl {value} außerhalb von 1 bis {MAX_HISTORY_HOURS}.")
    return value


def validate_limit(value: object) -> int:
    """Return a history length from 1 to :data:`MAX_HISTORY_ENTRIES`."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"Ungültige Anzahl {value!r}: eine ganze Zahl ist nötig.")
    if not 1 <= value <= MAX_HISTORY_ENTRIES:
        raise ValidationError(f"Anzahl {value} außerhalb von 1 bis {MAX_HISTORY_ENTRIES}.")
    return value
