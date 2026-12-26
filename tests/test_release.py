# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""Release consistency: version pins, registry manifest, README and release workflow."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any, Final

import pytest

ROOT: Final = Path(__file__).resolve().parent.parent
WORKFLOW: Final = ROOT / ".github" / "workflows" / "release.yml"
READMES: Final = ("README.md", "README.de.md")
PUBLISH_JOBS: Final = frozenset({"publish-pypi", "publish-registry"})
MAX_DESCRIPTION_LENGTH: Final = 100
SDIST_INCLUDE = [
    "/src",
    "/tests",
    "/docs/mqtt-topics.md",
    "/CHANGELOG.md",
    "/LICENSE",
    "/README.de.md",
    "/README.md",
    "/SECURITY.md",
    "/server.json",
    "/uv.lock",
]
SHA_PATTERN: Final = re.compile(r"[0-9a-f]{40}")

needs_workflow = pytest.mark.skipif(not WORKFLOW.exists(), reason="workflow not in sdist")


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _pyproject() -> dict[str, Any]:
    return tomllib.loads(_read("pyproject.toml"))


def _server() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_read("server.json"))
    return data


def _version() -> str:
    version: str = _pyproject()["project"]["version"]
    return version


def _jobs(text: str) -> tuple[str, dict[str, str]]:
    """Split a workflow into the part before ``jobs:`` and the text of each job."""
    head, _, body = text.partition("\njobs:\n")
    jobs: dict[str, list[str]] = {}
    current: str | None = None
    for line in body.splitlines():
        match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if match:
            name = match.group(1)
            jobs[name] = []
            current = name
        elif current is not None:
            jobs[current].append(line)
    return head, {name: "\n".join(lines) for name, lines in jobs.items()}


def test_version_is_the_same_everywhere() -> None:
    version = _version()
    server = _server()

    assert server["version"] == version
    assert [package["version"] for package in server["packages"]] == [version]


def test_lockfile_has_the_project_version() -> None:
    lock = tomllib.loads(_read("uv.lock"))
    name = _pyproject()["project"]["name"]

    versions = [pkg["version"] for pkg in lock["package"] if pkg["name"] == name]

    assert versions == [_version()]


def test_changelog_has_a_section_for_the_version() -> None:
    assert f"## [{_version()}]" in _read("CHANGELOG.md")


@pytest.mark.parametrize("readme", READMES)
def test_readme_pins_match_the_version(readme: str) -> None:
    pins = re.findall(r"tinkerforge-warp-mcp@(\d+\.\d+\.\d+)", _read(readme))

    assert pins
    assert set(pins) == {_version()}


@pytest.mark.parametrize("readme", READMES)
def test_readme_does_not_start_from_git(readme: str) -> None:
    assert "git+https" not in _read(readme)


@pytest.mark.parametrize("readme", READMES)
def test_readme_has_no_relative_links(readme: str) -> None:
    targets = re.findall(r"\]\(([^)\s]+)", _read(readme))
    relative = [t for t in targets if not t.startswith(("https://", "http://", "mailto:"))]

    assert relative == []


def test_readme_carries_the_registry_name() -> None:
    match = re.search(r"<!--\s*mcp-name:\s*(\S+)\s*-->", _read("README.md"))

    assert match is not None
    assert match.group(1) == _server()["name"]


def test_registry_name_belongs_to_the_github_owner() -> None:
    assert _server()["name"] == "io.github.arboeh/tinkerforge-warp-mcp"


def test_registry_description_is_short_enough() -> None:
    assert 0 < len(_server()["description"]) <= MAX_DESCRIPTION_LENGTH


def test_registry_package_points_at_the_pypi_project() -> None:
    package = _server()["packages"][0]

    assert package["registryType"] == "pypi"
    assert package["identifier"] == _pyproject()["project"]["name"]
    assert package["transport"] == {"type": "stdio"}


def test_registry_variables_match_the_readme_table() -> None:
    documented = set(re.findall(r"^\| `(WARP_[A-Z_]+)` \|", _read("README.md"), re.MULTILINE))
    declared = {var["name"] for var in _server()["packages"][0]["environmentVariables"]}

    assert declared == documented


def test_registry_marks_passwords_as_secret() -> None:
    variables = _server()["packages"][0]["environmentVariables"]

    secrets = {var["name"] for var in variables if var.get("isSecret")}

    assert secrets == {var["name"] for var in variables if "PASSWORD" in var["name"]}


def test_project_has_urls_for_pypi() -> None:
    urls = _pyproject()["project"]["urls"]

    assert {"Homepage", "Repository", "Issues", "Changelog"} <= set(urls)


def test_sdist_is_an_allowlist() -> None:
    include = _pyproject()["tool"]["hatch"]["build"]["targets"]["sdist"]["include"]

    # Exact list: "/" or a new entry would put .vscode/ and .github/ back into the sdist.
    assert sorted(include) == sorted(SDIST_INCLUDE)


def test_security_policy_supports_the_current_minor() -> None:
    major_minor = ".".join(_version().split(".")[:2])

    assert f"| {major_minor}.x" in _read("SECURITY.md")


@needs_workflow
def test_workflow_runs_on_version_tags_only() -> None:
    head, _ = _jobs(WORKFLOW.read_text(encoding="utf-8"))

    assert re.search(r"^on:\s*\n\s+push:\s*\n\s+tags:\s*\[\"v\*\"\]", head, re.MULTILINE)
    assert "branches" not in head
    assert "pull_request" not in head


@needs_workflow
def test_workflow_actions_are_pinned_by_commit() -> None:
    uses = re.findall(r"uses:\s*(\S+)", WORKFLOW.read_text(encoding="utf-8"))

    assert uses
    for reference in uses:
        _, _, ref = reference.partition("@")
        assert SHA_PATTERN.fullmatch(ref), reference


@needs_workflow
def test_workflow_has_no_open_placeholders() -> None:
    assert "REPLACE" not in WORKFLOW.read_text(encoding="utf-8")


@needs_workflow
def test_workflow_grants_id_token_only_to_the_publish_jobs() -> None:
    head, jobs = _jobs(WORKFLOW.read_text(encoding="utf-8"))

    assert "id-token" not in head
    assert set(jobs) == {"build"} | PUBLISH_JOBS
    for name, text in jobs.items():
        assert ("id-token: write" in text) == (name in PUBLISH_JOBS), name


@needs_workflow
def test_workflow_pypi_upload_waits_for_the_environment() -> None:
    _, jobs = _jobs(WORKFLOW.read_text(encoding="utf-8"))

    assert "name: pypi" in jobs["publish-pypi"]
    assert "needs: build" in jobs["publish-pypi"]
    assert "needs: publish-pypi" in jobs["publish-registry"]
    assert "uv publish" in jobs["publish-pypi"]
    assert "github-oidc" in jobs["publish-registry"]


@needs_workflow
def test_workflow_jobs_have_a_timeout() -> None:
    _, jobs = _jobs(WORKFLOW.read_text(encoding="utf-8"))

    for name, text in jobs.items():
        assert "timeout-minutes:" in text, name


@needs_workflow
def test_workflow_checks_tag_against_main() -> None:
    _, jobs = _jobs(WORKFLOW.read_text(encoding="utf-8"))

    assert "merge-base --is-ancestor" in jobs["build"]
    assert "origin/main" in jobs["build"]
