<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/heading-dark.svg">
  <img alt="tinkerforge-warp-mcp" src="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/heading-light.svg" height="40">
</picture>

[![PyPI](https://img.shields.io/pypi/v/tinkerforge-warp-mcp)](https://pypi.org/project/tinkerforge-warp-mcp/)
[![Release](https://img.shields.io/github/v/release/arboeh/tinkerforge-warp-mcp)](https://github.com/arboeh/tinkerforge-warp-mcp/releases)
[![CI](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/ci.yml)
[![CodeQL](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/codeql.yml/badge.svg)](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/codeql.yml)
[![codecov](https://codecov.io/gh/arboeh/tinkerforge-warp-mcp/branch/main/graph/badge.svg)](https://codecov.io/gh/arboeh/tinkerforge-warp-mcp)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-stdio-5A32A3)](https://modelcontextprotocol.io)
[![MQTT](https://img.shields.io/badge/MQTT%20%7C%20HTTP-660066?logo=mqtt)](https://mqtt.org)
[![Tinkerforge](https://img.shields.io/badge/Tinkerforge-WARP2%20%2F%20WARP3%20%2F%20WARP4-005B96)](https://www.warp-charger.com/)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/LICENSE)

<!-- mcp-name: io.github.arboeh/tinkerforge-warp-mcp -->

**English** | [Deutsch](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/README.de.md)

MCP server for the Tinkerforge WARP wallbox: let an AI assistant read and control
your charger directly over MQTT or HTTP.

**[MQTT topics](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/docs/mqtt-topics.md)** · **[Changelog](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/CHANGELOG.md)**

**Install:** run it with `uvx` ([details](https://github.com/arboeh/tinkerforge-warp-mcp#quick-start)).

> **⚠️ Write tools are enabled by default** and change real hardware. Set
> `WARP_READ_ONLY=true` if the assistant only needs to read.

**tinkerforge-warp-mcp** lets an AI assistant (VS Code / Copilot, Claude Code, Claude Desktop) read
and control a [Tinkerforge WARP](https://www.warp-charger.com/) charger directly over MQTT or the
charger's HTTP API. It is independent of Home Assistant. The topics come from the WARP API; the Home
Assistant integration [warp3-charger](https://github.com/holzwerkstatt/warp3-charger) uses the same
interface.

## Features

- 🔌 **Status** - IEC 61851 state in plain text, allowed current, phases, charge limits
- ⚡ **Meter** - voltage, current, power per phase, total power (kW) and energy (kWh), assigned by value ID
- 📜 **History** - the last charges (up to 30) with start, duration, kWh, user ID and a summary
- 🔎 **Limits and current charge** - which source caps the charging current; the open charge since plug-in
- 📈 **Power history** - the last 48 hours as average and maximum per hour (HTTP only)
- 🎛️ **Control** - set charging current, start / stop, 1- / 3-phase switching
- 🛡️ **Guardrails** - current is `0` or 6 A up to a configurable maximum (default 16 A, never above 32 A)
- 🔒 **Read-only mode** - write tools are not registered at all
- 🚀 **Starts without a connection** - answers with a clear status and keeps trying
- 🧾 **Clean stdio** - only JSON-RPC on stdout, logs on stderr

## Requirements

- Python 3.12+ and [uv](https://docs.astral.sh/uv/) (`uvx` / `uv run`)
- Either an MQTT broker that your WARP charger publishes to, or HTTP access to the charger
- Tinkerforge WARP2, WARP3 or WARP4 (see *Supported devices*)

## Quick start

```bash
uvx tinkerforge-warp-mcp@1.2.0
```

From a local checkout: `uv run tinkerforge-warp-mcp` or `uvx --from . tinkerforge-warp-mcp`.

## Configuration

Every setting is an environment variable; the CLI flag (same name, see `--help`) wins.

| Variable | CLI flag | Default | Description |
| --- | --- | --- | --- |
| `WARP_TRANSPORT` | `--transport` | `mqtt` | `mqtt` or `http` |
| `WARP_HTTP_HOST` | `--http-host` | - | Charger `host` or `host:port`, required for `http` |
| `WARP_HTTP_USER` | `--http-user` | - | Charger user, only if HTTP authentication is on |
| `WARP_HTTP_PASSWORD` | `--http-password` | - | Charger password, set together with the user (prefer the variable) |
| `WARP_MQTT_HOST` | `--mqtt-host` | `localhost` | Broker host |
| `WARP_MQTT_PORT` | `--mqtt-port` | `1883` | Broker port |
| `WARP_MQTT_USER` | `--mqtt-user` | - | Broker user |
| `WARP_MQTT_PASSWORD` | `--mqtt-password` | - | Broker password (prefer the variable, command lines are visible) |
| `WARP_BASE_TOPIC` | `--base-topic` | `warp` | Whole topic prefix of the charger, e.g. `warp2/<uid>` |
| `WARP_READ_ONLY` | `--read-only` | `false` | `true` hides all write tools |
| `WARP_MAX_CURRENT_A` | `--max-current-a` | `16` | Highest current a tool may request (6 to 32 A) |
| `WARP_LOG_LEVEL` | `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` (stderr) |

### HTTP instead of MQTT

With `WARP_TRANSPORT=http` the server talks to the charger itself and needs no broker. It reads
fresh values on every tool call. The `WARP_MQTT_*` and `WARP_BASE_TOPIC` settings are not used.
HTTP has no TLS: use it only on a trusted network.

```bash
claude mcp add tinkerforge-warp \
  --env WARP_TRANSPORT=http \
  --env WARP_HTTP_HOST=warp.local \
  --env WARP_READ_ONLY=true \
  -- uvx tinkerforge-warp-mcp@1.2.0
```

Add `--env WARP_HTTP_USER=... --env WARP_HTTP_PASSWORD=...` if the charger asks for a login (digest
authentication). The `env` blocks of the client examples below take the same variables.

## Client setup

### VS Code (Copilot)

Create `.vscode/mcp.json` (the password is asked for and not stored in the file):

```jsonc
{
  "inputs": [
    {
      "type": "promptString",
      "id": "warp-mqtt-password",
      "description": "MQTT password",
      "password": true
    },
    {
      "type": "promptString",
      "id": "warp-http-password",
      "description": "Charger password (HTTP)",
      "password": true
    }
  ],
  "servers": {
    "tinkerforge-warp": {
      "type": "stdio",
      "command": "uvx",
      "args": ["tinkerforge-warp-mcp@1.2.0"],
      "env": {
        // HTTP instead of MQTT: uncomment these lines and remove WARP_MQTT_* and WARP_BASE_TOPIC.
        // Leave out user and password if the charger has no login.
        // "WARP_TRANSPORT": "http",
        // "WARP_HTTP_HOST": "warp.local",
        // "WARP_HTTP_USER": "admin",
        // "WARP_HTTP_PASSWORD": "${input:warp-http-password}",
        "WARP_MQTT_HOST": "your-broker.local",
        "WARP_MQTT_PORT": "1883",
        "WARP_MQTT_USER": "warp",
        "WARP_MQTT_PASSWORD": "${input:warp-mqtt-password}",
        "WARP_BASE_TOPIC": "warp2/ABC",
        "WARP_READ_ONLY": "true",
        "WARP_MAX_CURRENT_A": "16"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add tinkerforge-warp \
  --env WARP_MQTT_HOST=your-broker.local \
  --env WARP_BASE_TOPIC=warp2/ABC \
  --env WARP_READ_ONLY=true \
  -- uvx tinkerforge-warp-mcp@1.2.0
```

Add `--env WARP_MQTT_USER=... --env WARP_MQTT_PASSWORD=...` if your broker needs a login.

### Claude Desktop

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "tinkerforge-warp": {
      "command": "uvx",
      "args": ["tinkerforge-warp-mcp@1.2.0"],
      "env": {
        "WARP_MQTT_HOST": "your-broker.local",
        "WARP_BASE_TOPIC": "warp2/ABC",
        "WARP_READ_ONLY": "true"
      }
    }
  }
}
```

### Docker

```bash
docker build -t tinkerforge-warp-mcp .   # dependencies from uv.lock, base images pinned by digest
docker run -i --rm -e WARP_MQTT_HOST=your-broker.local -e WARP_READ_ONLY=true tinkerforge-warp-mcp
```

## Tools and resources

| Name | Kind | Writes | Description |
| --- | --- | --- | --- |
| `get_charger_status` | tool | no | State, allowed current, phases, limits, meter summary, data age (`age_s`, also for the meter) |
| `get_meter_details` | tool | no | Per-phase voltage / current / power, total kW, energy kWh |
| `get_charge_history` | tool | no | `limit` 1 to 30 (default 10), newest first; `summary.count_with_energy` says how many charges the kWh sum covers |
| `get_charging_slots` | tool | no | Active current limits (`limit_a`) and which source sets the lowest one (`limited_by`) |
| `get_current_charge` | tool | no | Open charge since plug-in: start, duration, user ID; `running: false` if there is none |
| `get_power_history` | tool | no | `hours` 1 to 48 (default 48): meter power as average and maximum per hour; HTTP only |
| `set_charging_current` | tool | yes | `current_ampere`: `0` or 6 to max A |
| `control_charging` | tool | yes | `action`: `start` or `stop` |
| `set_phase_switching` | tool | yes | `phases`: `1` or `3` |
| `warp://status/summary` | resource | no | Status as JSON |
| `warp://config/limits` | resource | no | Active current limits, phases, read-only flag |

With `WARP_READ_ONLY=true` the three write tools do not appear in `tools/list`. All three are marked
as destructive, so clients can ask before they run them.

## Supported devices

| Device | Status |
| --- | --- |
| Tinkerforge WARP3 | reading and writing tested on a WARP3 Charger Smart (firmware 2.15.0, no HTTP authentication) over MQTT and HTTP (writing with 1.0.0); the three read tools new in 1.1.0 checked over MQTT and HTTP (history HTTP only) |
| Tinkerforge WARP2 | untested |
| Tinkerforge WARP4 | untested |

Topics, payloads and units: [docs/mqtt-topics.md](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/docs/mqtt-topics.md).

## Safety notes

- Write tools act on a real charger and a real car. Check the effect with `get_charger_status`.
- The current limit applies per tool call; the hard ceiling of 32 A cannot be raised by configuration.
- Phase switching changes a running charge. It needs a power manager that allows external control.
- evcc or another energy manager can override written values at any time.
- A send error says "result unknown": the command may still have arrived. Check before repeating it.
- Over MQTT values come from a cache. If the broker drops, answers say so and show the age of each value.
- No TLS: over MQTT the password and commands travel in clear text. Over HTTP digest authentication
  protects the password only partly, everything else is clear text. Run it only on a trusted network.
- Status answers contain the broker address and base topic (with the charger UID) or the charger host,
  the charge history and the current charge contain user IDs. All of it is sent to the AI provider of your client.
- Write tools have no rate limit. Use `WARP_READ_ONLY=true` unless you want them.
- `uvx tinkerforge-warp-mcp@1.2.0` is pinned to this release; without the `@1.2.0` suffix `uvx` runs the latest release. The pin fixes the package only: `uvx` does not use `uv.lock`, so dependency versions can differ (the Docker image and CI use the lockfile).
- Releases are built and uploaded to PyPI by a GitHub workflow (Trusted Publishing, no stored token); the upload waits for a manual approval. The same workflow lists the server in the MCP Registry as `io.github.arboeh/tinkerforge-warp-mcp`.
- To report a vulnerability, see [SECURITY.md](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/SECURITY.md) (GitHub private vulnerability reporting).

## Development

```bash
uv sync --locked
uv run pytest --cov=tinkerforge_warp_mcp --cov-fail-under=80
uv run ruff check . && uv run ruff format --check .
uv run mypy src
```

Tests need no broker or charger.

## Glama listing

The server is listed on [Glama](https://glama.ai/mcp/servers/arboeh/tinkerforge-warp-mcp). There you can browse its tools and check its quality score.

[![arboeh/tinkerforge-warp-mcp MCP server](https://glama.ai/mcp/servers/arboeh/tinkerforge-warp-mcp/badges/score.svg)](https://glama.ai/mcp/servers/arboeh/tinkerforge-warp-mcp)

## Changelog

See [CHANGELOG.md](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/CHANGELOG.md).

## License

[GNU Affero General Public License v3.0 only](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/LICENSE) (AGPL-3.0-only). Versions up to 0.1.0 are MIT licensed.

Name and logo: do not use the name *tinkerforge-warp-mcp* or the AB logo for your own products or forks; rename forks. Naming the project to show where the code comes from is allowed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-dark.svg">
  <img alt="AB logo" src="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-light.svg" height="64">
</picture>
