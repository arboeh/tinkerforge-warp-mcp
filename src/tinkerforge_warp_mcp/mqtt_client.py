# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Background MQTT client: fills the cache and publishes commands.

The client never blocks server start-up. If the broker is unreachable it keeps
retrying with exponential backoff while tools answer from the (empty) cache.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Final, Protocol

import aiomqtt

from .cache import StateCache
from .config import Settings
from .topics import STATE_TOPICS, full_topic, relative_topic

logger = logging.getLogger(__name__)

PUBLISH_TIMEOUT_S: Final = 5.0
MAX_PAYLOAD_BYTES: Final = 64 * 1024  # larger messages are not cached
BACKOFF_INITIAL_S: Final = 1.0
BACKOFF_MAX_S: Final = 30.0
UNKNOWN_RESULT: Final = "Ergebnis unbekannt, mit get_charger_status prüfen."


class NotConnectedError(RuntimeError):
    """Raised when a command cannot be delivered (broker or wallbox unreachable or refusing)."""


class WarpLink(Protocol):
    """What the tool layer needs from a transport (MQTT or HTTP)."""

    @property
    def connected(self) -> bool: ...

    @property
    def last_error(self) -> str | None: ...

    async def publish(self, suffix: str, payload: str) -> None:
        """Send the command ``payload`` to the topic ``suffix``."""

    async def refresh(self, suffixes: tuple[str, ...]) -> None:
        """Bring the cache up to date before a read."""


def next_backoff(current_s: float) -> float:
    """Double the delay, capped at :data:`BACKOFF_MAX_S`."""
    return min(current_s * 2, BACKOFF_MAX_S)


def payload_bytes(payload: object) -> bytes:
    """Normalise whatever aiomqtt delivers into bytes."""
    if isinstance(payload, bytes | bytearray):
        return bytes(payload)
    if isinstance(payload, str):
        return payload.encode("utf-8")
    if payload is None:
        return b""
    return str(payload).encode("utf-8")


class MqttClient:
    """Subscribes to ``<base>/#``, caches the state topics and keeps the connection state."""

    def __init__(self, settings: Settings, cache: StateCache) -> None:
        self._settings = settings
        self._cache = cache
        self._client: aiomqtt.Client | None = None
        self._connected = False
        self._last_error: str | None = None

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def last_error(self) -> str | None:
        return self._last_error

    async def refresh(self, suffixes: tuple[str, ...]) -> None:
        """Nothing to do: the subscription keeps the cache current."""

    def handle_message(self, topic: str, payload: object) -> None:
        """Store a state message; everything else (including command echoes) is ignored."""
        suffix = relative_topic(self._settings.base_topic, topic)
        if suffix not in STATE_TOPICS:  # also None: outside the base topic
            return
        data = payload_bytes(payload)
        if len(data) > MAX_PAYLOAD_BYTES:
            logger.warning("Nachricht auf %s verworfen: %d Bytes", suffix, len(data))
            return
        self._cache.set(suffix, data)

    async def publish(self, suffix: str, payload: str) -> None:
        client = self._client
        if client is None or not self._connected:
            raise NotConnectedError("Keine Verbindung zum MQTT-Broker.")
        topic = full_topic(self._settings.base_topic, suffix)
        try:
            async with asyncio.timeout(PUBLISH_TIMEOUT_S):
                # QoS 1: aiomqtt waits for the broker's PUBACK before returning.
                await client.publish(topic, payload=payload, qos=1, retain=False)
        except aiomqtt.MqttError as err:
            raise NotConnectedError(
                f"Senden an {topic} fehlgeschlagen: {err}; {UNKNOWN_RESULT}"
            ) from err
        except TimeoutError as err:
            raise NotConnectedError(
                f"Senden an {topic}: keine Bestätigung vom Broker nach "
                f"{PUBLISH_TIMEOUT_S:.0f} s; {UNKNOWN_RESULT}"
            ) from err

    async def run(self) -> None:
        """Connect, consume messages and reconnect until cancelled."""
        delay = BACKOFF_INITIAL_S
        while True:
            try:
                await self._session()
            except (aiomqtt.MqttError, OSError) as err:
                self._last_error = str(err) or type(err).__name__
                logger.warning("MQTT-Verbindung verloren oder nicht möglich: %s", self._last_error)
            except Exception as err:
                self._last_error = f"{type(err).__name__}: {err}"
                logger.exception("Unerwarteter Fehler im MQTT-Task")
            finally:
                if self._connected:  # a session was up: start the backoff over
                    delay = BACKOFF_INITIAL_S
                self._client = None
                self._connected = False
            logger.info("Neuer Verbindungsversuch in %.0f s", delay)
            await asyncio.sleep(delay)
            delay = next_backoff(delay)

    async def _session(self) -> None:
        settings = self._settings
        async with aiomqtt.Client(
            hostname=settings.mqtt_host,
            port=settings.mqtt_port,
            username=settings.mqtt_user,
            password=settings.mqtt_password,
        ) as client:
            await client.subscribe(f"{settings.base_topic}/#")
            self._client = client
            self._connected = True
            self._last_error = None
            logger.info(
                "MQTT verbunden mit %s:%s, abonniert %s/#",
                settings.mqtt_host,
                settings.mqtt_port,
                settings.base_topic,
            )
            async for message in client.messages:
                self.handle_message(message.topic.value, message.payload)
