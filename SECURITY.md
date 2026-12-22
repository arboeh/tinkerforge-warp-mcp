# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.1.x   | yes       |

Only the latest released version receives fixes.

## Reporting a vulnerability

Please do not open a public issue for a vulnerability. Use GitHub's private vulnerability
reporting ("Security" tab of the repository, "Report a vulnerability"). Include the version,
the WARP model and firmware, and steps that reproduce the problem. This is a hobby project:
there is no guaranteed response time.

## Scope notes

- The server talks MQTT **without TLS** for now. Password and commands travel in clear text; use
  it only on a trusted network.
- Write tools change real hardware. Use read-only mode (`WARP_READ_ONLY`) unless you need control.
- `set_phase_switching` uses a topic that is not verified on hardware.
- Status answers contain the broker address and base topic.

See the "Known limitations" in [CHANGELOG.md](CHANGELOG.md) and the README for details.
