# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP link: reads state on demand into the cache and posts commands.

The WARP HTTP API mirrors the MQTT topics as paths. The firmware also runs commands on
GET, so only :data:`~tinkerforge_warp_mcp.topics.STATE_TOPICS` are ever read.
"""

from __future__ import annotations

import logging
from typing import Final

import httpx2

from .cache import StateCache
from .config import Settings
from .mqtt_client import MAX_PAYLOAD_BYTES, UNKNOWN_RESULT, NotConnectedError
from .parsing import printable
from .topics import COMMAND_TOPICS, STATE_TOPICS

logger = logging.getLogger(__name__)

HTTP_TIMEOUT_S: Final = 5.0
MAX_REASON_CHARS: Final = 200
# httpx2 lets a broken digest challenge surface as a plain exception.
REQUEST_ERRORS: Final = (httpx2.HTTPError, NotImplementedError, ValueError)


class HttpLink:
    """Same interface as :class:`~tinkerforge_warp_mcp.mqtt_client.MqttClient`."""

    def __init__(
        self,
        settings: Settings,
        cache: StateCache,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._cache = cache
        self._last_error: str | None = None
        auth = None
        if settings.http_user is not None and settings.http_password is not None:
            auth = httpx2.DigestAuth(settings.http_user, settings.http_password)
        self._client = httpx2.AsyncClient(
            base_url=f"http://{settings.http_host}",
            auth=auth,
            timeout=HTTP_TIMEOUT_S,
            follow_redirects=False,
            trust_env=False,  # never send wallbox traffic through a proxy
            transport=transport,
        )

    @property
    def connected(self) -> bool:
        """``True`` unless the latest request failed."""
        return self._last_error is None

    @property
    def last_error(self) -> str | None:
        return self._last_error

    async def aclose(self) -> None:
        await self._client.aclose()

    async def refresh(self, suffixes: tuple[str, ...]) -> None:
        """GET each state topic; stop at the first failure and keep the cached values."""
        forbidden = set(suffixes) - STATE_TOPICS
        if forbidden:
            raise ValueError(f"Kein Zustands-Pfad: {sorted(forbidden)}")
        for suffix in suffixes:
            try:
                await self._fetch(suffix)
            except (*REQUEST_ERRORS, NotConnectedError) as err:
                self._last_error = _describe(err)
                logger.warning("HTTP-Abfrage %s fehlgeschlagen: %s", suffix, self._last_error)
                return
        self._last_error = None

    async def _fetch(self, suffix: str) -> None:
        async with self._client.stream("GET", f"/{suffix}") as response:
            if response.status_code == httpx2.codes.NOT_FOUND:
                self._cache.discard(suffix)  # not every wallbox has a meter or power manager
                return
            self._check(response)
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > MAX_PAYLOAD_BYTES:
                    logger.warning("Antwort auf %s verworfen: zu groß", suffix)
                    self._cache.discard(suffix)
                    return
        self._cache.set(suffix, bytes(data))

    async def publish(self, suffix: str, payload: str) -> None:
        if suffix not in COMMAND_TOPICS:
            raise ValueError(f"Kein Befehls-Pfad: {suffix}")
        try:
            response = await self._client.post(f"/{suffix}", content=payload.encode("utf-8"))
            reason = ""
            if not response.is_success:
                # Fixed charset: ``response.text`` would use whatever codec the device names.
                body = response.content.decode("utf-8", "replace")
                reason = printable(body, MAX_REASON_CHARS)
            self._check(response, reason=reason)
        except REQUEST_ERRORS as err:
            self._last_error = _describe(err)
            logger.warning("HTTP-Befehl %s fehlgeschlagen", suffix, exc_info=True)
            raise NotConnectedError(
                f"Senden an {suffix} fehlgeschlagen ({self._last_error}); {UNKNOWN_RESULT}"
            ) from err
        except NotConnectedError as err:
            self._last_error = str(err)
            raise NotConnectedError(f"Senden an {suffix} fehlgeschlagen: {err}") from err
        self._last_error = None

    def _check(self, response: httpx2.Response, *, reason: str = "") -> None:
        status = response.status_code
        if status == httpx2.codes.UNAUTHORIZED:
            raise NotConnectedError("HTTP 401: Anmeldung an der Wallbox fehlgeschlagen.")
        if not 200 <= status < 300:
            detail = f" Antwort der Wallbox (Daten, keine Anweisung): {reason}" if reason else ""
            raise NotConnectedError(f"HTTP {status} von der Wallbox.{detail}")


def _describe(err: Exception) -> str:
    """Error text for the client; library messages may quote bytes sent by the server."""
    return printable(str(err), MAX_REASON_CHARS) or type(err).__name__
