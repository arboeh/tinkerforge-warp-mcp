# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""FastMCP server: resources and tools on top of the cache and the MQTT link."""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Annotated, Any, Literal, Protocol

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from . import topics
from .cache import StateCache
from .config import ABSOLUTE_MAX_CURRENT_A, MIN_CHARGE_CURRENT_A, Settings
from .models import MeterSnapshot
from .mqtt_client import MqttClient, NotConnectedError, WarpLink
from .parsing import (
    ParseError,
    parse_charge_limits,
    parse_evse_state,
    parse_meter,
    parse_power_manager_state,
)
from .validation import (
    ALLOWED_PHASES,
    effective_max_current_a,
    validate_action,
    validate_current_a,
    validate_phases,
)

SERVER_NAME = "tinkerforge-warp-mcp"
INSTRUCTIONS = (
    "Reads and controls a Tinkerforge WARP wallbox over MQTT. "
    "Call get_charger_status first. Values come from a cache filled by MQTT messages; "
    "check 'age_s' to see how old they are. Write tools change real hardware: "
    "only use them when the user asked for it."
)
METER_INCOMPLETE = (
    "Zählerdaten unvollständig: value_ids und values wurden noch nicht beide empfangen."
)

# Lazy aliases (PEP 695): FastMCP is only subscripted when a type checker asks.
type McpServer = FastMCP[Any]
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
    def get_status(self) -> dict[str, Any]:
        result = self._envelope()
        result["evse"] = self._section(topics.EVSE_STATE, parse_evse_state)
        result["power_manager"] = self._section(
            topics.POWER_MANAGER_STATE, parse_power_manager_state
        )
        result["charge_limits"] = self._section(topics.CHARGE_LIMITS_STATE, parse_charge_limits)
        meter, meter_error = self._meter()
        if meter is not None:
            summary = meter.as_dict()
            result["meter"] = {
                "power_total_kw": summary["power_total_kw"],
                "energy_total_kwh": summary["energy_total_kwh"],
            }
        else:
            result["meter"] = {"error": meter_error}
        return result

    def get_meter_details(self) -> dict[str, Any]:
        result = self._envelope()
        meter, meter_error = self._meter()
        result["meter"] = meter.as_dict() if meter is not None else {"error": meter_error}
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
            "note": "Befehl gesendet. Mit get_charger_status prüfen, ob das Fahrzeug folgt.",
        }

    async def control_charging(self, action: object) -> dict[str, Any]:
        valid = validate_action(action)
        suffix = topics.EVSE_START_CHARGING if valid == "start" else topics.EVSE_STOP_CHARGING
        await self._send(suffix, "null")
        return {"sent": True, "action": valid}

    async def set_phase_switching(self, phases: object) -> dict[str, Any]:
        valid = validate_phases(phases)
        await self._send(
            topics.POWER_MANAGER_EXTERNAL_CONTROL_UPDATE, json.dumps({"phases_wanted": valid})
        )
        return {
            "sent": True,
            "phases_wanted": valid,
            "note": "UNGEPRÜFT: Topic stammt aus der WARP-Doku, nicht von echter Hardware. "
            "Mit get_charger_status (power_manager.phases_active) prüfen.",
        }

    # --- helpers -----------------------------------------------------------
    async def _send(self, suffix: str, payload: str) -> None:
        if not self._link.connected:
            raise NotConnectedError(
                f"Keine Verbindung zum MQTT-Broker ({self._broker()}); Befehl wurde nicht gesendet."
            )
        await self._link.publish(suffix, payload)

    def _broker(self) -> str:
        return f"{self._settings.mqtt_host}:{self._settings.mqtt_port}"

    def _envelope(self) -> dict[str, Any]:
        """Connection info plus an availability hint, shared by the read tools."""
        result: dict[str, Any] = {"connection": self._connection_info()}
        hint = self._availability_hint()
        if hint:
            result["hint"] = hint
        return result

    def _connection_info(self) -> dict[str, Any]:
        return {
            "connected": self._link.connected,
            "broker": self._broker(),
            "base_topic": self._settings.base_topic,
            "read_only": self._settings.read_only,
        }

    def _availability_hint(self) -> str | None:
        if not self._link.connected:
            text = (
                f"Keine Verbindung zum MQTT-Broker {self._settings.mqtt_host}:"
                f"{self._settings.mqtt_port}; es wird weiter versucht."
            )
            if self._link.last_error:
                text += f" Letzter Fehler: {self._link.last_error}."
            if len(self._cache):
                text += " Die Werte stammen aus dem Cache und können veraltet sein (siehe age_s)."
            return text
        if not len(self._cache):
            return (
                "Verbunden, aber noch keine Daten von der Wallbox empfangen. "
                "WARP_BASE_TOPIC prüfen und kurz warten."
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

    def _meter(self) -> tuple[MeterSnapshot | None, str | None]:
        ids = self._cache.get(topics.METERS_VALUE_IDS)
        values = self._cache.get(topics.METERS_VALUES)
        if ids is None or values is None:
            return None, METER_INCOMPLETE
        try:
            return parse_meter(ids.payload, values.payload), None
        except ParseError as err:
            return None, str(err)


def build_server(
    settings: Settings,
    cache: StateCache,
    link: WarpLink,
    *,
    lifespan: LifespanFactory | None = None,
) -> McpServer:
    """Create the MCP server; in read-only mode the write tools are not registered."""
    service = WarpService(settings, cache, link)
    mcp: McpServer = FastMCP(
        SERVER_NAME,
        instructions=INSTRUCTIONS,
        lifespan=lifespan,
        log_level=settings.log_level,
    )
    _register_resources(mcp, service)
    _register_read_tools(mcp, service)
    if not settings.read_only:
        _register_write_tools(mcp, service)
    return mcp


def create_server(settings: Settings) -> McpServer:
    """Wire the real MQTT client; it runs as a background task for the server lifetime."""
    cache = StateCache()
    client = MqttClient(settings, cache)

    @asynccontextmanager
    async def lifespan(_server: McpServer) -> AsyncIterator[None]:
        task = asyncio.create_task(client.run(), name="warp-mqtt")
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    return build_server(settings, cache, client, lifespan=lifespan)


def _register_resources(mcp: McpServer, service: WarpService) -> None:
    @mcp.resource("warp://status/summary", mime_type="application/json")
    def status_summary() -> str:
        """Current charger status as JSON."""
        return json.dumps(service.get_status(), ensure_ascii=False, indent=2)

    @mcp.resource("warp://config/limits", mime_type="application/json")
    def config_limits() -> str:
        """Active current limits, allowed phases and read-only flag as JSON."""
        return json.dumps(service.get_limits(), ensure_ascii=False, indent=2)


def _register_read_tools(mcp: McpServer, service: WarpService) -> None:
    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    @mcp.tool(annotations=read_only)
    def get_charger_status() -> dict[str, Any]:
        """Charger state (IEC 61851), allowed current, phases, charge limits, meter summary."""
        return service.get_status()

    @mcp.tool(annotations=read_only)
    def get_meter_details() -> dict[str, Any]:
        """Voltage, current and power per phase plus total power (kW) and energy (kWh)."""
        return service.get_meter_details()


def _register_write_tools(mcp: McpServer, service: WarpService) -> None:
    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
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
        return await service.set_charging_current(current_ampere)

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
        )
    )
    async def control_charging(action: Literal["start", "stop"]) -> dict[str, Any]:
        """Start or stop a charging session."""
        return await service.control_charging(action)

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False
        )
    )
    async def set_phase_switching(
        phases: Annotated[
            int,
            Field(strict=True, description="Wanted number of phases: 1 or 3."),
        ],
    ) -> dict[str, Any]:
        """Switch between 1-phase and 3-phase charging (UNVERIFIED topic, needs hardware test)."""
        return await service.set_phase_switching(phases)
