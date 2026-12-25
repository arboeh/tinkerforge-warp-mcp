# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Runtime configuration from environment variables and CLI flags (CLI wins)."""

from __future__ import annotations

import argparse
import math
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final, Literal, cast, get_args

import httpx2

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
Transport = Literal["mqtt", "http"]

DEFAULT_HOST: Final = "localhost"
DEFAULT_PORT: Final = 1883
DEFAULT_BASE_TOPIC: Final = "warp"
DEFAULT_MAX_CURRENT_A: Final = 16.0
DEFAULT_LOG_LEVEL: Final = "INFO"

#: Lowest sensible charging current (IEC 61851 minimum) in ampere.
MIN_CHARGE_CURRENT_A: Final = 6.0
#: Hard ceiling for any configured or requested current in ampere.
ABSOLUTE_MAX_CURRENT_A: Final = 32.0

_HOST_PATTERN: Final = re.compile(r"(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9._-]+)(:\d{1,5})?")
_TRUE_VALUES: Final = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES: Final = frozenset({"0", "false", "no", "off"})


class ConfigError(ValueError):
    """Raised when the configuration is invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable server settings."""

    mqtt_host: str = DEFAULT_HOST
    mqtt_port: int = DEFAULT_PORT
    mqtt_user: str | None = None
    mqtt_password: str | None = field(default=None, repr=False)
    base_topic: str = DEFAULT_BASE_TOPIC
    read_only: bool = False
    max_current_a: float = DEFAULT_MAX_CURRENT_A
    log_level: LogLevel = "INFO"
    transport: Transport = "mqtt"
    http_host: str | None = None
    http_user: str | None = None
    http_password: str | None = field(default=None, repr=False)


def load_settings(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
) -> Settings:
    """Build :class:`Settings`; CLI flags override environment variables."""
    args = _build_parser().parse_args(argv)
    environment = os.environ if env is None else env

    def pick(cli_value: str | None, env_key: str) -> str | None:
        for candidate in (cli_value, environment.get(env_key)):
            if candidate is not None and candidate != "":
                return candidate
        return None

    host = (pick(args.mqtt_host, "WARP_MQTT_HOST") or DEFAULT_HOST).strip()
    if not host:
        raise ConfigError("WARP_MQTT_HOST darf nicht leer sein.")

    transport = _parse_transport(pick(args.transport, "WARP_TRANSPORT"))
    http_host = _parse_http_host(pick(args.http_host, "WARP_HTTP_HOST"))
    http_user = pick(args.http_user, "WARP_HTTP_USER")
    http_password = pick(args.http_password, "WARP_HTTP_PASSWORD")
    if http_user is not None and not (http_user.isascii() and http_user.isprintable()):
        raise ConfigError(
            "WARP_HTTP_USER: nur druckbare ASCII-Zeichen (keine Umlaute oder Steuerzeichen)."
        )
    if transport == "http":
        if http_host is None:
            raise ConfigError("WARP_TRANSPORT=http braucht WARP_HTTP_HOST.")
        if (http_user is None) != (http_password is None):
            raise ConfigError("WARP_HTTP_USER und WARP_HTTP_PASSWORD nur gemeinsam setzen.")

    return Settings(
        transport=transport,
        http_host=http_host,
        http_user=http_user,
        http_password=http_password,
        mqtt_host=host,
        mqtt_port=_parse_port(pick(args.mqtt_port, "WARP_MQTT_PORT")),
        mqtt_user=pick(args.mqtt_user, "WARP_MQTT_USER"),
        mqtt_password=pick(args.mqtt_password, "WARP_MQTT_PASSWORD"),
        base_topic=_parse_base_topic(pick(args.base_topic, "WARP_BASE_TOPIC")),
        read_only=_parse_bool(pick(args.read_only, "WARP_READ_ONLY"), "WARP_READ_ONLY"),
        max_current_a=_parse_max_current(pick(args.max_current_a, "WARP_MAX_CURRENT_A")),
        log_level=_parse_log_level(pick(args.log_level, "WARP_LOG_LEVEL")),
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tinkerforge-warp-mcp",
        description="MCP server (stdio) for the Tinkerforge WARP wallbox over MQTT or HTTP. "
        "Every option can also be set via the environment variable named in brackets.",
    )
    parser.add_argument("--transport", help="mqtt (default) or http [WARP_TRANSPORT]")
    parser.add_argument("--http-host", help="Wallbox host[:port] for http [WARP_HTTP_HOST]")
    parser.add_argument("--http-user", help="Wallbox user for http [WARP_HTTP_USER]")
    parser.add_argument(
        "--http-password",
        help="Wallbox password [WARP_HTTP_PASSWORD]; prefer the environment variable",
    )
    parser.add_argument("--mqtt-host", help="MQTT broker host [WARP_MQTT_HOST]")
    parser.add_argument("--mqtt-port", help="MQTT broker port [WARP_MQTT_PORT]")
    parser.add_argument("--mqtt-user", help="MQTT user [WARP_MQTT_USER]")
    parser.add_argument(
        "--mqtt-password",
        help="MQTT password [WARP_MQTT_PASSWORD]; prefer the environment variable, "
        "command lines are visible to other local users",
    )
    parser.add_argument(
        "--base-topic", help="Topic prefix of the charger, e.g. warp2/ABC [WARP_BASE_TOPIC]"
    )
    parser.add_argument(
        "--read-only",
        nargs="?",
        const="true",
        help="Do not register write tools; optional value true/false [WARP_READ_ONLY]",
    )
    parser.add_argument(
        "--max-current-a",
        help=f"Highest current a tool may request, {MIN_CHARGE_CURRENT_A:g}-"
        f"{ABSOLUTE_MAX_CURRENT_A:g} A [WARP_MAX_CURRENT_A]",
    )
    parser.add_argument(
        "--log-level", help="DEBUG, INFO, WARNING, ERROR or CRITICAL [WARP_LOG_LEVEL]"
    )
    return parser


def _parse_transport(raw: str | None) -> Transport:
    value = (raw or "mqtt").strip().lower()
    if value not in get_args(Transport):
        raise ConfigError(f"WARP_TRANSPORT ist mqtt oder http, nicht {raw!r}.")
    return cast(Transport, value)


def _parse_http_host(raw: str | None) -> str | None:
    if raw is None:
        return None
    host = raw.strip()
    invalid = ConfigError("WARP_HTTP_HOST ist nur host oder host:port, ohne http:// und Pfad.")
    match = _HOST_PATTERN.fullmatch(host)
    if not match:
        raise invalid
    port = match.group(2)
    if port and not 1 <= int(port[1:]) <= 65535:
        raise invalid
    try:
        httpx2.URL(f"http://{host}")
    except httpx2.InvalidURL as err:
        raise invalid from err
    return host


def _parse_port(raw: str | None) -> int:
    if raw is None:
        return DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError as err:
        raise ConfigError(f"WARP_MQTT_PORT ist keine ganze Zahl: {raw!r}") from err
    if not 1 <= port <= 65535:
        raise ConfigError(f"WARP_MQTT_PORT muss zwischen 1 und 65535 liegen, nicht {port}.")
    return port


def _parse_base_topic(raw: str | None) -> str:
    if raw is None:
        return DEFAULT_BASE_TOPIC
    topic = raw.strip().strip("/")
    if not topic:
        raise ConfigError("WARP_BASE_TOPIC darf nicht leer sein.")
    if "+" in topic or "#" in topic:
        raise ConfigError("WARP_BASE_TOPIC darf keine MQTT-Wildcards (+ oder #) enthalten.")
    return topic


def _parse_bool(raw: str | None, name: str) -> bool:
    if raw is None:
        return False
    value = raw.strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise ConfigError(f"{name} erwartet true/false (auch 1/0, yes/no, on/off), nicht {raw!r}.")


def _parse_max_current(raw: str | None) -> float:
    if raw is None:
        return DEFAULT_MAX_CURRENT_A
    try:
        value = float(raw)
    except ValueError as err:
        raise ConfigError(f"WARP_MAX_CURRENT_A ist keine Zahl: {raw!r}") from err
    if not math.isfinite(value) or not MIN_CHARGE_CURRENT_A <= value <= ABSOLUTE_MAX_CURRENT_A:
        raise ConfigError(
            f"WARP_MAX_CURRENT_A muss zwischen {MIN_CHARGE_CURRENT_A:g} und "
            f"{ABSOLUTE_MAX_CURRENT_A:g} A liegen, nicht {raw!r}."
        )
    return value


def _parse_log_level(raw: str | None) -> LogLevel:
    level = (raw or DEFAULT_LOG_LEVEL).strip().upper()
    if level not in get_args(LogLevel):
        raise ConfigError(f"WARP_LOG_LEVEL ist ungültig: {raw!r}.")
    return cast(LogLevel, level)
