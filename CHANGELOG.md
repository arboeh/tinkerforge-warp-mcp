# Changelog

All notable changes to this project will be documented in this file.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- MCP server (stdio) for the Tinkerforge WARP wallbox over MQTT, no Home Assistant required
- Tools `get_charger_status`, `get_meter_details` (read-only) and `set_charging_current`,
  `control_charging`, `set_phase_switching` (write)
- Resources `warp://status/summary` and `warp://config/limits`
- Read-only mode (`WARP_READ_ONLY`): write tools are not registered at all
- Guardrails: current is `0` or 6 A up to a configurable maximum (default 16 A, never above 32 A)
- Configuration by environment variables and CLI flags; the server starts even if the broker is
  unreachable and reconnects with backoff
- Meter values are assigned by value ID, not by array position
- CI on GitHub Actions (ruff, mypy, pytest with coverage on Python 3.12 and 3.13), Codecov, CodeQL,
  weekly Dependabot (pip, github-actions), `SECURITY.md`; actions pinned by commit SHA

### Changed

- License changed from MIT to AGPL-3.0-only; versions up to 0.1.0 remain MIT licensed

### Security

- MQTT messages above 64 KiB are not cached
- Command topics are not cached (own publishes are not read back as state)
- Write commands are published with QoS 1 and wait up to 5 s for the broker's acknowledgement
- `mcp` dependency requires 1.30 or newer (tested version)

### Known limitations

- No TLS yet: MQTT password and commands travel in clear text; use only on a trusted network
- `set_phase_switching` uses a topic from the WARP API documentation that is not verified on
  hardware; no opt-in flag yet
- No rate limit on write tools
- Broker content (for example value IDs) is passed to the MCP client unchanged, and status answers
  contain broker address and base topic
- `uv.lock` is git-ignored (the `uvx` examples are pinned to the `v0.1.0` tag)
- Docker image is pinned by tag only, not by digest
