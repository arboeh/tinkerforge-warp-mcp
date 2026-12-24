<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/heading-dark.svg">
  <img alt="tinkerforge-warp-mcp" src="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/heading-light.svg" height="40">
</picture>

[![CI](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/ci.yml)
[![CodeQL](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/codeql.yml/badge.svg)](https://github.com/arboeh/tinkerforge-warp-mcp/actions/workflows/codeql.yml)
[![codecov](https://codecov.io/gh/arboeh/tinkerforge-warp-mcp/branch/main/graph/badge.svg)](https://codecov.io/gh/arboeh/tinkerforge-warp-mcp)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-stdio-5A32A3)](https://modelcontextprotocol.io)
[![MQTT](https://img.shields.io/badge/MQTT-based-660066?logo=mqtt)](https://mqtt.org)
[![Tinkerforge](https://img.shields.io/badge/Tinkerforge-WARP2%20%2F%20WARP3%20%2F%20WARP4-005B96)](https://www.warp-charger.com/)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)

**English** | [Deutsch](README.de.md)

MCP server for the Tinkerforge WARP wallbox: let an AI assistant read and control
your charger directly over MQTT.

**[MQTT topics](docs/mqtt-topics.md)** · **[Changelog](CHANGELOG.md)**

**Install:** run it with `uvx` ([details](#quick-start)).

> **⚠️ Early version (0.1.0)** - tested with fakes only, not yet against a real charger.
> Write tools change real hardware: start in read-only mode first.

**tinkerforge-warp-mcp** lets an AI assistant (VS Code / Copilot, Claude Code, Claude Desktop) read
and control a [Tinkerforge WARP](https://www.warp-charger.com/) charger directly over MQTT. It is
independent of Home Assistant. The topics come from the WARP MQTT API; the Home Assistant integration
[warp3-charger](https://github.com/holzwerkstatt/warp3-charger) uses the same interface.

## Features

- 🔌 **Status** - IEC 61851 state in plain text, allowed current, phases, charge limits
- ⚡ **Meter** - voltage, current, power per phase, total power (kW) and energy (kWh), assigned by value ID
- 🎛️ **Control** - set charging current, start / stop, phase switching (unverified)
- 🛡️ **Guardrails** - current is `0` or 6 A up to a configurable maximum (default 16 A, never above 32 A)
- 🔒 **Read-only mode** - write tools are not registered at all
- 🚀 **Starts without a broker** - answers with a clear status and reconnects with backoff
- 🧾 **Clean stdio** - only JSON-RPC on stdout, logs on stderr

## Requirements

- Python 3.12+ and [uv](https://docs.astral.sh/uv/) (`uvx` / `uv run`)
- MQTT broker that your WARP charger publishes to
- Tinkerforge WARP2, WARP3 or WARP4 (see *Supported devices*)

## Quick start

```bash
uvx --from git+https://github.com/arboeh/tinkerforge-warp-mcp@v0.1.0 tinkerforge-warp-mcp
```

From a local checkout: `uv run tinkerforge-warp-mcp` or `uvx --from . tinkerforge-warp-mcp`.

## Configuration

Every setting is an environment variable; the CLI flag (same name, see `--help`) wins.

| Variable | CLI flag | Default | Description |
| --- | --- | --- | --- |
| `WARP_MQTT_HOST` | `--mqtt-host` | `localhost` | Broker host |
| `WARP_MQTT_PORT` | `--mqtt-port` | `1883` | Broker port |
| `WARP_MQTT_USER` | `--mqtt-user` | - | Broker user |
| `WARP_MQTT_PASSWORD` | `--mqtt-password` | - | Broker password (prefer the variable, command lines are visible) |
| `WARP_BASE_TOPIC` | `--base-topic` | `warp` | Whole topic prefix of the charger, e.g. `warp2/<uid>` |
| `WARP_READ_ONLY` | `--read-only` | `false` | `true` hides all write tools |
| `WARP_MAX_CURRENT_A` | `--max-current-a` | `16` | Highest current a tool may request (6 to 32 A) |
| `WARP_LOG_LEVEL` | `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` (stderr) |

## Client setup

### VS Code (Copilot)

Create `.vscode/mcp.json` (the password is asked for and not stored in the file):

```json
{
  "inputs": [
    {
      "type": "promptString",
      "id": "warp-mqtt-password",
      "description": "MQTT password",
      "password": true
    }
  ],
  "servers": {
    "tinkerforge-warp": {
      "type": "stdio",
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/arboeh/tinkerforge-warp-mcp@v0.1.0",
        "tinkerforge-warp-mcp"
      ],
      "env": {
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
  -- uvx --from git+https://github.com/arboeh/tinkerforge-warp-mcp@v0.1.0 tinkerforge-warp-mcp
```

Add `--env WARP_MQTT_USER=... --env WARP_MQTT_PASSWORD=...` if your broker needs a login.

### Claude Desktop

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "tinkerforge-warp": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/arboeh/tinkerforge-warp-mcp@v0.1.0",
        "tinkerforge-warp-mcp"
      ],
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
docker build -t tinkerforge-warp-mcp .
docker run -i --rm -e WARP_MQTT_HOST=your-broker.local -e WARP_READ_ONLY=true tinkerforge-warp-mcp
```

## Tools and resources

| Name | Kind | Writes | Description |
| --- | --- | --- | --- |
| `get_charger_status` | tool | no | State, allowed current, phases, limits, meter summary, data age (`age_s`) |
| `get_meter_details` | tool | no | Per-phase voltage / current / power, total kW, energy kWh |
| `set_charging_current` | tool | yes | `current_ampere`: `0` or 6 to max A |
| `control_charging` | tool | yes | `action`: `start` or `stop` |
| `set_phase_switching` | tool | yes | `phases`: `1` or `3` (**unverified**) |
| `warp://status/summary` | resource | no | Status as JSON |
| `warp://config/limits` | resource | no | Active current limits, phases, read-only flag |

With `WARP_READ_ONLY=true` the three write tools do not appear in `tools/list`.

## Supported devices

| Device | Status |
| --- | --- |
| Tinkerforge WARP3 | topics from the WARP MQTT API, confirmed on a WARP3 (see [docs/mqtt-topics.md](docs/mqtt-topics.md)); this server not yet tested live |
| Tinkerforge WARP2 | untested |
| Tinkerforge WARP4 | untested |

Topics, payloads and units: [docs/mqtt-topics.md](docs/mqtt-topics.md).

## Safety notes

- Write tools act on a real charger and a real car. Check the effect with `get_charger_status`.
- The current limit applies per tool call; the hard ceiling of 32 A cannot be raised by configuration.
- Phase switching uses a topic that was not verified on hardware. Test it with the car unplugged.
- Values come from an MQTT cache. If the broker drops, answers say so and show the age of each value.
- No TLS yet: the MQTT password and commands travel in clear text. Run it only on a trusted network.
- Status answers contain the broker address and the base topic (which includes the charger UID) and
  are sent to the AI provider of your client.
- Write tools have no rate limit and no opt-in flag. Use `WARP_READ_ONLY=true` unless you want them.
- `uvx --from git+...@v0.1.0` is pinned to the release tag; without the `@v0.1.0` suffix it would run the latest commit of the default branch.
- To report a vulnerability, see [SECURITY.md](SECURITY.md) (GitHub private vulnerability reporting).

## Development

```bash
uv sync
uv run pytest --cov=tinkerforge_warp_mcp --cov-fail-under=80
uv run ruff check . && uv run ruff format --check .
uv run mypy src
```

Tests need no broker or charger.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

[GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only). Versions up to 0.1.0 are MIT licensed.

Name and logo: do not use the name *tinkerforge-warp-mcp* or the AB logo for your own products or forks; rename forks. Naming the project to show where the code comes from is allowed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-dark.svg">
  <img alt="AB logo" src="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-light.svg" height="64">
</picture>
