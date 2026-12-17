![moya banner](https://raw.githubusercontent.com/hodoi-ing/moya/main/docs/moya-banner.png)

**모야 (moya)** — *"wait, what is this?!"* — v0.2.1 is a speed release: the same checks, still zero runtime
dependencies, far faster on every run after the first.

## New in 0.2.1

### Parallel lookups, one request per name
npm, PyPI, GitHub Actions, Docker Hub and URL checks run on a bounded thread pool (`--jobs`, default 8, max 64).
A package or link mentioned in several files is merged by a normalised name before any request is sent, and the
report is sorted by file, line and name afterwards — so the output order never depends on which answer came back
first.

### Local TTL cache — `~/.cache/moya/cache.json`
- A **found** or **missing** result is remembered for one hour (`$XDG_CACHE_HOME` and `$MOYA_CACHE_FILE` respected).
- **Unknowns are never cached**: offline, timeouts, rate limits and server errors are asked again next time.
- Written atomically with private permissions (`0600`, folder `0700`), bounded to 5,000 entries.
- Symlinked cache files or folders are refused, corrupt JSON falls back to an empty cache, and no token is ever
  stored.
- The second run of the same folder usually finishes in a few hundredths of a second and says so:

  ```text
  ✅ 12 checks · no problems · 0.03s · 12 from cache
  ✅ 검사 12건 · 문제 없음 · 0.03초 · 캐시 적중 12건
  ```

### New flags and fields
- `--no-cache` — ignore the cache and ask every registry again (neither read nor written); also `$MOYA_NO_CACHE=1`.
- `--clear-cache` — delete the cache file before scanning.
- `--json` now includes `summary.elapsed_ms` and `summary.cache_hits` (alongside `elapsed_seconds`).

### Browser checker (`docs/index.html`)
Tab 2 (packages & manifests) now checks up to **8 names at once** instead of one at a time, removes duplicate
targets, and keeps answers in memory for the rest of the page session (results, HTTP responses and in-flight
requests), so checking the same list again is instant. Elapsed time and cache hits are shown in Korean and English.

## Install

```bash
pipx install git+https://github.com/hodoi-ing/moya.git
cd my-project && moya
```

Or with no terminal at all: add `uses: hodoi-ing/moya@v0.2.1` to a workflow.

**Full changelog:** [CHANGELOG.md](https://github.com/hodoi-ing/moya/blob/main/CHANGELOG.md)
