# Changelog

All notable changes to this project will be documented in this file.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.2.0] - 2026-12-26

### Added

- Package on PyPI: `uvx tinkerforge-warp-mcp@1.2.0` replaces `uvx --from git+...`
- Entry `io.github.arboeh/tinkerforge-warp-mcp` in the MCP Registry (`server.json`)
- Release workflow for `v*` tags: checks tag, version and branch, runs the tests, builds, uploads
  to PyPI with Trusted Publishing (environment `pypi`, manual approval) and then publishes to the
  registry with GitHub OIDC
- `tests/test_release.py`: versions, README pins, registry manifest and workflow rules stay in step

### Changed

- The sdist contains an allowlist of files only (no editor settings or CI files)
- Links in both READMEs are absolute, so they work on PyPI
- Project URLs in the package metadata

### Known limitations

- `uvx tinkerforge-warp-mcp@<version>` does not use `uv.lock`: the pin fixes the package, not the
  dependency versions
- The MCP Registry is in preview; entries may be reset

## [1.1.0] - 2026-12-25

### Added

- Tool `get_charging_slots`: active current limits and which source sets the lowest one
- Tool `get_current_charge`: the open charge since plug-in (start, duration, user ID), or
  `running: false`
- Tool `get_power_history`: meter power of the last 48 hours as average and maximum per hour
  (HTTP transport only)
- Titles for all tools

### Changed

- Over HTTP, data a reachable charger does not serve is reported as such instead of "not yet
  received"
- `WARP_HTTP_USER` must be printable ASCII; other values are rejected at start
- `uv.lock` is committed; CI and the Docker build install from it

### Security

- The answer to an HTTP command is limited to 64 KiB, like all other answers
- Every HTTP request has a 15 s overall deadline
- The body of a 401 answer is discarded unread (digest login), so a compressed reply cannot fill
  the memory
- Implausible values in the new payloads are rejected or left out
- Docker base images are pinned by digest, the build backend and the uv version in CI by version

### Known limitations

- No TLS: use only on a trusted network
- Write tools are enabled by default and have no rate limit
- `uvx --from git+...` does not use `uv.lock`: the tag pins the code, not the dependency versions
- A `"` or `\` in `WARP_HTTP_USER` makes the digest login fail

## [1.0.0] - 2026-12-25

### Added

- HTTP transport as an alternative to MQTT (`WARP_TRANSPORT=http`, `WARP_HTTP_HOST`,
  `WARP_HTTP_USER`, `WARP_HTTP_PASSWORD` and CLI flags), reading and writing, with digest
  authentication
- Tool `get_charge_history`: up to 30 past charges, newest first, with a summary
  (`count_with_energy` says how many charges the energy sum covers)
- `meter.age_s` in status and meter details
- Notes that evcc or another energy manager can override written values
- CI on GitHub Actions (ruff, mypy, pytest with coverage on Python 3.12 and 3.13), Codecov, CodeQL,
  weekly Dependabot, `SECURITY.md`; actions pinned by commit SHA

### Changed

- License changed from MIT to AGPL-3.0-only; versions up to 0.1.0 remain MIT licensed
- Requires `mcp` 2.x and `httpx2`
- All three write tools are marked as destructive
- Tested on a real WARP3 Charger Smart (firmware 2.15.0): reading and writing over MQTT and HTTP

### Fixed

- `set_charging_current` published to a wrong topic (`evse/set_external_current`); it now uses
  `evse/external_current_update`
- `phases_active` was always `null`; it is now read from `power_manager/low_level_state`
- `energy_total_kwh` was `null` with meters that only report imported energy (value ID 209)
- Rejected arguments and failed commands show their reason in the client

### Security

- Only the state topics are cached; anything else below the base topic is ignored
- Text from the charger in error messages is reduced to one printable, shortened line and marked
  as data
- A failed or unconfirmed command is reported as "result unknown"
- The HTTP transport never sends GET to a command path, follows no redirects and ignores proxy
  settings

### Known limitations

- No TLS: use only on a trusted network
- Write tools are enabled by default and have no rate limit
- The answer to an HTTP command has no size limit and no overall time limit
- Dependencies are not locked (`uv.lock` is git-ignored); the `uvx` examples pin the code, not the
  dependency versions
- Docker image is pinned by tag only, not by digest

## [0.1.0] - 2026-12-22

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
