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

[English](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/README.md) | **Deutsch**

MCP-Server für die Tinkerforge-WARP-Wallbox: ein KI-Assistent liest und steuert
die Wallbox direkt über MQTT oder HTTP.

**[MQTT-Topics](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/docs/mqtt-topics.md)** · **[Changelog](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/CHANGELOG.md)**

**Installation:** Start per `uvx` ([Details](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/README.de.md#schnellstart)).

> **⚠️ Schreibende Tools sind standardmäßig aktiv** und wirken auf echte Hardware. Soll der
> Assistent nur lesen, `WARP_READ_ONLY=true` setzen.

**tinkerforge-warp-mcp** lässt einen KI-Assistenten (VS Code / Copilot, Claude Code, Claude Desktop)
eine [Tinkerforge WARP](https://www.warp-charger.com/) direkt über MQTT oder die HTTP-API der Wallbox
lesen und steuern. Der Server braucht kein Home Assistant. Die Topics stammen aus der WARP-API; die
Home-Assistant-Integration [warp3-charger](https://github.com/holzwerkstatt/warp3-charger) nutzt
dieselbe Schnittstelle.

## Funktionen

- 🔌 **Status** - IEC-61851-Zustand im Klartext, erlaubter Strom, Phasen, Ladelimits
- ⚡ **Zähler** - Spannung, Strom, Leistung je Phase, Gesamtleistung (kW) und Energie (kWh), Zuordnung per Wert-ID
- 📜 **Historie** - die letzten Ladungen (bis 30) mit Start, Dauer, kWh, Benutzer-ID und Summe
- 🔎 **Grenzen und laufende Ladung** - welche Quelle den Ladestrom deckelt; die offene Ladung seit dem Anstecken
- 📈 **Leistungsverlauf** - die letzten 48 Stunden als Mittel und Maximum je Stunde (nur HTTP)
- 🎛️ **Steuerung** - Ladestrom setzen, Start / Stopp, Umschalten 1- / 3-phasig
- 🛡️ **Schutzgeländer** - Strom ist `0` oder 6 A bis zu einem einstellbaren Maximum (Standard 16 A, nie über 32 A)
- 🔒 **Nur-Lesen-Modus** - schreibende Tools werden gar nicht registriert
- 🚀 **Startet ohne Verbindung** - antwortet mit klarem Status und versucht es weiter
- 🧾 **Sauberes stdio** - nur JSON-RPC auf stdout, Logs auf stderr

## Voraussetzungen

- Python 3.12+ und [uv](https://docs.astral.sh/uv/) (`uvx` / `uv run`)
- Entweder ein MQTT-Broker, an den die WARP veröffentlicht, oder HTTP-Zugriff auf die Wallbox
- Tinkerforge WARP2, WARP3 oder WARP4 (siehe *Unterstützte Geräte*)

## Schnellstart

```bash
uvx tinkerforge-warp-mcp@1.2.0
```

Aus einem lokalen Checkout: `uv run tinkerforge-warp-mcp` oder `uvx --from . tinkerforge-warp-mcp`.

## Konfiguration

Jede Einstellung ist eine Umgebungsvariable; das CLI-Flag (gleicher Name, siehe `--help`) hat Vorrang.

| Variable | CLI-Flag | Standard | Beschreibung |
| --- | --- | --- | --- |
| `WARP_TRANSPORT` | `--transport` | `mqtt` | `mqtt` oder `http` |
| `WARP_HTTP_HOST` | `--http-host` | - | `host` oder `host:port` der Wallbox, Pflicht bei `http` |
| `WARP_HTTP_USER` | `--http-user` | - | Benutzer der Wallbox, nur bei aktiver HTTP-Anmeldung |
| `WARP_HTTP_PASSWORD` | `--http-password` | - | Passwort der Wallbox, nur zusammen mit dem Benutzer (besser die Variable) |
| `WARP_MQTT_HOST` | `--mqtt-host` | `localhost` | Broker-Host |
| `WARP_MQTT_PORT` | `--mqtt-port` | `1883` | Broker-Port |
| `WARP_MQTT_USER` | `--mqtt-user` | - | Broker-Benutzer |
| `WARP_MQTT_PASSWORD` | `--mqtt-password` | - | Broker-Passwort (besser die Variable, Kommandozeilen sind sichtbar) |
| `WARP_BASE_TOPIC` | `--base-topic` | `warp` | Ganzes Topic-Präfix der Wallbox, z. B. `warp2/<uid>` |
| `WARP_READ_ONLY` | `--read-only` | `false` | `true` blendet alle Schreib-Tools aus |
| `WARP_MAX_CURRENT_A` | `--max-current-a` | `16` | Höchster Strom, den ein Tool anfordern darf (6 bis 32 A) |
| `WARP_LOG_LEVEL` | `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` (stderr) |

### HTTP statt MQTT

Mit `WARP_TRANSPORT=http` spricht der Server direkt mit der Wallbox und braucht keinen Broker. Er
liest bei jedem Tool-Aufruf frische Werte. `WARP_MQTT_*` und `WARP_BASE_TOPIC` werden nicht benutzt.
HTTP hat kein TLS: nur in einem vertrauenswürdigen Netz verwenden.

```bash
claude mcp add tinkerforge-warp \
  --env WARP_TRANSPORT=http \
  --env WARP_HTTP_HOST=warp.local \
  --env WARP_READ_ONLY=true \
  -- uvx tinkerforge-warp-mcp@1.2.0
```

Verlangt die Wallbox eine Anmeldung (Digest), kommen `--env WARP_HTTP_USER=... --env
WARP_HTTP_PASSWORD=...` dazu. Die `env`-Blöcke der Client-Beispiele unten nehmen dieselben Variablen.

## Einbindung in Clients

### VS Code (Copilot)

`.vscode/mcp.json` anlegen (das Passwort wird abgefragt und steht nicht in der Datei):

```jsonc
{
  "inputs": [
    {
      "type": "promptString",
      "id": "warp-mqtt-password",
      "description": "MQTT-Passwort",
      "password": true
    },
    {
      "type": "promptString",
      "id": "warp-http-password",
      "description": "Wallbox-Passwort (HTTP)",
      "password": true
    }
  ],
  "servers": {
    "tinkerforge-warp": {
      "type": "stdio",
      "command": "uvx",
      "args": ["tinkerforge-warp-mcp@1.2.0"],
      "env": {
        // HTTP statt MQTT: diese Zeilen einkommentieren, WARP_MQTT_* und WARP_BASE_TOPIC entfernen.
        // Benutzer und Passwort weglassen, wenn die Wallbox keine Anmeldung hat.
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

Braucht der Broker einen Login, kommen `--env WARP_MQTT_USER=... --env WARP_MQTT_PASSWORD=...` dazu.

### Claude Desktop

In `claude_desktop_config.json` eintragen:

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
docker build -t tinkerforge-warp-mcp .   # Abhängigkeiten aus uv.lock, Basis-Images per Digest gepinnt
docker run -i --rm -e WARP_MQTT_HOST=your-broker.local -e WARP_READ_ONLY=true tinkerforge-warp-mcp
```

## Tools und Ressourcen

| Name | Art | Schreibt | Beschreibung |
| --- | --- | --- | --- |
| `get_charger_status` | Tool | nein | Zustand, erlaubter Strom, Phasen, Limits, Zählerübersicht, Datenalter (`age_s`, auch beim Zähler) |
| `get_meter_details` | Tool | nein | Spannung / Strom / Leistung je Phase, Gesamt-kW, Energie kWh |
| `get_charge_history` | Tool | nein | `limit` 1 bis 30 (Standard 10), neueste zuerst; `summary.count_with_energy` sagt, wie viele Ladungen die kWh-Summe abdeckt |
| `get_charging_slots` | Tool | nein | Aktive Stromgrenzen (`limit_a`) und welche Quelle die niedrigste setzt (`limited_by`) |
| `get_current_charge` | Tool | nein | Offene Ladung seit dem Anstecken: Start, Dauer, Benutzer-ID; `running: false`, wenn es keine gibt |
| `get_power_history` | Tool | nein | `hours` 1 bis 48 (Standard 48): Zählerleistung als Mittel und Maximum je Stunde; nur HTTP |
| `set_charging_current` | Tool | ja | `current_ampere`: `0` oder 6 bis Maximum A |
| `control_charging` | Tool | ja | `action`: `start` oder `stop` |
| `set_phase_switching` | Tool | ja | `phases`: `1` oder `3` |
| `warp://status/summary` | Ressource | nein | Status als JSON |
| `warp://config/limits` | Ressource | nein | Aktive Stromgrenzen, Phasen, Nur-Lesen-Flag |

Mit `WARP_READ_ONLY=true` fehlen die drei Schreib-Tools in `tools/list`. Alle drei sind als destruktiv
markiert, damit Clients vor der Ausführung fragen können.

## Unterstützte Geräte

| Gerät | Status |
| --- | --- |
| Tinkerforge WARP3 | Lesen und Schreiben an einer WARP3 Charger Smart (Firmware 2.15.0, ohne HTTP-Anmeldung) über MQTT und HTTP getestet (Schreiben mit 1.0.0); die drei neuen Lese-Tools aus 1.1.0 über MQTT und HTTP geprüft (Verlauf nur HTTP) |
| Tinkerforge WARP2 | ungetestet |
| Tinkerforge WARP4 | ungetestet |

Topics, Payloads und Einheiten: [docs/mqtt-topics.md](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/docs/mqtt-topics.md) (englisch).

## Sicherheitshinweise

- Schreibende Tools wirken auf eine echte Wallbox und ein echtes Auto. Wirkung mit `get_charger_status` prüfen.
- Die Stromgrenze gilt bei jedem Aufruf; die harte Obergrenze von 32 A lässt sich nicht per Konfiguration anheben.
- Die Phasenumschaltung greift in eine laufende Ladung ein. Sie braucht einen Power-Manager mit externer Steuerung.
- evcc oder ein anderes Energiemanagement kann geschriebene Werte jederzeit überschreiben.
- Meldet ein Sendefehler "Ergebnis unbekannt", kann der Befehl trotzdem angekommen sein. Erst prüfen, dann wiederholen.
- Über MQTT stammen die Werte aus einem Zwischenspeicher. Fällt der Broker aus, sagen die Antworten das und nennen das Alter jedes Werts.
- Kein TLS: über MQTT laufen Passwort und Befehle im Klartext. Über HTTP schützt die Digest-Anmeldung das
  Passwort nur begrenzt, alles andere ist Klartext. Nur in einem vertrauenswürdigen Netz betreiben.
- Statusantworten enthalten Broker-Adresse und Basis-Topic (mit WARP-UID) oder den Wallbox-Host, die
  Ladehistorie und die laufende Ladung enthalten Benutzer-IDs. Alles geht über den Client an den KI-Anbieter.
- Schreibende Tools haben kein Rate-Limit. Ohne Bedarf `WARP_READ_ONLY=true` setzen.
- `uvx tinkerforge-warp-mcp@1.2.0` ist auf dieses Release gepinnt; ohne den Zusatz `@1.2.0` startet `uvx` das neueste Release. Der Pin legt nur das Paket fest: `uvx` nutzt `uv.lock` nicht, die Versionen der Abhängigkeiten können abweichen (Docker-Image und CI nutzen das Lockfile).
- Releases baut und lädt ein GitHub-Workflow nach PyPI (Trusted Publishing, kein gespeichertes Token); der Upload wartet auf eine manuelle Freigabe. Derselbe Workflow trägt den Server als `io.github.arboeh/tinkerforge-warp-mcp` in die MCP Registry ein.
- Sicherheitslücken melden: siehe [SECURITY.md](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/SECURITY.md) (privates Melden über GitHub).

## Entwicklung

```bash
uv sync --locked
uv run pytest --cov=tinkerforge_warp_mcp --cov-fail-under=80
uv run ruff check . && uv run ruff format --check .
uv run mypy src
```

Die Tests brauchen weder Broker noch Wallbox.

## Glama-Eintrag

Der Server ist bei [Glama](https://glama.ai/mcp/servers/arboeh/tinkerforge-warp-mcp) eingetragen. Dort lassen sich die Tools ansehen und die Qualitätsbewertung prüfen.

[![arboeh/tinkerforge-warp-mcp MCP server](https://glama.ai/mcp/servers/arboeh/tinkerforge-warp-mcp/badges/score.svg)](https://glama.ai/mcp/servers/arboeh/tinkerforge-warp-mcp)

## Changelog

Siehe [CHANGELOG.md](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/CHANGELOG.md).

## Lizenz

[GNU Affero General Public License v3.0 only](https://github.com/arboeh/tinkerforge-warp-mcp/blob/main/LICENSE) (AGPL-3.0-only). Versionen bis 0.1.0 stehen unter MIT.

Name und Logo: den Namen *tinkerforge-warp-mcp* und das AB-Logo nicht für eigene Produkte oder Forks verwenden; Forks umbenennen. Die Nennung des Projekts als Herkunft des Codes ist erlaubt.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-dark.svg">
  <img alt="AB logo" src="https://raw.githubusercontent.com/arboeh/tinkerforge-warp-mcp/main/docs/assets/logo-light.svg" height="64">
</picture>
