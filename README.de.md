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

[English](README.md) | **Deutsch**

MCP-Server für die Tinkerforge-WARP-Wallbox: ein KI-Assistent liest und steuert
die Wallbox direkt über MQTT.

**[MQTT-Topics](docs/mqtt-topics.md)** · **[Changelog](CHANGELOG.md)**

**Installation:** Start per `uvx` ([Details](#schnellstart)).

> **⚠️ Frühe Version (0.1.0)** - nur mit Attrappen getestet, noch nicht an einer echten Wallbox.
> Schreibende Tools wirken auf echte Hardware: zuerst im Nur-Lesen-Modus starten.

**tinkerforge-warp-mcp** lässt einen KI-Assistenten (VS Code / Copilot, Claude Code, Claude Desktop)
eine [Tinkerforge WARP](https://www.warp-charger.com/) direkt über MQTT lesen und steuern. Der
Server braucht kein Home Assistant. Die Topics stammen aus der WARP-MQTT-API; die Home-Assistant-Integration
[warp3-charger](https://github.com/holzwerkstatt/warp3-charger) nutzt dieselbe Schnittstelle.

## Funktionen

- 🔌 **Status** - IEC-61851-Zustand im Klartext, erlaubter Strom, Phasen, Ladelimits
- ⚡ **Zähler** - Spannung, Strom, Leistung je Phase, Gesamtleistung (kW) und Energie (kWh), Zuordnung per Wert-ID
- 🎛️ **Steuerung** - Ladestrom setzen, Start / Stopp, Phasenumschaltung (ungeprüft)
- 🛡️ **Schutzgeländer** - Strom ist `0` oder 6 A bis zu einem einstellbaren Maximum (Standard 16 A, nie über 32 A)
- 🔒 **Nur-Lesen-Modus** - schreibende Tools werden gar nicht registriert
- 🚀 **Startet ohne Broker** - antwortet mit klarem Status und verbindet mit Backoff neu
- 🧾 **Sauberes stdio** - nur JSON-RPC auf stdout, Logs auf stderr

## Voraussetzungen

- Python 3.12+ und [uv](https://docs.astral.sh/uv/) (`uvx` / `uv run`)
- MQTT-Broker, an den die WARP veröffentlicht
- Tinkerforge WARP2, WARP3 oder WARP4 (siehe *Unterstützte Geräte*)

## Schnellstart

```bash
uvx --from git+https://github.com/arboeh/tinkerforge-warp-mcp@v0.1.0 tinkerforge-warp-mcp
```

Aus einem lokalen Checkout: `uv run tinkerforge-warp-mcp` oder `uvx --from . tinkerforge-warp-mcp`.

## Konfiguration

Jede Einstellung ist eine Umgebungsvariable; das CLI-Flag (gleicher Name, siehe `--help`) hat Vorrang.

| Variable | CLI-Flag | Standard | Beschreibung |
| --- | --- | --- | --- |
| `WARP_MQTT_HOST` | `--mqtt-host` | `localhost` | Broker-Host |
| `WARP_MQTT_PORT` | `--mqtt-port` | `1883` | Broker-Port |
| `WARP_MQTT_USER` | `--mqtt-user` | - | Broker-Benutzer |
| `WARP_MQTT_PASSWORD` | `--mqtt-password` | - | Broker-Passwort (besser die Variable, Kommandozeilen sind sichtbar) |
| `WARP_BASE_TOPIC` | `--base-topic` | `warp` | Ganzes Topic-Präfix der Wallbox, z. B. `warp2/<uid>` |
| `WARP_READ_ONLY` | `--read-only` | `false` | `true` blendet alle Schreib-Tools aus |
| `WARP_MAX_CURRENT_A` | `--max-current-a` | `16` | Höchster Strom, den ein Tool anfordern darf (6 bis 32 A) |
| `WARP_LOG_LEVEL` | `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` (stderr) |

## Einbindung in Clients

### VS Code (Copilot)

`.vscode/mcp.json` anlegen (das Passwort wird abgefragt und steht nicht in der Datei):

```json
{
  "inputs": [
    {
      "type": "promptString",
      "id": "warp-mqtt-password",
      "description": "MQTT-Passwort",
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

Braucht der Broker einen Login, kommen `--env WARP_MQTT_USER=... --env WARP_MQTT_PASSWORD=...` dazu.

### Claude Desktop

In `claude_desktop_config.json` eintragen:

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

## Tools und Ressourcen

| Name | Art | Schreibt | Beschreibung |
| --- | --- | --- | --- |
| `get_charger_status` | Tool | nein | Zustand, erlaubter Strom, Phasen, Limits, Zählerübersicht, Datenalter (`age_s`) |
| `get_meter_details` | Tool | nein | Spannung / Strom / Leistung je Phase, Gesamt-kW, Energie kWh |
| `set_charging_current` | Tool | ja | `current_ampere`: `0` oder 6 bis Maximum A |
| `control_charging` | Tool | ja | `action`: `start` oder `stop` |
| `set_phase_switching` | Tool | ja | `phases`: `1` oder `3` (**ungeprüft**) |
| `warp://status/summary` | Ressource | nein | Status als JSON |
| `warp://config/limits` | Ressource | nein | Aktive Stromgrenzen, Phasen, Nur-Lesen-Flag |

Mit `WARP_READ_ONLY=true` fehlen die drei Schreib-Tools in `tools/list`.

## Unterstützte Geräte

| Gerät | Status |
| --- | --- |
| Tinkerforge WARP3 | Topics aus der WARP-MQTT-API, an einer WARP3 bestätigt (siehe [docs/mqtt-topics.md](docs/mqtt-topics.md)); dieser Server noch nicht live getestet |
| Tinkerforge WARP2 | ungetestet |
| Tinkerforge WARP4 | ungetestet |

Topics, Payloads und Einheiten: [docs/mqtt-topics.md](docs/mqtt-topics.md) (englisch).

## Sicherheitshinweise

- Schreibende Tools wirken auf eine echte Wallbox und ein echtes Auto. Wirkung mit `get_charger_status` prüfen.
- Die Stromgrenze gilt bei jedem Aufruf; die harte Obergrenze von 32 A lässt sich nicht per Konfiguration anheben.
- Die Phasenumschaltung nutzt ein Topic, das nicht an Hardware geprüft ist. Mit abgestecktem Auto testen.
- Werte stammen aus einem MQTT-Zwischenspeicher. Fällt der Broker aus, sagen die Antworten das und nennen das Alter jedes Werts.
- Noch kein TLS: MQTT-Passwort und Befehle laufen im Klartext. Nur in einem vertrauenswürdigen Netz betreiben.
- Statusantworten enthalten Broker-Adresse und Basis-Topic (mit WARP-UID) und gehen über den Client an den KI-Anbieter.
- Schreibende Tools haben kein Rate-Limit und keinen Opt-in-Schalter. Ohne Bedarf `WARP_READ_ONLY=true` setzen.
- `uvx --from git+...@v0.1.0` ist auf den Release-Tag gepinnt; ohne den Zusatz `@v0.1.0` startet es den neuesten Commit des Standard-Branches.
- Sicherheitslücken melden: siehe [SECURITY.md](SECURITY.md) (privates Melden über GitHub).

## Entwicklung

```bash
uv sync
uv run pytest --cov=tinkerforge_warp_mcp --cov-fail-under=80
uv run ruff check . && uv run ruff format --check .
uv run mypy src
```

Die Tests brauchen weder Broker noch Wallbox.

## Changelog

Siehe [CHANGELOG.md](CHANGELOG.md).

## Lizenz

[GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only). Versionen bis 0.1.0 stehen unter MIT.

Name und Logo: den Namen *tinkerforge-warp-mcp* und das AB-Logo nicht für eigene Produkte oder Forks verwenden; Forks umbenennen. Die Nennung des Projekts als Herkunft des Codes ist erlaubt.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-dark.svg">
  <img alt="AB logo" src="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-light.svg" height="64">
</picture>
