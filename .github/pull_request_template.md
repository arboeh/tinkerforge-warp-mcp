## Description

<!-- Brief description of what this PR changes -->

## Related Issue

<!-- Link to issue, e.g. Closes #123 -->

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Maintenance / refactoring

## Checklist

- [ ] `uv run ruff check .` and `uv run ruff format --check .` pass
- [ ] `uv run mypy src` passes
- [ ] `uv run pytest --cov=tinkerforge_warp_mcp --cov-fail-under=80` passes
- [ ] README.md and README.de.md updated if behavior or configuration changed
- [ ] CHANGELOG.md updated
- [ ] New write tools are not registered when `WARP_READ_ONLY=true`
- [ ] Nothing but JSON-RPC goes to stdout
- [ ] No passwords, host names, charger UIDs or user IDs in code, tests or logs
