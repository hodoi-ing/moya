"""Slopsquatting traps — the package exists, but it is not the one you meant.

moya's first question is "does this name exist?". This module answers the
second one: *is this a name somebody parked to catch a typo?* An attacker does
not need to invent a name an AI would hallucinate; they register a name close
to a popular one (``reqeusts``, ``openai-helper``) and wait. The registry says
"exists", and the install runs their code.

Everything here is a pure function over the metadata a registry already sent
back with its answer, so a trap verdict costs no extra request and never
guesses: when the metadata is missing or unreadable, the verdict is *safe* and
silent rather than suspicious.

Signals (each one is shown to the reader with its own plain-language reason):

* ``new`` — first published within :data:`TRAP_MAX_AGE_DAYS` days.
* ``sparse`` — a single release and no source repository or homepage link.
* ``hooks`` — an npm lifecycle install hook (``preinstall``, ``install``,
  ``postinstall``) that runs code the moment you install.
* ``lookalike`` — a name that copies a popular package with a ``-ai`` /
  ``-gpt`` / ``-helper`` / ``-utils`` / ``-wrapper`` suffix, or sits within a
  Damerau-Levenshtein distance of 2 of one, *and* has thin metadata.
* ``placeholder`` — npm's empty ``0.0.1-security`` parking spot.

A name on the curated popular list is never called a trap: for those, a hook
is kept as a note ("this really does run code at install time") instead of a
blocking signal, because ``sharp``, ``esbuild`` and ``playwright`` are supposed
to have one.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .similar import POPULAR, similar_names

#: A package first published more recently than this is "brand new".
TRAP_MAX_AGE_DAYS = 30
#: Guard against a silly value from a registry response (100 years).
MAX_AGE_DAYS = 36_500
#: A real package never has more versions than this; keeps the number honest.
MAX_RELEASES = 100_000
#: npm lifecycle scripts that run during an install.
INSTALL_HOOKS = ("preinstall", "install", "postinstall")
#: Suffixes that make a copy of a popular name look official.
LOOKALIKE_SUFFIXES = ("-ai", "-gpt", "-helper", "-utils", "-wrapper")
#: How close a name may be to a popular one before it is a copy.
LOOKALIKE_DISTANCE = 2
#: npm parks a squatted name as this version: it answers 200 with nothing in it.
PLACEHOLDER_VERSIONS = ("0.0.1-security",)

SAFE = "safe"
SUSPECT = "suspect"


@dataclass(frozen=True)
class PackageMeta:
    """The few facts about a package that a trap verdict needs.

    Every field is optional on purpose: a registry that answered with a
    truncated or older document gives us some of these and not others, and an
    absent fact must never read as a bad one.
    """

    created_days: int | None = None  #: days since the first release
    releases: int | None = None  #: how many versions are published
    has_repo: bool | None = None  #: a source repository link is declared
    has_homepage: bool | None = None  #: a homepage link is declared
    hooks: tuple[str, ...] = ()  #: npm lifecycle install hooks, in order
    deprecated: bool = False
    latest: str = ""
    description: str = ""

    # -- serialisation for the local cache -------------------------------

    def to_dict(self) -> dict:
        """A JSON-safe form, small enough for the cache file."""

        return {
            "created_days": self.created_days,
            "releases": self.releases,
            "has_repo": self.has_repo,
            "has_homepage": self.has_homepage,
            "hooks": list(self.hooks),
            "deprecated": self.deprecated,
            "latest": self.latest,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, raw: object) -> "PackageMeta | None":
        """Rebuild from cache JSON, refusing anything that does not fit.

        The cache file is untrusted input: one bad field drops the whole entry
        rather than half-trusting it.
        """

        if not isinstance(raw, dict):
            return None
        days = _clean_int(raw.get("created_days"), 0, MAX_AGE_DAYS)
        releases = _clean_int(raw.get("releases"), 0, MAX_RELEASES)
        has_repo = _clean_flag(raw.get("has_repo"))
        has_homepage = _clean_flag(raw.get("has_homepage"))
        hooks_raw = raw.get("hooks")
        hooks: list[str] = []
        if isinstance(hooks_raw, list):
            for item in hooks_raw[: len(INSTALL_HOOKS)]:
                if isinstance(item, str) and item in INSTALL_HOOKS and item not in hooks:
                    hooks.append(item)
        deprecated = raw.get("deprecated") is True
        latest = _clean_text(raw.get("latest"), 40)
        description = _clean_text(raw.get("description"), 200)
        return cls(
            created_days=days,
            releases=releases,
            has_repo=has_repo,
            has_homepage=has_homepage,
            hooks=tuple(hooks),
            deprecated=deprecated,
            latest=latest,
            description=description,
        )


def _clean_int(value: object, low: int, high: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return max(low, min(value, high))


def _clean_flag(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _clean_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value[:limit]


@dataclass(frozen=True)
class TrapSignal:
    """One concrete reason a package looks like a trap."""

    code: str  # new | sparse | hooks | lookalike | placeholder
    detail: str = ""

    @property
    def message_key(self) -> str:
        return f"trap_{self.code}"


@dataclass(frozen=True)
class TrapVerdict:
    """``safe`` or ``suspect``, with the reasons that led there."""

    signals: tuple[TrapSignal, ...] = ()
    notes: tuple[TrapSignal, ...] = ()

    @property
    def status(self) -> str:
        return SUSPECT if self.signals else SAFE

    @property
    def suspect(self) -> bool:
        return bool(self.signals)

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(signal.code for signal in self.signals)

    def values(self) -> dict:
        """What the report needs to describe this verdict in one line."""

        return {"reasons": len(self.signals)}


def _popular(ecosystem: str) -> tuple[str, ...]:
    return POPULAR.get((ecosystem or "").strip().lower(), ())


def is_verified_popular(name: str, ecosystem: str) -> bool:
    """Is this one of the packages moya already knows is real and wanted?"""

    lowered = (name or "").strip().lower()
    return bool(lowered) and lowered in {item.lower() for item in _popular(ecosystem)}


def _core(name: str) -> str:
    """The part of a name a copy is built from (a scope is not the name)."""

    return (name or "").strip().lower().rsplit("/", 1)[-1]


def _is_new(meta: PackageMeta) -> bool:
    return meta.created_days is not None and meta.created_days <= TRAP_MAX_AGE_DAYS


def _is_sparse(meta: PackageMeta) -> bool:
    return (
        meta.releases is not None
        and meta.releases <= 1
        and meta.has_repo is False
        and meta.has_homepage is False
    )


def _is_thin(meta: PackageMeta) -> bool:
    """Thin metadata: the shape a parked name has, and a real library does not."""

    if _is_sparse(meta) or _is_new(meta):
        return True
    if meta.hooks:
        return True
    return meta.releases is not None and meta.releases <= 1 and meta.has_repo is False


def _lookalike(name: str, ecosystem: str, meta: PackageMeta) -> TrapSignal | None:
    """A copy of a popular name — only when the metadata is thin as well."""

    core = _core(name)
    popular = _popular(ecosystem)
    known = {item.lower() for item in popular}
    if not core or core in known or not _is_thin(meta):
        return None

    for suffix in LOOKALIKE_SUFFIXES:
        if core.endswith(suffix) and len(core) - len(suffix) >= 3:
            return TrapSignal("lookalike", suffix)
    for _distance, near in similar_names(name, ecosystem, limit=1):
        if near.lower() != core:
            return TrapSignal("lookalike", near)
    return None


def assess(name: str, ecosystem: str, meta: PackageMeta | None) -> TrapVerdict:
    """Judge one package's metadata. No network, no guessing.

    ``meta`` is ``None`` when the registry answer carried no usable metadata
    (a huge document cut off by the size limit, an unknown answer, an older
    cache entry). That is not evidence of anything, so the verdict is safe.
    """

    if meta is None:
        return TrapVerdict()

    if is_verified_popular(name, ecosystem):
        # A name we know is wanted: keep the facts, never block on them.
        notes: list[TrapSignal] = []
        if meta.hooks:
            notes.append(TrapSignal("hooks", ", ".join(meta.hooks)))
        if meta.deprecated:
            notes.append(TrapSignal("deprecated"))
        return TrapVerdict((), tuple(notes))

    signals: list[TrapSignal] = []
    if meta.latest and meta.latest in PLACEHOLDER_VERSIONS:
        signals.append(TrapSignal("placeholder", meta.latest))
    if _is_new(meta):
        signals.append(TrapSignal("new", str(meta.created_days)))
    if _is_sparse(meta):
        signals.append(TrapSignal("sparse"))
    if meta.hooks:
        signals.append(TrapSignal("hooks", ", ".join(meta.hooks)))
    lookalike = _lookalike(name, ecosystem, meta)
    if lookalike is not None:
        signals.append(lookalike)
    return TrapVerdict(tuple(signals))


def describe(verdict: TrapVerdict) -> list[TrapSignal]:
    """Signals first, then notes — the order a report shows them in."""

    return list(verdict.signals) + list(verdict.notes)


def with_notes(verdict: TrapVerdict, *extra: TrapSignal) -> TrapVerdict:
    """Add non-blocking facts (a deprecation notice, say) to a verdict."""

    return replace(verdict, notes=verdict.notes + tuple(extra))
