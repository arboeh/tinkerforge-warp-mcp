# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Entry point: ``python -m tinkerforge_warp_mcp`` and the ``tinkerforge-warp-mcp`` script.

stdout belongs to the MCP JSON-RPC stream; all logging goes to stderr.
"""

import asyncio
import logging
import sys
import warnings
from collections.abc import Sequence

from .config import ConfigError, load_settings
from .server import create_server

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def _prefer_selector_event_loop() -> None:
    """aiomqtt needs a selector event loop; the Windows default (proactor) lacks add_reader."""
    if sys.platform != "win32":
        return
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def main(argv: Sequence[str] | None = None) -> None:
    try:
        settings = load_settings(argv)
    except ConfigError as err:
        sys.stderr.write(f"Konfigurationsfehler: {err}\n")
        raise SystemExit(2) from err
    logging.basicConfig(level=settings.log_level, stream=sys.stderr, format=LOG_FORMAT)
    _prefer_selector_event_loop()
    create_server(settings).run(transport="stdio")


if __name__ == "__main__":
    main()
