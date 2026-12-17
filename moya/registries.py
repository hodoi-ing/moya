"""Registry lookups — does this name actually exist?

Every lookup returns a :class:`RegistryResult` instead of raising.  ``exists``
is ``True`` (found), ``False`` (definitely not there) or ``None`` (could not
tell: offline, timeout, rate limit).  An unknown is never reported as a
problem: moya would rather stay quiet than cry wolf at a beginner.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

USER_AGENT = "moya-check (+https://github.com/hodoi-ing/moya)"

NPM_REGISTRY = "https://registry.npmjs.org/"
PYPI_JSON = "https://pypi.org/pypi/{name}/json"
GITHUB_REPO = "https://api.github.com/repos/{slug}"


@dataclass(frozen=True)
class RegistryResult:
    """Outcome of one existence check."""

    exists: bool | None
    reason: str = ""
    status: int | None = None

    @property
    def found(self) -> bool:
        return self.exists is True

    @property
    def missing(self) -> bool:
        return self.exists is False

    @property
    def unknown(self) -> bool:
        return self.exists is None


def _normalise(name: str) -> str:
    return name.strip().lower()


class RegistryClient:
    """Checks names against npm, PyPI, GitHub and plain URLs, with a cache."""

    def __init__(
        self,
        timeout: float = 10.0,
        user_agent: str = USER_AGENT,
        github_token: str | None = None,
    ) -> None:
        self.timeout = timeout
        self.user_agent = user_agent
        self.github_token = github_token
        self._cache: dict[tuple[str, str], RegistryResult] = {}
        self._lock = threading.Lock()

    # -- plumbing ---------------------------------------------------------

    def _request(self, url: str, method: str = "GET") -> tuple[int | None, bytes, str]:
        # Percent-encode anything a HTTP request line cannot carry (spaces,
        # Korean characters in a copied link) instead of failing on it.
        url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, text/html;q=0.8, */*;q=0.5",
        }
        if self.github_token and "api.github.com" in url:
            headers["Authorization"] = f"Bearer {self.github_token}"
        request = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.status, response.read(4096), ""
        except urllib.error.HTTPError as exc:
            return exc.code, b"", f"HTTP {exc.code}"
        except urllib.error.URLError as exc:
            return None, b"", str(getattr(exc, "reason", exc))
        except (TimeoutError, OSError) as exc:
            return None, b"", str(exc) or exc.__class__.__name__
        except (ValueError, UnicodeError) as exc:
            return None, b"", str(exc) or "the address cannot be requested"

    def _cached(self, key: tuple[str, str], compute) -> RegistryResult:
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        result = compute()
        with self._lock:
            self._cache[key] = result
        return result

    @staticmethod
    def _verdict(status: int | None, error: str, what: str) -> RegistryResult:
        if status == 200:
            return RegistryResult(True, "", status)
        if status in (404, 410):
            return RegistryResult(False, f"not found ({what})", status)
        if status in (401, 403, 429):
            return RegistryResult(None, "rate limited or blocked", status)
        if status is None:
            return RegistryResult(None, error or "no response", None)
        if 500 <= status < 600:
            return RegistryResult(None, f"{what} is having trouble (HTTP {status})", status)
        return RegistryResult(None, error or f"HTTP {status}", status)

    # -- registries -------------------------------------------------------

    def npm(self, name: str) -> RegistryResult:
        """Is there a package called ``name`` on the npm registry?"""

        key = ("npm", _normalise(name))

        def compute() -> RegistryResult:
            url = NPM_REGISTRY + urllib.parse.quote(name, safe="@")
            status, body, error = self._request(url)
            if status == 200:
                try:
                    json.loads(body.decode("utf-8", "replace"))
                except ValueError:
                    pass
                return RegistryResult(True, "", status)
            return self._verdict(status, error, "npm")

        return self._cached(key, compute)

    def pypi(self, name: str) -> RegistryResult:
        """Is there a project called ``name`` on PyPI?"""

        key = ("pypi", _normalise(name))

        def compute() -> RegistryResult:
            url = PYPI_JSON.format(name=urllib.parse.quote(name, safe=""))
            status, _body, error = self._request(url)
            return self._verdict(status, error, "PyPI")

        return self._cached(key, compute)

    def github_repo(self, slug: str) -> RegistryResult:
        """Does ``owner/repo`` exist on GitHub?"""

        key = ("github", _normalise(slug))

        def compute() -> RegistryResult:
            status, _body, error = self._request(GITHUB_REPO.format(slug=slug))
            return self._verdict(status, error, "GitHub")

        return self._cached(key, compute)

    def url(self, address: str) -> RegistryResult:
        """Does this link answer?  HEAD first, then GET for picky servers."""

        key = ("url", address)

        def compute() -> RegistryResult:
            status, _body, error = self._request(address, method="HEAD")
            if status is None or status in (400, 401, 403, 405, 406, 429, 501):
                fallback_status, _body, fallback_error = self._request(address)
                if fallback_status is not None:
                    status, error = fallback_status, fallback_error
            if status is None:
                return RegistryResult(None, error or "no response", None)
            if status < 400:
                return RegistryResult(True, "", status)
            if status in (404, 410):
                return RegistryResult(False, f"HTTP {status}", status)
            if status in (401, 403, 429):
                return RegistryResult(None, f"blocked or rate limited (HTTP {status})", status)
            if status >= 500:
                return RegistryResult(None, f"server error (HTTP {status})", status)
            return RegistryResult(None, f"HTTP {status}", status)

        return self._cached(key, compute)
