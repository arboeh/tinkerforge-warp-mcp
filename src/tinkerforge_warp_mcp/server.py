# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""MCP server: resources and tools on top of the cache and the MQTT or HTTP link."""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Annotated, Any, Literal, Protocol

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__, topics
from .cache import StateCache
from .config import ABSOLUTE_MAX_CURRENT_A, MIN_CHARGE_CURRENT_A, Settings
from .http_client import HttpLink
from .models import MeterSnapshot
from .mqtt_client import MqttClient, NotConnectedError, WarpLink
from .parsing import (
    ParseError,
    parse_charge_history,
    parse_charge_limits,
    parse_charging_slots,
    parse_current_charge,
    parse_evse_state,
    parse_meter,
    parse_power_history,
    parse_power_manager_state,
)
from .validation import (
    ALLOWED_PHASES,
    ValidationError,
    effective_max_current_a,
    validate_action,
    validate_current_a,
    validate_hours,
    validate_limit,
    validate_phases,
)

SERVER_NAME = "tinkerforge-warp-mcp"
INSTRUCTIONS = (
    "Reads and controls a Tinkerforge WARP wallbox over MQTT or HTTP. "
    "Call get_charger_status first. Values come from a cache filled by the wallbox; "
    "check 'age_s' to see how old they are. Write tools change real hardware: "
    "only use them when the user asked for it. If evcc or another energy manager controls "
    "the wallbox, it can override written values at any time."
)
EVCC_NOTE = "Steuert evcc oder ein anderes System die Wallbox, kann es den Wert überschreiben."
STATUS_TOPICS = (
    topics.EVSE_STATE,
    topics.POWER_MANAGER_STATE,
    topics.POWER_MANAGER_LOW_LEVEL_STATE,
    topics.CHARGE_LIMITS_STATE,
    topics.METERS_VALUE_IDS,
    topics.METERS_VALUES,
)
METER_TOPICS = (topics.METERS_VALUE_IDS, topics.METERS_VALUES)
NOT_RECEIVED = (
    "Noch keine Daten auf {topic} empfangen: Verbindung mit get_charger_status prüfen "
    "und erneut abfragen."
)
NOT_SERVED = (
    "Die Wallbox liefert {topic} nicht verwertbar: kein Zähler, ältere Firmware, zu große "
    "Antwort oder falsche Adresse in WARP_HTTP_HOST."
)
UNKNOWN_LIMIT_NOTE = (
    "Mindestens eine aktive Grenze ist unbekannt: die echte Grenze kann unter limit_a liegen."
)
CLOCK_TOLERANCE_S = 300
HISTORY_NEEDS_HTTP = (
    "Den Leistungsverlauf liefert die Wallbox nur über HTTP: "
    "WARP_TRANSPORT=http und WARP_HTTP_HOST setzen."
)
METER_INCOMPLETE = (
    "Zählerdaten unvollständig: value_ids und values wurden noch nicht beide empfangen."
)

# Lazy aliases (PEP 695): MCPServer is only subscripted when a type checker asks.
type McpServer = MCPServer[Any]
type LifespanFactory = Callable[[McpServer], AbstractAsyncContextManager[None]]


class _Serializable(Protocol):
    def as_dict(self) -> dict[str, object]: ...


class WarpService:
    """All tool and resource logic, independent of the MCP framework."""

    def __init__(self, settings: Settings, cache: StateCache, link: WarpLink) -> None:
        self._settings = settings
        self._cache = cache
        self._link = link
        self._max_current_a = effective_max_current_a(settings.max_current_a)

    # --- reads -------------------------------------------------------------
    async def refresh(self, suffixes: tuple[str, ...]) -> None:
        await self._link.refresh(suffixes)

    def get_charge_history(self, limit: object) -> dict[str, Any]:
        count = validate_limit(limit)
        result = self._envelope()
        entry = self._cache.get(topics.LAST_CHARGES)
        if entry is None:
            return {**result, "error": "Noch keine Ladehistorie von der Wallbox empfangen."}
        try:
            sessions = parse_charge_history(entry.payload, count)
        except ParseError as err:
            return {**result, "error": str(err)}
        energies = [s.energy_kwh for s in sessions if s.energy_kwh is not None]
        total = round(sum(energies), 3) if energies else None
        note = None
        if sessions and not energies:
            note = "Keine Energiewerte: die Wallbox hat für diese Ladungen keinen Zähler erfasst."
        elif len(energies) < len(sessions):
            note = (
                f"Summe und Mittelwert nur aus {len(energies)} von {len(sessions)} Ladungen: "
                "für die übrigen fehlt der Energiewert."
            )
        return {
            **result,
            "sessions": [session.as_dict() for session in sessions],
            "summary": {
                "count": len(sessions),
                "count_with_energy": len(energies),
                "energy_total_kwh": total,
                "energy_avg_kwh": None if total is None else round(total / len(energies), 3),
            },
            **({"note": note} if note else {}),
            "age_s": round(self._cache.age_s(entry), 1),
        }

    def get_charging_slots(self) -> dict[str, Any]:
        result = self._envelope()
        entry = self._cache.get(topics.EVSE_SLOTS)
        if entry is None:
            return self._missing(result, topics.EVSE_SLOTS)
        try:
            slots = parse_charging_slots(entry.payload)
        except ParseError as err:
            return {**result, "error": str(err)}
        active = [slot for slot in slots if slot.active]
        currents = [s.max_current_a for s in active if s.max_current_a is not None]
        limit = min(currents, default=None)
        return {
            **result,
            "limit_a": limit,
            "limited_by": [
                s.name for s in active if limit is not None and s.max_current_a == limit
            ],
            "active_slots": [slot.as_dict() for slot in active],
            **({"note": UNKNOWN_LIMIT_NOTE} if len(currents) < len(active) else {}),
            "age_s": round(self._cache.age_s(entry), 1),
        }

    def get_current_charge(self) -> dict[str, Any]:
        result = self._envelope()
        entry = self._cache.get(topics.CURRENT_CHARGE)
        if entry is None:
            return self._missing(result, topics.CURRENT_CHARGE)
        try:
            charge = parse_current_charge(entry.payload)
        except ParseError as err:
            return {**result, "error": str(err)}
        result["age_s"] = round(self._cache.age_s(entry), 1)
        if charge is None:
            return {**result, "running": False}
        duration = None
        if charge.start_minutes is not None:
            elapsed = datetime.now(UTC).timestamp() - charge.start_minutes * 60
            if elapsed >= -CLOCK_TOLERANCE_S:  # further ahead: a clock is wrong
                duration = max(0, round(elapsed))
        return {**result, "running": True, "charge": {**charge.as_dict(), "duration_s": duration}}

    def get_power_history(self, hours: object) -> dict[str, Any]:
        span = validate_hours(hours)
        result = self._envelope()
        if self._settings.transport != "http":
            return {**result, "error": HISTORY_NEEDS_HTTP}
        entry = self._cache.get(topics.POWER_HISTORY)
        if entry is None:
            return self._missing(result, topics.POWER_HISTORY)
        age_s = self._cache.age_s(entry)
        received = datetime.now(UTC) - timedelta(seconds=age_s)
        try:
            history = parse_power_history(entry.payload, span, received)
        except ParseError as err:
            return {**result, "error": str(err)}
        return {
            **result,
            "max_w": max((h.max_w for h in history if h.max_w is not None), default=None),
            "hours": [hour.as_dict() for hour in history],
            "age_s": round(age_s, 1),
        }

    def get_status(self) -> dict[str, Any]:
        result = self._envelope()
        result["evse"] = self._section(topics.EVSE_STATE, parse_evse_state)
        low_level = self._cache.get(topics.POWER_MANAGER_LOW_LEVEL_STATE)
        result["power_manager"] = self._section(
            topics.POWER_MANAGER_STATE,
            partial(
                parse_power_manager_state,
                low_level=None if low_level is None else low_level.payload,
            ),
        )
        result["charge_limits"] = self._section(topics.CHARGE_LIMITS_STATE, parse_charge_limits)
        meter, meter_error = self._meter()
        if meter is not None:
            summary = meter.as_dict()
            result["meter"] = {
                "power_total_kw": summary["power_total_kw"],
                "energy_total_kwh": summary["energy_total_kwh"],
                "age_s": self._meter_age_s(),
            }
        else:
            result["meter"] = {"error": meter_error}
        return result

    def get_meter_details(self) -> dict[str, Any]:
        result = self._envelope()
        meter, meter_error = self._meter()
        if meter is not None:
            result["meter"] = {**meter.as_dict(), "age_s": self._meter_age_s()}
        else:
            result["meter"] = {"error": meter_error}
        return result

    def get_limits(self) -> dict[str, Any]:
        return {
            "read_only": self._settings.read_only,
            "base_topic": self._settings.base_topic,
            "current_a": {
                "min": MIN_CHARGE_CURRENT_A,
                "max": self._max_current_a,
                "configured_max": self._settings.max_current_a,
                "absolute_max": ABSOLUTE_MAX_CURRENT_A,
                "stop_value": 0,
            },
            "phases": list(ALLOWED_PHASES),
        }

    # --- writes ------------------------------------------------------------
    async def set_charging_current(self, current_a: object) -> dict[str, Any]:
        milliamps = validate_current_a(current_a, self._max_current_a)
        await self._send(topics.EVSE_SET_EXTERNAL_CURRENT, json.dumps({"current": milliamps}))
        return {
            "sent": True,
            "current_a": milliamps / 1000,
            "note": "Befehl gesendet. Mit get_charger_status prüfen, ob das Fahrzeug folgt. "
            + EVCC_NOTE,
        }

    async def control_charging(self, action: object) -> dict[str, Any]:
        valid = validate_action(action)
        suffix = topics.EVSE_START_CHARGING if valid == "start" else topics.EVSE_STOP_CHARGING
        await self._send(suffix, "null")
        return {"sent": True, "action": valid, "note": EVCC_NOTE}

    async def set_phase_switching(self, phases: object) -> dict[str, Any]:
        valid = validate_phases(phases)
        await self._send(
            topics.POWER_MANAGER_EXTERNAL_CONTROL_UPDATE, json.dumps({"phases_wanted": valid})
        )
        return {
            "sent": True,
            "phases_wanted": valid,
            "note": "Befehl gesendet. Mit get_charger_status (power_manager.phases_active) prüfen. "
            + EVCC_NOTE,
        }

    # --- helpers -----------------------------------------------------------
    async def _send(self, suffix: str, payload: str) -> None:
        await self._link.refresh((topics.EVSE_STATE,))  # HTTP: retry before refusing
        if not self._link.connected:
            raise NotConnectedError(
                f"Keine Verbindung {self._peer()}; Befehl wurde nicht gesendet."
            )
        await self._link.publish(suffix, payload)

    def _peer(self) -> str:
        if self._settings.transport == "http":
            return f"zur WARP unter {self._settings.http_host} (HTTP)"
        return f"zum MQTT-Broker {self._settings.mqtt_host}:{self._settings.mqtt_port}"

    def _missing(self, result: dict[str, Any], topic: str) -> dict[str, Any]:
        """Over HTTP an answering wallbox without cached data will not send it later either."""
        if self._settings.transport == "http" and self._link.connected:
            rest = {key: value for key, value in result.items() if key != "hint"}
            return {**rest, "error": NOT_SERVED.format(topic=topic)}
        return {**result, "error": NOT_RECEIVED.format(topic=topic)}

    def _envelope(self) -> dict[str, Any]:
        """Connection info plus an availability hint, shared by the read tools."""
        result: dict[str, Any] = {"connection": self._connection_info()}
        hint = self._availability_hint()
        if hint:
            result["hint"] = hint
        return result

    def _connection_info(self) -> dict[str, Any]:
        settings = self._settings
        if settings.transport == "http":
            peer = {"host": settings.http_host}
        else:
            peer = {
                "broker": f"{settings.mqtt_host}:{settings.mqtt_port}",
                "base_topic": settings.base_topic,
            }
        return {
            "connected": self._link.connected,
            "transport": settings.transport,
            **peer,
            "read_only": settings.read_only,
        }

    def _availability_hint(self) -> str | None:
        if not self._link.connected:
            text = f"Keine Verbindung {self._peer()}; es wird weiter versucht."
            if self._link.last_error:
                text += f" Letzter Fehler: {self._link.last_error}."
            if len(self._cache):
                text += " Die Werte stammen aus dem Cache und können veraltet sein (siehe age_s)."
            return text
        if not len(self._cache):
            check = "WARP_HTTP_HOST" if self._settings.transport == "http" else "WARP_BASE_TOPIC"
            return (
                "Verbunden, aber noch keine Daten von der Wallbox empfangen. "
                f"{check} prüfen und kurz warten."
            )
        return None

    def _section(
        self, suffix: str, parser: Callable[[bytes], _Serializable]
    ) -> dict[str, object] | None:
        entry = self._cache.get(suffix)
        if entry is None:
            return None
        try:
            data = parser(entry.payload).as_dict()
        except ParseError as err:
            return {"error": str(err)}
        return {**data, "age_s": round(self._cache.age_s(entry), 1)}

    def _meter_age_s(self) -> float:
        """Age of the measured values; MQTT sends the id list only rarely."""
        entry = self._cache.get(topics.METERS_VALUES)
        return 0.0 if entry is None else round(self._cache.age_s(entry), 1)

    def _meter(self) -> tuple[MeterSnapshot | None, str | None]:
        ids = self._cache.get(topics.METERS_VALUE_IDS)
        values = self._cache.get(topics.METERS_VALUES)
        if ids is None or values is None:
            return None, METER_INCOMPLETE
        try:
            return parse_meter(ids.payload, values.payload), None
        except ParseError as err:
            return None, str(err)


@contextlib.contextmanager
def _tool_errors() -> Iterator[None]:
    """mcp 2.x passes only ``ToolError`` texts to the client, anything else is hidden."""
    try:
        yield
    except (ValidationError, NotConnectedError) as err:
        raise ToolError(str(err)) from err


def build_server(
    settings: Settings,
    cache: StateCache,
    link: WarpLink,
    *,
    lifespan: LifespanFactory | None = None,
) -> McpServer:
    """Create the MCP server; in read-only mode the write tools are not registered."""
    service = WarpService(settings, cache, link)
    mcp: McpServer = MCPServer(
        SERVER_NAME,
        instructions=INSTRUCTIONS,
        version=__version__,
        lifespan=lifespan,
        log_level=settings.log_level,
    )
    _register_resources(mcp, service)
    _register_read_tools(mcp, service)
    _register_history_tool(mcp, service, settings)
    if not settings.read_only:
        _register_write_tools(mcp, service)
    return mcp


def create_server(settings: Settings) -> McpServer:
    """Wire the configured transport for the lifetime of the server."""
    cache = StateCache()
    if settings.transport == "http":
        http = HttpLink(settings, cache)

        @asynccontextmanager
        async def http_lifespan(_server: McpServer) -> AsyncIterator[None]:
            try:
                yield
            finally:
                await http.aclose()

        return build_server(settings, cache, http, lifespan=http_lifespan)

    client = MqttClient(settings, cache)

    @asynccontextmanager
    async def mqtt_lifespan(_server: McpServer) -> AsyncIterator[None]:
        task = asyncio.create_task(client.run(), name="warp-mqtt")
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    return build_server(settings, cache, client, lifespan=mqtt_lifespan)


def _register_resources(mcp: McpServer, service: WarpService) -> None:
    @mcp.resource("warp://status/summary", mime_type="application/json")
    async def status_summary() -> str:
        """Current charger status as JSON."""
        await service.refresh(STATUS_TOPICS)
        return json.dumps(service.get_status(), ensure_ascii=False, indent=2)

    @mcp.resource("warp://config/limits", mime_type="application/json")
    def config_limits() -> str:
        """Active current limits, allowed phases and read-only flag as JSON."""
        return json.dumps(service.get_limits(), ensure_ascii=False, indent=2)


def _register_read_tools(mcp: McpServer, service: WarpService) -> None:
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    @mcp.tool(title="Wallbox-Status", annotations=read_only)
    async def get_charger_status() -> dict[str, Any]:
        """Charger state (IEC 61851), allowed current, phases, charge limits, meter summary."""
        await service.refresh(STATUS_TOPICS)
        return service.get_status()

    @mcp.tool(title="Zählerwerte", annotations=read_only)
    async def get_meter_details() -> dict[str, Any]:
        """Voltage, current and power per phase plus total power (kW) and energy (kWh)."""
        await service.refresh(METER_TOPICS)
        return service.get_meter_details()

    @mcp.tool(title="Ladehistorie", annotations=read_only)
    async def get_charge_history(
        limit: Annotated[
            int,
            Field(strict=True, description="Number of past charges, newest first: 1 to 30."),
        ] = 10,
    ) -> dict[str, Any]:
        """Past charging sessions (start, duration, kWh, user id) with a summary."""
        await service.refresh((topics.LAST_CHARGES,))
        with _tool_errors():
            return service.get_charge_history(limit)

    @mcp.tool(title="Stromgrenzen", annotations=read_only)
    async def get_charging_slots() -> dict[str, Any]:
        """Active current limits of the wallbox and which source sets the lowest one."""
        await service.refresh((topics.EVSE_SLOTS,))
        return service.get_charging_slots()

    @mcp.tool(title="Laufende Ladung", annotations=read_only)
    async def get_current_charge() -> dict[str, Any]:
        """Open charge since the vehicle was plugged in (start, duration, user id), if any."""
        await service.refresh((topics.CURRENT_CHARGE,))
        return service.get_current_charge()


def _register_history_tool(mcp: McpServer, service: WarpService, settings: Settings) -> None:
    @mcp.tool(
        title="Leistungsverlauf",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    async def get_power_history(
        hours: Annotated[
            int,
            Field(strict=True, description="Hours back from the newest value: 1 to 48."),
        ] = 48,
    ) -> dict[str, Any]:
        """Meter power of the last 48 hours as average and maximum per hour. HTTP transport only."""
        if settings.transport == "http":
            await service.refresh((topics.POWER_HISTORY,))
        with _tool_errors():
            return service.get_power_history(hours)


def _register_write_tools(mcp: McpServer, service: WarpService) -> None:
    @mcp.tool(
        title="Ladestrom setzen",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def set_charging_current(
        current_ampere: Annotated[
            float,
            Field(
                strict=True,
                allow_inf_nan=False,
                description="Charging current in ampere: 0 stops charging, otherwise 6 up to "
                "the configured maximum (default 16, never above 32).",
            ),
        ],
    ) -> dict[str, Any]:
        """Set the external charging current limit of the wallbox."""
        with _tool_errors():
            return await service.set_charging_current(current_ampere)

    @mcp.tool(
        title="Ladung starten oder stoppen",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            idempotent_hint=False,
            open_world_hint=False,
        ),
    )
    async def control_charging(action: Literal["start", "stop"]) -> dict[str, Any]:
        """Start or stop a charging session."""
        with _tool_errors():
            return await service.control_charging(action)

    @mcp.tool(
        title="Phasen umschalten",
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
        ),
    )
    async def set_phase_switching(
        phases: Annotated[
            int,
            Field(strict=True, description="Wanted number of phases: 1 or 3."),
        ],
    ) -> dict[str, Any]:
        """Switch between 1-phase and 3-phase charging."""
        with _tool_errors():
            return await service.set_phase_switching(phases)
