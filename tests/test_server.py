import asyncio
import json

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from tinkerforge_warp_mcp import topics
from tinkerforge_warp_mcp.cache import StateCache
from tinkerforge_warp_mcp.config import Settings
from tinkerforge_warp_mcp.mqtt_client import (
    BACKOFF_MAX_S,
    MAX_PAYLOAD_BYTES,
    MqttClient,
    NotConnectedError,
    next_backoff,
    payload_bytes,
)
from tinkerforge_warp_mcp.server import WarpService, build_server
from tinkerforge_warp_mcp.validation import ValidationError

from .conftest import FakeLink

READ_TOOLS = {"get_charger_status", "get_meter_details"}
WRITE_TOOLS = {"set_charging_current", "control_charging", "set_phase_switching"}


def make_service(settings: Settings, cache: StateCache, link: FakeLink) -> WarpService:
    return WarpService(settings, cache, link)


# --- status ------------------------------------------------------------------
def test_status_with_full_cache(
    settings: Settings, filled_cache: StateCache, link: FakeLink
) -> None:
    status = make_service(settings, filled_cache, link).get_status()

    assert "hint" not in status
    assert status["connection"]["connected"] is True
    assert status["evse"]["allowed_current_a"] == 16.0
    assert "C" in status["evse"]["iec61851_label"]
    assert status["evse"]["age_s"] >= 0
    assert status["power_manager"]["phases_active"] == 3
    assert status["meter"] == {"power_total_kw": 7.58, "energy_total_kwh": 1234.5}


def test_status_without_connection_and_empty_cache_does_not_crash(
    settings: Settings, cache: StateCache
) -> None:
    link = FakeLink(connected=False, last_error="Connection refused")

    status = make_service(settings, cache, link).get_status()

    assert "Keine Verbindung" in status["hint"]
    assert "Connection refused" in status["hint"]
    assert status["connection"]["connected"] is False
    assert status["evse"] is None
    assert "unvollständig" in status["meter"]["error"]


def test_status_without_connection_marks_cached_values(
    settings: Settings, filled_cache: StateCache
) -> None:
    link = FakeLink(connected=False)

    status = make_service(settings, filled_cache, link).get_status()

    assert "Cache" in status["hint"]
    assert status["evse"]["allowed_current_a"] == 16.0


def test_status_connected_but_silent_broker_hints_at_topic(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    status = make_service(settings, cache, link).get_status()

    assert "WARP_BASE_TOPIC" in status["hint"]


def test_status_reports_unparsable_payload(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    cache.set(topics.EVSE_STATE, b"garbage")

    status = make_service(settings, cache, link).get_status()

    assert "error" in status["evse"]


def test_meter_details_per_phase(
    settings: Settings, filled_cache: StateCache, link: FakeLink
) -> None:
    details = make_service(settings, filled_cache, link).get_meter_details()

    phases = details["meter"]["phases"]
    assert phases[0] == {"phase": 1, "voltage_v": 230.1, "current_a": 10.0, "power_w": 2300.0}
    assert details["meter"]["power_total_kw"] == 7.58


def test_meter_details_incomplete_data(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    cache.set(topics.METERS_VALUES, b"[1, 2]")

    details = make_service(settings, cache, link).get_meter_details()

    assert "Zählerdaten unvollständig" in details["meter"]["error"]


def test_limits_resource_content(settings: Settings, cache: StateCache, link: FakeLink) -> None:
    limits = make_service(settings, cache, link).get_limits()

    assert limits["current_a"]["max"] == 16.0
    assert limits["current_a"]["min"] == 6.0
    assert limits["current_a"]["absolute_max"] == 32.0
    assert limits["phases"] == [1, 3]
    assert limits["read_only"] is False


# --- writes ------------------------------------------------------------------
async def test_set_current_publishes_milliamps(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    result = await make_service(settings, cache, link).set_charging_current(10.5)

    assert link.published == [(topics.EVSE_SET_EXTERNAL_CURRENT, '{"current": 10500}')]
    assert result["current_a"] == 10.5


async def test_set_current_zero_stops_charging(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    await make_service(settings, cache, link).set_charging_current(0)

    assert link.published == [(topics.EVSE_SET_EXTERNAL_CURRENT, '{"current": 0}')]


@pytest.mark.parametrize("value", [3, 17, True, "10", float("nan")])
async def test_invalid_current_is_not_published(
    settings: Settings, cache: StateCache, link: FakeLink, value: object
) -> None:
    with pytest.raises(ValidationError):
        await make_service(settings, cache, link).set_charging_current(value)

    assert link.published == []


async def test_control_charging_start_and_stop(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    service = make_service(settings, cache, link)

    await service.control_charging("start")
    await service.control_charging("stop")

    assert link.published == [
        (topics.EVSE_START_CHARGING, "null"),
        (topics.EVSE_STOP_CHARGING, "null"),
    ]


async def test_control_charging_rejects_unknown_action(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    with pytest.raises(ValidationError):
        await make_service(settings, cache, link).control_charging("pause")

    assert link.published == []


async def test_phase_switching_publishes_and_flags_unverified_topic(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    result = await make_service(settings, cache, link).set_phase_switching(1)

    assert link.published == [
        (topics.POWER_MANAGER_EXTERNAL_CONTROL_UPDATE, '{"phases_wanted": 1}')
    ]
    assert "UNGEPRÜFT" in result["note"]


async def test_phase_switching_rejects_two_phases(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    with pytest.raises(ValidationError):
        await make_service(settings, cache, link).set_phase_switching(2)

    assert link.published == []


async def test_write_without_connection_is_refused(settings: Settings, cache: StateCache) -> None:
    link = FakeLink(connected=False)

    with pytest.raises(NotConnectedError, match="Keine Verbindung"):
        await make_service(settings, cache, link).control_charging("start")

    assert link.published == []


# --- registration and wiring ---------------------------------------------------
async def tool_names(settings: Settings, cache: StateCache, link: FakeLink) -> set[str]:
    server = build_server(settings, cache, link)
    return {tool.name for tool in await server.list_tools()}


async def test_normal_mode_registers_all_tools(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    assert await tool_names(settings, cache, link) == READ_TOOLS | WRITE_TOOLS


async def test_read_only_mode_registers_no_write_tools(
    read_only_settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    assert await tool_names(read_only_settings, cache, link) == READ_TOOLS


async def test_tool_annotations_mark_read_and_destructive_tools(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    server = build_server(settings, cache, link)

    tools = {tool.name: tool.annotations for tool in await server.list_tools()}

    assert tools["get_charger_status"] is not None
    assert tools["get_charger_status"].readOnlyHint is True
    assert tools["get_meter_details"] is not None
    assert tools["get_meter_details"].readOnlyHint is True
    assert tools["set_phase_switching"] is not None
    assert tools["set_phase_switching"].destructiveHint is True
    assert tools["control_charging"] is not None
    assert tools["control_charging"].destructiveHint is False


async def test_resources_are_registered(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    server = build_server(settings, cache, link)

    uris = {str(resource.uri) for resource in await server.list_resources()}

    assert uris == {"warp://status/summary", "warp://config/limits"}


async def test_tool_call_publishes_through_server(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    server = build_server(settings, cache, link)

    await server.call_tool("set_charging_current", {"current_ampere": 12})

    assert link.published == [(topics.EVSE_SET_EXTERNAL_CURRENT, '{"current": 12000}')]


@pytest.mark.parametrize("value", [100, "10", True])
async def test_tool_call_rejects_bad_current_through_server(
    settings: Settings, cache: StateCache, link: FakeLink, value: object
) -> None:
    server = build_server(settings, cache, link)

    with pytest.raises(ToolError):
        await server.call_tool("set_charging_current", {"current_ampere": value})

    assert link.published == []


async def test_status_tool_works_without_broker(settings: Settings, cache: StateCache) -> None:
    server = build_server(settings, cache, FakeLink(connected=False))

    await server.call_tool("get_charger_status", {})  # must not raise


def test_status_resource_text_is_json(
    settings: Settings, filled_cache: StateCache, link: FakeLink
) -> None:
    text = json.dumps(make_service(settings, filled_cache, link).get_status())

    assert json.loads(text)["evse"]["allowed_current_a"] == 16.0


# --- MQTT link layer -----------------------------------------------------------
def test_backoff_doubles_and_is_capped() -> None:
    assert next_backoff(1.0) == 2.0
    assert next_backoff(16.0) == 30.0
    assert next_backoff(BACKOFF_MAX_S) == BACKOFF_MAX_S


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(b"abc", b"abc"), (bytearray(b"abc"), b"abc"), ("abc", b"abc"), (None, b""), (12, b"12")],
)
def test_payload_bytes_normalises_input(raw: object, expected: bytes) -> None:
    assert payload_bytes(raw) == expected


def test_client_stores_messages_below_base_topic_only(cache: StateCache) -> None:
    client = MqttClient(Settings(base_topic="warp2/ABC"), cache)

    client.handle_message("warp2/ABC/evse/state", b"{}")
    client.handle_message("other/evse/state", b"{}")
    client.handle_message("warp2/ABCD/evse/state", b"{}")

    assert cache.topics() == ("evse/state",)


async def test_client_publish_without_connection_raises(cache: StateCache) -> None:
    client = MqttClient(Settings(), cache)

    assert client.connected is False
    with pytest.raises(NotConnectedError):
        await client.publish("evse/start_charging", "null")


def test_client_ignores_echo_of_own_command_topics(cache: StateCache) -> None:
    client = MqttClient(Settings(base_topic="warp2/ABC"), cache)

    for suffix in topics.COMMAND_TOPICS:
        client.handle_message(f"warp2/ABC/{suffix}", b"{}")

    assert cache.topics() == ()


class _RecordingClient:
    def __init__(self, error: BaseException | None = None, hang: bool = False) -> None:
        self.calls: list[dict[str, object]] = []
        self._error = error
        self._hang = hang

    async def publish(self, topic: str, **kwargs: object) -> None:
        self.calls.append({"topic": topic, **kwargs})
        if self._hang:
            await asyncio.sleep(60)
        if self._error:
            raise self._error


def _connected_client(cache: StateCache, fake: _RecordingClient) -> MqttClient:
    client = MqttClient(Settings(base_topic="warp2/ABC"), cache)
    client._client = fake  # type: ignore[assignment]
    client._connected = True
    return client


async def test_publish_uses_qos_1(cache: StateCache) -> None:
    fake = _RecordingClient()
    client = _connected_client(cache, fake)

    await client.publish("evse/start_charging", "null")

    assert fake.calls == [
        {"topic": "warp2/ABC/evse/start_charging", "payload": "null", "qos": 1, "retain": False}
    ]


async def test_publish_without_puback_raises(
    cache: StateCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tinkerforge_warp_mcp.mqtt_client.PUBLISH_TIMEOUT_S", 0.05)
    client = _connected_client(cache, _RecordingClient(hang=True))

    with pytest.raises(NotConnectedError, match="keine Bestätigung"):
        await client.publish("evse/stop_charging", "null")


def test_client_drops_oversized_payload(cache: StateCache) -> None:
    client = MqttClient(Settings(base_topic="warp2/ABC"), cache)

    client.handle_message("warp2/ABC/evse/state", b"x" * (MAX_PAYLOAD_BYTES + 1))
    client.handle_message("warp2/ABC/meters/1/values", b"[]")

    assert cache.topics() == ("meters/1/values",)
