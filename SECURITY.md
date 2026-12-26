# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 1.2.x   | yes       |
| 1.1.x   | no        |
| 1.0.x   | no        |
| 0.1.x   | no        |

Only the latest released version receives fixes.

## Reporting a vulnerability

Please do not open a public issue for a vulnerability. Use GitHub's private vulnerability
reporting ("Security" tab of the repository, "Report a vulnerability"). Include the version,
the WARP model and firmware, and steps that reproduce the problem. This is a hobby project:
there is no guaranteed response time.

## Scope notes

- **No TLS.** Over MQTT, password and commands travel in clear text.
- **HTTP** is plain text too. Digest authentication keeps the password itself off the wire, but an
  eavesdropper can try to guess it offline, and an active attacker can change commands and answers.
  Without HTTP authentication on the charger, anyone on the network can control it.
- Use either transport only on a trusted network. Turn on the charger's login and pick a strong password.
- Write tools change real hardware and are **enabled by default**. Use read-only mode
  (`WARP_READ_ONLY=true`) unless you need control. There is no rate limit.
- Pass passwords as environment variables: command lines are visible to other local users.
- Status answers contain the broker address and base topic or the charger host, the charge history
  and the current charge contain user IDs. They are sent to the AI provider of your client.
- Text sent by the charger in an error answer reaches the assistant: it is cut to one line of 200
  characters and marked as data, which lowers but does not remove the risk of prompt injection.
- `uvx tinkerforge-warp-mcp@<version>` does not use `uv.lock`, so dependency versions are resolved
  at install time. The Docker image is built from the lockfile.
- Releases come from PyPI (`tinkerforge-warp-mcp`) and are uploaded by the release workflow with
  Trusted Publishing; no upload token exists. Pin the version in your client configuration.

See the "Known limitations" in [CHANGELOG.md](CHANGELOG.md) and the README for details.
