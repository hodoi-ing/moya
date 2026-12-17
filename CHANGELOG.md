# Changelog

## 0.1.0 — 2026-12-17

First public release.

### Added

- **`moya` / `moya scan [path]`** — checks a folder and reports only names that do not exist.
  Running `moya` with no arguments scans the current folder.
- **Dependency manifests** — `package.json` (dependencies, dev, peer, optional), `requirements*.txt`,
  `pyproject.toml` (PEP 621 dependencies, optional-dependencies, Poetry and PDM groups). npm and PyPI are
  asked whether the name exists.
- **Imports in source** — Python via `ast` (standard library, first-party modules, same-folder siblings and
  relative imports excluded; common import-name/distribution mismatches such as `yaml` → `pyyaml` mapped),
  JS/TS via `require()`, `import`, `export … from` and dynamic `import()` (Node builtins, relative paths and
  path aliases excluded, scoped packages handled).
- **Install commands in documentation** — `npm install` / `npm i` / `npm add`, `npx`, and `pip install` inside
  `*.md` / `*.rst`, so the command people copy from a README is checked too.
- **GitHub Actions** — `uses: owner/repo@ref` in `.github/workflows/*.yml` is verified against
  `api.github.com`; local (`./`), `docker://`, subpath and `${{ }}` forms are skipped.
- **`--check-urls`** — optional HTTP check of links in documentation and code comments, with a HEAD→GET
  fallback, per-request timeouts, and placeholder hosts (`localhost`, `example.com`, `{owner}`) skipped.
- **Beginner-first report** — plain-language status with an emoji, `file:line`, and a `next:` sentence that can
  be pasted straight into the AI assistant that wrote the code. Highlighted first in the README with a
  no-terminal setup for GitHub.
- **`--lang en|ko`** — the whole report, including every next step, in English or Korean.
- **Formats** — `text`, `json` and `github` (workflow annotations on the changed files).
- **Options** — `--only`, `--exclude`, `--ignore`, `--strict`, `--timeout`, `--jobs`, `--quiet`, `--github-token`.
- **Configuration** — `[tool.moya]` in `pyproject.toml` for `exclude`, `ignore`, `lang`, `check_urls`, `timeout`.
- **Reusable composite action** — `uses: hodoi-ing/moya@v0.1.0` with `path`, `lang`, `check-urls`, `format`,
  `args` inputs and a `status` output.
- **Tests** — 66 `unittest` cases covering manifest parsing, Python AST extraction, JS/TS specifiers,
  documentation commands, workflow `uses:` lines, registry lookups (mocked), and the CLI in both languages.

### Fixed

- `--check-urls` no longer crashes on a URL that carries raw non-ASCII characters (a translated
  placeholder such as `https://github.com/내이름/내저장소`) or a bare `https://` written as an example:
  such strings are skipped as placeholders, and any remaining address is percent-encoded before the request.

### Notes

- Offline, timeouts, rate limits and 5xx answers are reported as skipped and never fail a run; `--strict`
  opts into failing on them.
- Zero runtime dependencies: Python 3.11+ standard library only.
