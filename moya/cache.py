"""Local TTL cache for existence checks — ``~/.cache/moya/cache.json``.

A second run of ``moya`` should finish in well under a second, so a positive or
negative existence answer is remembered for a short time (one hour by default).
Anything that could not be decided (offline, timeout, rate limit) is **never**
written: an unknown today must not turn into a cached answer tomorrow.

The file is untrusted input the moment it exists on disk, so:

* **No symlinks.** If the cache file or its folder is a symbolic link, the cache
  is neither read nor written — it cannot be pointed at another file.
* **Plain regular files only.** A directory, a named pipe or an oversized file
  is ignored instead of opened.
* **Corrupt JSON is not an error.** It reads as an empty cache and is replaced
  on the next successful save.
* **No secrets.** Only the existence verdict (``exists``, ``reason``, ``status``,
  ``kind`` and the trap metadata) is stored.  Tokens never enter the cache;
  error text was already redacted by :class:`moya.registries.RegistryClient`
  before it got here.
* **Schema version 2.** Entries may now carry the short trap-metadata block
  (age, release count, links, install hooks).  A file written by version 1
  (which had no metadata) is ignored rather than half-read: the next scan
  simply repopulates it.
* **Bounded.** Expired entries are dropped on load and save, and the file is
  capped at :data:`MAX_ENTRIES` entries and :data:`MAX_CACHE_BYTES` bytes.
* **Private permissions.** The folder is created ``0700`` and the file ``0600``,
  written atomically through a temporary file in the same folder.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from typing import TYPE_CHECKING

from .traps import PackageMeta, MAX_AGE_DAYS

if TYPE_CHECKING:  # pragma: no cover - import cycle only for type checkers
    from .registries import RegistryResult

CACHE_VERSION = 2
#: How long a found / missing answer is trusted, in seconds.
DEFAULT_TTL = 3600.0
MAX_ENTRIES = 5000
MAX_CACHE_BYTES = 4 * 1024 * 1024
MAX_KEY_CHARS = 2048
MAX_REASON_CHARS = 300
MAX_KIND_CHARS = 80


def default_cache_path() -> str:
    """``~/.cache/moya/cache.json`` (``XDG_CACHE_HOME`` and ``MOYA_CACHE_FILE`` respected)."""

    override = os.environ.get("MOYA_CACHE_FILE", "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    base = os.environ.get("XDG_CACHE_HOME", "").strip()
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.abspath(os.path.join(os.path.expanduser(base), "moya", "cache.json"))


class LocalCache:
    """A tiny thread-safe JSON cache of existence verdicts with a TTL."""

    def __init__(self, path: str | None = None, *, ttl: float = DEFAULT_TTL, enabled: bool = True) -> None:
        self.path = os.path.abspath(os.path.expanduser(path)) if path else default_cache_path()
        try:
            self.ttl = max(0.0, float(ttl))
        except (TypeError, ValueError):
            self.ttl = DEFAULT_TTL
        self.enabled = enabled
        self.hits = 0
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = {}
        self._loaded = False
        self._dirty = False

    # -- safety ----------------------------------------------------------

    def _unsafe(self) -> bool:
        """True when reading or writing the cache path would follow a symlink."""

        if not self.path or os.path.basename(self.path) in ("", ".", ".."):
            return True
        directory = os.path.dirname(self.path)
        if not directory:
            return True
        if os.path.islink(self.path) or os.path.islink(directory):
            return True
        try:
            if os.path.exists(self.path) and not os.path.isfile(self.path):
                return True
            if os.path.exists(directory) and not os.path.isdir(directory):
                return True
        except OSError:
            return True
        return False

    # -- loading ---------------------------------------------------------

    def _ensure_loaded(self) -> None:
        """Load once.  The caller must hold ``self._lock``."""

        if self._loaded:
            return
        self._loaded = True
        if not self.enabled or self._unsafe():
            return
        try:
            if not os.path.isfile(self.path) or os.path.getsize(self.path) > MAX_CACHE_BYTES:
                return
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError, UnicodeError):
            return
        if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
            return
        raw = data.get("entries")
        if not isinstance(raw, dict):
            return
        now = time.time()
        cleaned: dict[str, dict] = {}
        for key, entry in raw.items():
            if not isinstance(key, str) or not key or len(key) > MAX_KEY_CHARS:
                continue
            if not isinstance(entry, dict):
                continue
            exists = entry.get("exists")
            # Only a decided answer (True / False) is ever trusted.
            if not isinstance(exists, bool):
                continue
            expires = entry.get("expires_at")
            if isinstance(expires, bool) or not isinstance(expires, (int, float)):
                continue
            if float(expires) <= now:
                continue
            reason = entry.get("reason")
            status = entry.get("status")
            kind = entry.get("kind")
            meta = PackageMeta.from_dict(entry.get("meta")) if "meta" in entry else None
            cleaned[key] = {
                "exists": exists,
                "reason": reason[:MAX_REASON_CHARS] if isinstance(reason, str) else "",
                "status": status if isinstance(status, int) and not isinstance(status, bool) else None,
                "kind": kind[:MAX_KIND_CHARS] if isinstance(kind, str) else "",
                "meta": meta.to_dict() if meta is not None else None,
                "expires_at": float(expires),
            }
            if len(cleaned) >= MAX_ENTRIES:
                break
        self._entries = cleaned

    # -- reading / writing ----------------------------------------------

    def get(self, key: str) -> "RegistryResult | None":
        """The cached verdict for ``key``, or ``None`` when absent/expired."""

        if not self.enabled:
            return None
        from .registries import RegistryResult

        with self._lock:
            self._ensure_loaded()
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry["expires_at"] <= time.time():
                del self._entries[key]
                self._dirty = True
                return None
            self.hits += 1
            return RegistryResult(
                bool(entry["exists"]),
                entry.get("reason", ""),
                entry.get("status"),
                entry.get("kind", ""),
                PackageMeta.from_dict(entry.get("meta")) if entry.get("meta") is not None else None,
            )

    def put(self, key: str, result: "RegistryResult", ttl: float | None = None) -> bool:
        """Remember a decided verdict.  Unknowns and errors are never stored."""

        if not self.enabled:
            return False
        if not isinstance(key, str) or not key or len(key) > MAX_KEY_CHARS:
            return False
        exists = getattr(result, "exists", None)
        if exists is not True and exists is not False:
            return False
        seconds = self.ttl if ttl is None else max(0.0, float(ttl))
        if seconds <= 0:
            return False
        reason = getattr(result, "reason", "") or ""
        kind = getattr(result, "kind", "") or ""
        status = getattr(result, "status", None)
        meta = getattr(result, "meta", None)
        meta_dict = None
        if isinstance(meta, PackageMeta):
            meta_dict = meta.to_dict()
            days = meta_dict.get("created_days")
            if isinstance(days, int) and not isinstance(days, bool):
                meta_dict["created_days"] = max(0, min(days, MAX_AGE_DAYS))
        entry = {
            "exists": exists,
            "reason": str(reason)[:MAX_REASON_CHARS],
            "status": status if isinstance(status, int) and not isinstance(status, bool) else None,
            "kind": str(kind)[:MAX_KIND_CHARS],
            "meta": meta_dict,
            "expires_at": time.time() + seconds,
        }
        with self._lock:
            self._ensure_loaded()
            if len(self._entries) >= MAX_ENTRIES and key not in self._entries:
                # Drop the entry closest to expiry to stay bounded.
                oldest = min(self._entries, key=lambda item: self._entries[item]["expires_at"])
                del self._entries[oldest]
            self._entries[key] = entry
            self._dirty = True
        return True

    # -- persistence -----------------------------------------------------

    def save(self) -> bool:
        """Write the cache atomically.  Returns ``True`` when a file was written."""

        if not self.enabled:
            return False
        with self._lock:
            self._ensure_loaded()
            if self._unsafe():
                return False
            if not self._dirty and os.path.isfile(self.path):
                return True
            now = time.time()
            entries = {key: value for key, value in self._entries.items() if value["expires_at"] > now}
            if len(entries) > MAX_ENTRIES:
                ordered = sorted(entries.items(), key=lambda item: item[1]["expires_at"], reverse=True)
                entries = dict(ordered[:MAX_ENTRIES])
            self._entries = entries
            directory = os.path.dirname(self.path)
            try:
                os.makedirs(directory, mode=0o700, exist_ok=True)
                if os.path.islink(directory):
                    return False
                payload = json.dumps(
                    {"version": CACHE_VERSION, "saved_at": now, "entries": entries},
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                if len(payload.encode("utf-8")) > MAX_CACHE_BYTES:
                    return False
                fd, temporary = tempfile.mkstemp(prefix=".cache-", suffix=".tmp", dir=directory)
                try:
                    os.chmod(temporary, 0o600)
                    with os.fdopen(fd, "w", encoding="utf-8") as handle:
                        handle.write(payload)
                    os.replace(temporary, self.path)
                except OSError:
                    try:
                        os.unlink(temporary)
                    except OSError:
                        pass
                    return False
            except OSError:
                return False
            self._dirty = False
            return True

    def clear(self) -> bool:
        """Forget everything and delete the cache file.  Returns ``True`` if a file was removed."""

        with self._lock:
            self._entries = {}
            self._loaded = True
            self._dirty = False
        if self._unsafe():
            return False
        try:
            if os.path.isfile(self.path):
                os.unlink(self.path)
                return True
        except OSError:
            return False
        return False

    def __len__(self) -> int:
        with self._lock:
            self._ensure_loaded()
            now = time.time()
            return sum(1 for entry in self._entries.values() if entry["expires_at"] > now)
