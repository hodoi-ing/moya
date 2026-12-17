"""Registry lookups — does this name actually exist?

Every lookup returns a :class:`RegistryResult` instead of raising.  ``exists``
is ``True`` (found), ``False`` (definitely not there) or ``None`` (could not
tell: offline, timeout, rate limit).  An unknown is never reported as a
problem: moya would rather stay quiet than cry wolf at a beginner.

Security rules for every request this module makes:

* **http and https only.**  ``file:``, ``ftp:``, ``data:``, ``javascript:`` and
  every other scheme is refused before a socket is opened, so a link written
  in a scanned README cannot make moya read a local file.
* **Public addresses only.**  ``localhost``, private ranges (``10/8``,
  ``172.16/12``, ``192.168/16``), loopback, link-local, CGNAT and IPv6
  equivalents are refused, and redirects are re-checked the same way.  A
  scanned repository cannot use moya as a probe into the network it runs on.
* **Bounded.**  A fixed timeout, and at most :data:`MAX_RESPONSE_BYTES` of a
  response body are read.
* **No secrets in output.**  A GitHub token travels in a header only, never in
  a URL, and is scrubbed from any error text before it reaches a report.
"""

from __future__ import annotations

import datetime
import ipaddress
import json
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

from .containers import split_image
from .traps import INSTALL_HOOKS, MAX_AGE_DAYS, MAX_RELEASES, PackageMeta

USER_AGENT = "moya-check (+https://github.com/hodoi-ing/moya)"

NPM_REGISTRY = "https://registry.npmjs.org/"
NPM_PACKAGE = "https://registry.npmjs.org/{name}"
NPM_LATEST = "https://registry.npmjs.org/{name}/latest"
PYPI_JSON = "https://pypi.org/pypi/{name}/json"
GITHUB_REPO = "https://api.github.com/repos/{slug}"
DOCKER_HUB = "https://hub.docker.com/v2/repositories/{path}"
DOCKER_HUB_TAG = "https://hub.docker.com/v2/repositories/{path}/tags/{tag}"

ALLOWED_SCHEMES = ("http", "https")
MAX_RESPONSE_BYTES = 64 * 1024
MIN_TIMEOUT = 1.0
MAX_TIMEOUT = 60.0
REDACTED = "***"

#: Names that never leave the machine, whatever DNS says.
LOCAL_NAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata",
        "metadata.google.internal",
        "instance-data",
    }
)
LOCAL_SUFFIXES = (".localhost", ".local", ".localdomain", ".internal", ".home.arpa", ".test", ".invalid")

#: Names we have already decided about, so one scan resolves each host once.
_HOST_CACHE: dict[str, tuple[bool, str]] = {}
_HOST_LOCK = threading.Lock()
HOST_CACHE_LIMIT = 512

#: ``(allowed, reason)`` for a host name.
HostPolicy = Callable[[str], "tuple[bool, str]"]


# ---------------------------------------------------------------------------
# address policy
# ---------------------------------------------------------------------------


def _ip_is_public(value: str) -> bool:
    """True only for a globally routable address."""

    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if address.version == 6:
        mapped = address.ipv4_mapped
        if mapped is not None:
            address = mapped
        elif getattr(address, "scope_id", None):
            return False
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    ):
        return False
    return address.is_global


def host_is_public(host: str) -> tuple[bool, str]:
    """``(allowed, reason)`` — refuse anything that is not a public host."""

    name = (host or "").strip().strip("[]").rstrip(".").lower()
    if not name:
        return False, "the address has no host name"
    with _HOST_LOCK:
        cached = _HOST_CACHE.get(name)
    if cached is not None:
        return cached

    verdict = _judge_host(name)
    with _HOST_LOCK:
        if len(_HOST_CACHE) >= HOST_CACHE_LIMIT:
            _HOST_CACHE.clear()
        _HOST_CACHE[name] = verdict
    return verdict


def _judge_host(name: str) -> tuple[bool, str]:
    if name in LOCAL_NAMES or name.endswith(LOCAL_SUFFIXES):
        return False, f"{name} is a local name, so it is not checked"
    try:
        literal = ipaddress.ip_address(name)
    except ValueError:
        literal = None
    if literal is not None:
        if _ip_is_public(str(literal)):
            return True, ""
        return False, f"{name} is a private or reserved address, so it is not checked"
    try:
        infos = socket.getaddrinfo(name, None, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError, OSError):
        # Nothing resolves here.  There is no address to protect, and the
        # request itself will fail into a harmless "could not check".
        return True, ""
    for info in infos:
        address = info[4][0]
        if not _ip_is_public(address):
            return False, f"{name} points at a private address, so it is not checked"
    return True, ""


def url_is_allowed(url: str, host_policy: HostPolicy | None = None) -> tuple[bool, str]:
    """``(allowed, reason)`` for a full URL, before any connection is made."""

    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False, "the address cannot be read"
    scheme = (parsed.scheme or "").lower()
    if scheme not in ALLOWED_SCHEMES:
        return False, f"only http and https addresses are checked ({scheme or 'no scheme'})"
    if parsed.username or parsed.password:
        return False, "an address with a user name or password inside it is not checked"
    policy = host_policy or host_is_public
    return policy(parsed.hostname or "")


def redact(value: str, token: str | None) -> str:
    """Remove a secret from text that is about to be shown."""

    text = str(value or "")
    if token:
        text = text.replace(token, REDACTED)
    return text


def _host_of(url: str) -> str:
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


# ---------------------------------------------------------------------------
# fetching
# ---------------------------------------------------------------------------


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only when its target passes the same policy.

    The Authorization header is dropped when the host changes, so a token for
    api.github.com can never be forwarded to another server.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102 - stdlib signature
        allowed, _reason = url_is_allowed(newurl)
        if not allowed:
            return None
        new_request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_request is None:
            return None
        try:
            old_host = urllib.parse.urlsplit(req.full_url).netloc.lower()
            new_host = urllib.parse.urlsplit(newurl).netloc.lower()
        except ValueError:
            return None
        if old_host != new_host:
            for carrier in (new_request.headers, getattr(new_request, "unredirected_hdrs", {})):
                if "Authorization" in carrier:
                    del carrier["Authorization"]
        return new_request


OPENER = urllib.request.build_opener(_SafeRedirectHandler())


def open_url(request: urllib.request.Request, timeout: float):
    """One HTTP request, with moya's redirect policy applied."""

    return OPENER.open(request, timeout=timeout)


@dataclass(frozen=True)
class RegistryResult:
    """Outcome of one existence check.

    ``meta`` carries the handful of facts a trap verdict needs, when the
    registry document happened to include them.  It is ``None`` for a plain
    existence check and for any answer that could not be read, and an absent
    metadata field is never treated as a bad one.
    """

    exists: bool | None
    reason: str = ""
    status: int | None = None
    kind: str = ""  # a finer message choice, e.g. "docker-tag"
    meta: PackageMeta | None = None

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
    """Checks names against npm, PyPI, Docker Hub, GitHub and plain URLs, with a cache."""

    def __init__(
        self,
        timeout: float = 10.0,
        user_agent: str = USER_AGENT,
        github_token: str | None = None,
        host_policy: HostPolicy | None = None,
        cache=None,
    ) -> None:
        self.timeout = _clamp_timeout(timeout)
        self.user_agent = user_agent
        self.github_token = github_token
        self.host_policy = host_policy
        #: Optional :class:`moya.cache.LocalCache` shared between runs on disk.
        self.local_cache = cache
        self._cache: dict[tuple[str, str], RegistryResult] = {}
        self._lock = threading.Lock()

    @property
    def cache_hits(self) -> int:
        """How many lookups were answered from the local TTL cache so far."""

        return int(getattr(self.local_cache, "hits", 0) or 0)

    def flush_cache(self) -> bool:
        """Persist the local TTL cache (no-op when none is attached)."""

        return bool(self.local_cache.save()) if self.local_cache is not None else False

    # -- plumbing ---------------------------------------------------------

    def _allowed(self, url: str) -> tuple[bool, str]:
        return url_is_allowed(url, self.host_policy)

    def _request(self, url: str, method: str = "GET") -> tuple[int | None, bytes, str]:
        # Percent-encode anything a HTTP request line cannot carry (spaces,
        # Korean characters in a copied link) instead of failing on it.
        url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")
        allowed, reason = self._allowed(url)
        if not allowed:
            return None, b"", f"skipped by moya — {reason}"
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, text/html;q=0.8, */*;q=0.5",
        }
        if self.github_token and _host_of(url) == "api.github.com":
            # Compare the host, not a substring: api.github.com.example.net is not GitHub.
            headers["Authorization"] = f"Bearer {self.github_token}"
        request = urllib.request.Request(url, method=method, headers=headers)
        try:
            with open_url(request, self.timeout) as response:
                return response.status, response.read(MAX_RESPONSE_BYTES), ""
        except urllib.error.HTTPError as exc:
            return exc.code, b"", redact(f"HTTP {exc.code}", self.github_token)
        except urllib.error.URLError as exc:
            return None, b"", redact(str(getattr(exc, "reason", exc)), self.github_token)
        except (TimeoutError, OSError) as exc:
            return None, b"", redact(str(exc) or exc.__class__.__name__, self.github_token)
        except (ValueError, UnicodeError) as exc:
            return None, b"", redact(str(exc) or "the address cannot be requested", self.github_token)

    def _cached(self, key: tuple[str, str], compute) -> RegistryResult:
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        local = self.local_cache
        disk_key = f"{key[0]}:{key[1]}"
        if local is not None:
            stored = local.get(disk_key)
            if stored is not None:
                with self._lock:
                    self._cache[key] = stored
                return stored
        result = compute()
        with self._lock:
            self._cache[key] = result
        if local is not None:
            # put() ignores unknowns, timeouts and rate limits on its own.
            local.put(disk_key, result)
        return result

    def _verdict(self, status: int | None, error: str, what: str) -> RegistryResult:
        error = redact(error, self.github_token)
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

    def npm_meta(self, name: str) -> RegistryResult:
        """Does ``name`` exist on npm, and what does its metadata say about it?

        The full packument carries ``time.created``, the release count and each
        version's manifest (so its install hooks).  A popular package's
        packument is far larger than :data:`MAX_RESPONSE_BYTES`, so when the
        body is cut off the small ``/latest`` manifest is fetched instead: it
        still has the hooks and the links, and the missing creation date simply
        means the \"brand new\" signal stays quiet.
        """

        key = ("npm-meta", _normalise(name))

        def compute() -> RegistryResult:
            url = NPM_PACKAGE.format(name=urllib.parse.quote(name, safe="@"))
            status, body, error = self._request(url)
            if status != 200:
                return self._verdict(status, error, "npm")
            data = _load_json(body)
            if data is None:
                return self._npm_latest(name)
            return RegistryResult(True, "", status, "", npm_meta_from(data))

        return self._cached(key, compute)

    def _npm_latest(self, name: str) -> RegistryResult:
        url = NPM_LATEST.format(name=urllib.parse.quote(name, safe="@"))
        status, body, error = self._request(url)
        if status != 200:
            return self._verdict(status, error, "npm")
        data = _load_json(body)
        return RegistryResult(True, "", status, "", npm_meta_from(data if isinstance(data, dict) else {}))

    def pypi_meta(self, name: str) -> RegistryResult:
        """Does ``name`` exist on PyPI, and what does its metadata say about it?"""

        key = ("pypi-meta", _normalise(name))

        def compute() -> RegistryResult:
            url = PYPI_JSON.format(name=urllib.parse.quote(name, safe=""))
            status, body, error = self._request(url)
            if status != 200:
                return self._verdict(status, error, "PyPI")
            data = _load_json(body)
            meta = pypi_meta_from(data) if isinstance(data, dict) else None
            return RegistryResult(True, "", status, "", meta)

        return self._cached(key, compute)

    def github_repo(self, slug: str) -> RegistryResult:
        """Does ``owner/repo`` exist on GitHub?"""

        key = ("github", _normalise(slug))

        def compute() -> RegistryResult:
            status, _body, error = self._request(GITHUB_REPO.format(slug=urllib.parse.quote(slug, safe="/")))
            return self._verdict(status, error, "GitHub")

        return self._cached(key, compute)

    def docker(self, image: str, tag: str = "") -> RegistryResult:
        """Does this image (and tag) exist on Docker Hub's public registry?"""

        ref = split_image(f"{image}:{tag}" if tag and ":" not in image else image)
        if not ref.on_docker_hub:
            return RegistryResult(None, "only Docker Hub images are checked", None)
        key = ("docker", f"{ref.hub_path}:{tag}" if tag else ref.hub_path)

        def compute() -> RegistryResult:
            if tag:
                url = DOCKER_HUB_TAG.format(
                    path=urllib.parse.quote(ref.hub_path, safe="/"),
                    tag=urllib.parse.quote(tag, safe=""),
                )
                status, _body, error = self._request(url)
                result = self._verdict(status, error, "Docker Hub")
                if result.missing:
                    # The image may simply not exist at all: say which is true.
                    if self.docker(image).missing:
                        return RegistryResult(False, "not found (Docker Hub)", status)
                    return RegistryResult(False, f"no such tag ({tag})", status, kind="docker-tag")
                return result
            url = DOCKER_HUB.format(path=urllib.parse.quote(ref.hub_path, safe="/"))
            status, _body, error = self._request(url)
            return self._verdict(status, error, "Docker Hub")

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
            if status < 300:
                return RegistryResult(True, "", status)
            if status in (404, 410):
                return RegistryResult(False, f"HTTP {status}", status)
            if status in (301, 302, 303, 307, 308):
                return RegistryResult(None, f"redirects somewhere moya does not follow (HTTP {status})", status)
            if status in (401, 403, 429):
                return RegistryResult(None, f"blocked or rate limited (HTTP {status})", status)
            if status >= 500:
                return RegistryResult(None, f"server error (HTTP {status})", status)
            return RegistryResult(None, f"HTTP {status}", status)

        return self._cached(key, compute)


# ---------------------------------------------------------------------------
# trap metadata
# ---------------------------------------------------------------------------


def _load_json(body: bytes) -> dict | None:
    """The response body as an object, or ``None`` when it is not one."""

    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except (ValueError, UnicodeError):
        return None
    return data if isinstance(data, dict) else None


def _days_since(value: object) -> int | None:
    """Whole days between an ISO timestamp and now, bounded to a sane range."""

    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    delta = datetime.datetime.now(datetime.timezone.utc) - moment
    days = int(delta.total_seconds() // 86400)
    return max(0, min(days, MAX_AGE_DAYS))


def _has_link(value: object) -> bool:
    """True when a repository / homepage field actually carries an address."""

    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return any(_has_link(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_link(item) for item in value)
    return False


def npm_meta_from(data: dict) -> PackageMeta:
    """Trap metadata from an npm packument (or a single version manifest)."""

    if not isinstance(data, dict):
        return PackageMeta()
    versions = data.get("versions")
    releases = len(versions) if isinstance(versions, dict) else None
    if releases is not None:
        releases = max(0, min(releases, MAX_RELEASES))
    tags = data.get("dist-tags")
    latest = ""
    if isinstance(tags, dict) and isinstance(tags.get("latest"), str):
        latest = tags["latest"]
    manifest: dict = {}
    if isinstance(versions, dict):
        candidate = versions.get(latest) if latest else None
        if isinstance(candidate, dict):
            manifest = candidate
    if not manifest:
        # The /latest endpoint answers with the manifest itself.
        manifest = data
    scripts = manifest.get("scripts")
    hooks: tuple[str, ...] = ()
    if isinstance(scripts, dict):
        hooks = tuple(name for name in INSTALL_HOOKS if isinstance(scripts.get(name), str))
    time = data.get("time")
    created_days = _days_since(time.get("created")) if isinstance(time, dict) else None
    repository = manifest.get("repository")
    if not _has_link(repository):
        repository = data.get("repository")
    homepage = manifest.get("homepage") or data.get("homepage")
    version = manifest.get("version") if isinstance(manifest.get("version"), str) else latest
    description = manifest.get("description") or data.get("description") or ""
    return PackageMeta(
        created_days=created_days,
        releases=releases,
        has_repo=_has_link(repository),
        has_homepage=_has_link(homepage),
        hooks=hooks,
        deprecated=bool(manifest.get("deprecated")),
        latest=str(version or "")[:40],
        description=str(description)[:200] if isinstance(description, str) else "",
    )


#: Hosts that count as a source repository when a PyPI project links to one.
SOURCE_HOSTS = ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org", "sr.ht", "sourceforge.net")


def pypi_meta_from(data: dict) -> PackageMeta:
    """Trap metadata from the PyPI JSON API document."""

    if not isinstance(data, dict):
        return PackageMeta()
    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    releases = data.get("releases")
    count = None
    earliest: int | None = None
    if isinstance(releases, dict):
        filled = 0
        checked = 0
        for files in releases.values():
            if not isinstance(files, list):
                continue
            checked += 1
            if files:
                filled += 1
            for item in files[:20]:
                if not isinstance(item, dict):
                    continue
                for key in ("upload_time_iso_8601", "upload_time"):
                    days = _days_since(item.get(key))
                    if days is not None:
                        earliest = days if earliest is None else max(earliest, days)
                        break
            if checked >= MAX_RELEASES:
                break
        count = filled or None
    urls = info.get("project_urls") if isinstance(info.get("project_urls"), dict) else {}
    links = [str(value) for value in urls.values() if isinstance(value, str)]
    has_repo = any(host in link.lower() for link in links for host in SOURCE_HOSTS)
    if not has_repo and links:
        # Some projects only put the repository under a "Source" / "Code" key.
        has_repo = any(
            str(key).strip().lower() in ("source", "source code", "repository", "code", "github", "gitlab")
            for key in urls
        )
    homepage = info.get("home_page")
    if not _has_link(homepage):
        homepage = urls.get("Homepage") or urls.get("homepage") or urls.get("Website") or ""
    version = info.get("version") if isinstance(info.get("version"), str) else ""
    summary = info.get("summary") or ""
    return PackageMeta(
        created_days=earliest,
        releases=count,
        has_repo=has_repo,
        has_homepage=_has_link(homepage),
        hooks=(),
        deprecated=False,
        latest=str(version or "")[:40],
        description=str(summary)[:200] if isinstance(summary, str) else "",
    )


def _clamp_timeout(value: float) -> float:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return 10.0
    if seconds != seconds:  # NaN
        return 10.0
    return max(MIN_TIMEOUT, min(seconds, MAX_TIMEOUT))
