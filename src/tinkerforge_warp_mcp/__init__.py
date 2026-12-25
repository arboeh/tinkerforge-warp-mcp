# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""MCP server for the Tinkerforge WARP wallbox (MQTT or HTTP, no Home Assistant needed)."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("tinkerforge-warp-mcp")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0.0.0"

__all__ = ["__version__"]
