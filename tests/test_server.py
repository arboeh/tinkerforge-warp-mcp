import asyncio
import json
import time

import aiomqtt
import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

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
from tinkerforge_warp_mcp.server import WarpService, build_server, create_server
from tinkerforge_warp_mcp.validation import ValidationError

from .conftest import CURRENT_CHARGE, FakeLink, payload, slots_payload

READ_TOOLS = {
    "get_charger_status",
    "get_meter_details",
    "get_charge_history",
    "get_charging_slots",
    "get_current_charge",
    "get_power_history",
}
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
    assert status["meter"].pop("age_s") >= 0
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
    assert "phases_active" in result["note"]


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
    assert tools["get_charger_status"].read_only_hint is True
    assert tools["get_meter_details"] is not None
    assert tools["get_meter_details"].read_only_hint is True
    assert tools["set_phase_switching"] is not None
    assert tools["set_phase_switching"].destructive_hint is True
    assert tools["control_charging"] is not None
    assert tools["control_charging"].destructive_hint is True
    assert tools["set_charging_current"] is not None
    assert tools["set_charging_current"].destructive_hint is True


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


async def test_meter_details_show_age(
    settings: Settings, filled_cache: StateCache, link: FakeLink
) -> None:
    result = make_service(settings, filled_cache, link).get_meter_details()

    assert result["meter"]["age_s"] >= 0


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        ("set_charging_current", {"current_ampere": 99}, "außerhalb des Bereichs"),
        ("set_phase_switching", {"phases": 2}, "nur 1 oder 3"),
        ("get_charge_history", {"limit": 99}, "außerhalb von 1 bis"),
        ("control_charging", {"action": "stop"}, "nicht gesendet"),
    ],
)
async def test_error_text_reaches_the_client(
    settings: Settings, cache: StateCache, tool: str, arguments: dict[str, object], expected: str
) -> None:
    server = build_server(settings, cache, FakeLink(connected=False))

    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)

    assert result.is_error
    assert expected in str(result.content)


async def test_read_only_mode_over_http_registers_no_write_tools() -> None:
    server = create_server(Settings(transport="http", http_host="warp.test", read_only=True))

    assert {tool.name for tool in await server.list_tools()} == READ_TOOLS


def test_meter_age_follows_the_values_not_the_id_list(settings: Settings, link: FakeLink) -> None:
    now = [0.0]
    cache = StateCache(clock=lambda: now[0])
    cache.set(topics.METERS_VALUE_IDS, b"[74]")  # sent once by MQTT
    now[0] = 3600.0
    cache.set(topics.METERS_VALUES, b"[7580]")

    result = make_service(settings, cache, link).get_meter_details()

    assert result["meter"]["age_s"] == 0.0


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

    with pytest.raises(NotConnectedError, match=r"keine Bestätigung.*Ergebnis unbekannt"):
        await client.publish("evse/stop_charging", "null")


async def test_publish_error_after_send_reports_unknown_result(cache: StateCache) -> None:
    client = _connected_client(cache, _RecordingClient(error=aiomqtt.MqttError("weg")))

    with pytest.raises(NotConnectedError, match=r"weg.*Ergebnis unbekannt"):
        await client.publish("evse/stop_charging", "null")


def test_client_caches_state_topics_only(cache: StateCache) -> None:
    client = MqttClient(Settings(base_topic="warp2/ABC"), cache)

    client.handle_message("warp2/ABC/foreign/topic", b"{}")
    client.handle_message("warp2/ABC/evse/state", b"{}")

    assert cache.topics() == ("evse/state",)


def test_client_drops_oversized_payload(cache: StateCache) -> None:
    client = MqttClient(Settings(base_topic="warp2/ABC"), cache)

    client.handle_message("warp2/ABC/evse/state", b"x" * (MAX_PAYLOAD_BYTES + 1))
    client.handle_message("warp2/ABC/meters/1/values", b"[]")

    assert cache.topics() == ("meters/1/values",)


# --- reads refresh the link, history, evcc note -------------------------------
async def test_read_tool_refreshes_only_state_topics(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    server = build_server(settings, cache, link)

    await server.call_tool("get_charger_status", {})

    assert link.refreshed
    assert topics.EVSE_STATE in link.refreshed[0]
    assert not set(link.refreshed[0]) & topics.COMMAND_TOPICS


async def test_history_tool_returns_sessions(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    cache.set(
        topics.LAST_CHARGES,
        payload(
            [{"timestamp_minutes": 0, "charge_duration": 60, "user_id": 0, "energy_charged": 1.5}]
        ),
    )

    history = make_service(settings, cache, link).get_charge_history(10)

    assert history["summary"]["count"] == 1
    assert history["sessions"][0]["energy_kwh"] == 1.5


def test_history_without_data_reports_error(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    history = make_service(settings, cache, link).get_charge_history(10)

    assert "error" in history


@pytest.mark.parametrize("limit", [0, 31, True, "5"])
def test_history_rejects_bad_limit(
    settings: Settings, cache: StateCache, link: FakeLink, limit: object
) -> None:
    with pytest.raises(ValidationError):
        make_service(settings, cache, link).get_charge_history(limit)


async def test_write_results_warn_about_evcc(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    service = make_service(settings, cache, link)

    results = [
        await service.set_charging_current(8),
        await service.control_charging("stop"),
        await service.set_phase_switching(1),
    ]

    assert all("evcc" in result["note"] for result in results)


def test_http_connection_info_names_host_not_broker(cache: StateCache) -> None:
    settings = Settings(transport="http", http_host="warp3.local")

    status = make_service(settings, cache, FakeLink(connected=False)).get_status()

    assert status["connection"]["transport"] == "http"
    assert status["connection"]["host"] == "warp3.local"
    assert "broker" not in status["connection"]
    assert "warp3.local" in status["hint"]
    assert "MQTT" not in status["hint"]


def test_history_without_meter_has_no_energy_total(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    cache.set(
        topics.LAST_CHARGES,
        payload(
            [
                {
                    "timestamp_minutes": 29959969,
                    "charge_duration": 242624,
                    "user_id": 0,
                    "energy_charged": None,
                    "charger_name": "x",
                }
            ]
        ),
    )

    history = make_service(settings, cache, link).get_charge_history(10)

    assert history["summary"] == {
        "count": 1,
        "count_with_energy": 0,
        "energy_total_kwh": None,
        "energy_avg_kwh": None,
    }
    assert "Zähler" in history["note"]


def test_current_command_uses_documented_topic() -> None:
    assert topics.EVSE_SET_EXTERNAL_CURRENT == "evse/external_current_update"


@pytest.mark.parametrize(("second", "partial"), [("null", True), ("2.0", False)])
def test_history_summary_marks_partial_totals(
    settings: Settings, cache: StateCache, link: FakeLink, second: str, partial: bool
) -> None:
    entries = f'[{{"energy_charged": 3.0}}, {{"energy_charged": {second}}}]'
    cache.set(topics.LAST_CHARGES, entries.encode())

    result = make_service(settings, cache, link).get_charge_history(10)

    assert result["summary"]["count_with_energy"] == (1 if partial else 2)
    assert ("note" in result) is partial


# --- 1.1 read values ---------------------------------------------------------
def test_charging_slots_name_the_limiting_source(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    cache.set(topics.EVSE_SLOTS, slots_payload(s0=(16000, True), s8=(0, True), s9=(6000, False)))

    result = make_service(settings, cache, link).get_charging_slots()

    assert result["limit_a"] == 0.0
    assert result["limited_by"] == ["external"]
    assert [s["name"] for s in result["active_slots"]] == ["incoming_cable", "external"]


def test_charging_slots_without_data_names_next_step(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    result = make_service(settings, cache, link).get_charging_slots()

    assert "erneut" in result["error"]


def test_current_charge_running_and_idle(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    service = make_service(settings, cache, link)
    cache.set(topics.CURRENT_CHARGE, payload(CURRENT_CHARGE))

    running = service.get_current_charge()
    cache.set(topics.CURRENT_CHARGE, payload({**CURRENT_CHARGE, "user_id": -1}))
    idle = service.get_current_charge()

    assert running["running"] is True
    assert running["charge"]["user_id"] == 0
    assert running["charge"]["duration_s"] > 0
    assert idle["running"] is False
    assert "charge" not in idle


def test_power_history_over_mqtt_explains_http(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    result = make_service(settings, cache, link).get_power_history(48)

    assert "WARP_TRANSPORT=http" in result["error"]


def test_power_history_over_http(cache: StateCache, link: FakeLink) -> None:
    http = Settings(transport="http", http_host="warp.test")
    cache.set(topics.POWER_HISTORY, payload({"offset": 0, "samples": [1000] * 15 + [2000] * 15}))

    result = make_service(http, cache, link).get_power_history(48)

    assert result["max_w"] == 2000
    assert [h["avg_w"] for h in result["hours"]] == [1000, 2000]


@pytest.mark.parametrize("hours", [0, 49, 1.5, True])
def test_power_history_rejects_bad_hours(
    settings: Settings, cache: StateCache, link: FakeLink, hours: object
) -> None:
    with pytest.raises(ValidationError):
        make_service(settings, cache, link).get_power_history(hours)


async def test_every_tool_has_a_title(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    tools = await build_server(settings, cache, link).list_tools()

    assert all(tool.title for tool in tools)


async def test_new_read_tools_through_server(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    server = build_server(settings, cache, link)

    async with Client(server) as client:
        for name in ("get_charging_slots", "get_current_charge", "get_power_history"):
            assert not (await client.call_tool(name, {})).is_error

    assert (topics.EVSE_SLOTS,) in link.refreshed
    assert (topics.CURRENT_CHARGE,) in link.refreshed
    assert (topics.POWER_HISTORY,) not in link.refreshed  # MQTT never has it


# --- hostile or missing device data ------------------------------------------
def test_slots_with_unknown_active_limit_carry_a_note(
    settings: Settings, cache: StateCache, link: FakeLink
) -> None:
    cache.set(
        topics.EVSE_SLOTS,
        payload([{"max_current": None, "active": True}, {"max_current": 16000, "active": True}]),
    )

    result = make_service(settings, cache, link).get_charging_slots()

    assert result["limit_a"] == 16.0
    assert "unbekannt" in result["note"]


@pytest.mark.parametrize("minutes", [1e307, int(time.time() // 60) + 60])
def test_current_charge_with_impossible_start_has_no_duration(
    settings: Settings, cache: StateCache, link: FakeLink, minutes: float
) -> None:
    cache.set(topics.CURRENT_CHARGE, payload({**CURRENT_CHARGE, "timestamp_minutes": minutes}))

    result = make_service(settings, cache, link).get_current_charge()

    assert result["running"] is True
    assert result["charge"]["duration_s"] is None


@pytest.mark.parametrize("tool", ["get_charging_slots", "get_current_charge", "get_power_history"])
def test_path_not_served_over_http_is_named(cache: StateCache, link: FakeLink, tool: str) -> None:
    service = make_service(Settings(transport="http", http_host="warp.test"), cache, link)
    args = (48,) if tool == "get_power_history" else ()

    result = getattr(service, tool)(*args)

    assert "liefert" in result["error"]
    assert "erneut" not in result["error"]
    assert "hint" not in result


@pytest.mark.parametrize(
    ("tool", "topic", "raw"),
    [
        ("get_current_charge", topics.CURRENT_CHARGE, payload(CURRENT_CHARGE)),
        ("get_power_history", topics.POWER_HISTORY, payload({"offset": 0, "samples": [1]})),
    ],
)
def test_cached_values_without_connection_are_marked(
    cache: StateCache, tool: str, topic: str, raw: bytes
) -> None:
    cache.set(topic, raw)
    service = make_service(
        Settings(transport="http", http_host="warp.test"), cache, FakeLink(connected=False)
    )
    args = (48,) if tool == "get_power_history" else ()

    result = getattr(service, tool)(*args)

    assert result["connection"]["connected"] is False
    assert "veraltet" in result["hint"]
    assert "age_s" in result
