"""Shared test helpers."""

from __future__ import annotations

import os

from moya.registries import RegistryResult

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")


def fixture(name: str) -> str:
    return os.path.join(FIXTURES, name)


class FakeClient:
    """A RegistryClient stand-in: no network, every name is known or missing."""

    def __init__(self, found=(), unknown=()):
        self.found = {(ecosystem, name.lower()) for ecosystem, name in found}
        self.unknowns = {(ecosystem, name.lower()) for ecosystem, name in unknown}
        self.calls: list[tuple[str, str]] = []

    def _result(self, ecosystem: str, name: str) -> RegistryResult:
        key = (ecosystem, name.lower())
        self.calls.append(key)
        if key in self.unknowns:
            return RegistryResult(None, "no response", None)
        if key in self.found:
            return RegistryResult(True, "", 200)
        return RegistryResult(False, "not found", 404)

    def npm(self, name: str) -> RegistryResult:
        return self._result("npm", name)

    def pypi(self, name: str) -> RegistryResult:
        return self._result("pypi", name)

    def github_repo(self, slug: str) -> RegistryResult:
        return self._result("github", slug)

    def url(self, address: str) -> RegistryResult:
        return self._result("url", address)


# Names that really exist on the public registries, used by the fixtures.
REAL_NPM = [
    ("npm", "express"),
    ("npm", "jest"),
    ("npm", "react"),
]
REAL_PYPI = [
    ("pypi", "flask"),
    ("pypi", "pytest"),
    ("pypi", "requests"),
    ("pypi", "pyyaml"),
]
REAL_GITHUB = [("github", "actions/checkout")]
