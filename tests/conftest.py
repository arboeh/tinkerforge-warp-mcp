"""Shared fixtures: a fake MQTT link and sample payloads (no broker needed)."""

import json
from dataclasses import dataclass, field

import pytest

from tinkerforge_warp_mcp import topics
from tinkerforge_warp_mcp.cache import StateCache
from tinkerforge_warp_mcp.config import Settings

VALUE_IDS = [1, 2, 3, 13, 17, 21, 39, 48, 57, 74, 213]
VALUES = [230.1, 231.2, 229.8, 10.0, 11.0, 12.0, 2300.0, 2530.0, 2750.0, 7580.0, 1234.5]


@dataclass
class FakeLink:
    """Stands in for MqttClient: records publishes instead of talking to a broker."""

    connected: bool = True
    last_error: str | None = None
    published: list[tuple[str, str]] = field(default_factory=list)
    refreshed: list[tuple[str, ...]] = field(default_factory=list)

    async def refresh(self, suffixes: tuple[str, ...]) -> None:
        self.refreshed.append(suffixes)

    async def publish(self, suffix: str, payload: str) -> None:
        self.published.append((suffix, payload))


def payload(data: object) -> bytes:
    return json.dumps(data).encode()


@pytest.fixture
def settings() -> Settings:
    return Settings(base_topic="warp", max_current_a=16.0)


@pytest.fixture
def read_only_settings() -> Settings:
    return Settings(base_topic="warp", read_only=True)


@pytest.fixture
def link() -> FakeLink:
    return FakeLink()


@pytest.fixture
def cache() -> StateCache:
    return StateCache()


@pytest.fixture
def filled_cache(cache: StateCache) -> StateCache:
    cache.set(
        topics.EVSE_STATE,
        payload(
            {
                "iec61851_state": 2,
                "charger_state": 3,
                "allowed_charging_current": 16000,
                "error_state": 0,
            }
        ),
    )
    cache.set(topics.METERS_VALUE_IDS, payload(VALUE_IDS))
    cache.set(topics.METERS_VALUES, payload(VALUES))
    cache.set(
        topics.POWER_MANAGER_STATE,
        payload({"is_3phase": True, "external_control": 0, "config_error_flags": 0}),
    )
    cache.set(
        topics.CHARGE_LIMITS_STATE,
        payload(
            {
                "start_timestamp_ms": 1_700_000_000_000,
                "target_timestamp_ms": None,
                "start_energy_kwh": 1.5,
                "target_energy_kwh": None,
            }
        ),
    )
    return cache


def slots_payload(**limits: tuple[int, bool]) -> bytes:
    """18 slots as a WARP3 sends them; override by ``s<index>=(mA, active)``."""
    slots = [(32000, False)] * 18
    for key, value in limits.items():
        slots[int(key[1:])] = value
    return payload(
        [{"max_current": mA, "active": on, "clear_on_disconnect": False} for mA, on in slots]
    )


#: Real shape of ``charge_tracker/current_charge``: vehicle connected, wallbox without meter.
CURRENT_CHARGE = {
    "user_id": 0,
    "meter_start": None,
    "evse_uptime_start": 165035735,
    "timestamp_minutes": 29969985,
    "authorization_type": 0,
    "authorization_info": None,
    "charger_name": "2itW",
}
