# Changelog

## 0.4.1 — 2026-12-18

The Clean & Copy release. When a prompt someone shared is mostly useful and partly bait, moya can now take out
only the polluted part and hand back a clean prompt — after scanning the result again. Still zero dependencies,
still read-only.

### Added

- **`moya prompt --clean [--json] [--lang ko|en]`** — removes the risky parts of a pasted prompt and prints the
  clean prompt you can paste instead (file, `--text` or stdin with `-`, like the plain check). The cleaner runs
  in five steps:
  1. delete invisible characters — zero-width, bidi controls, Unicode tag characters, variation selectors,
     soft hyphen and terminal control codes;
  2. correct lookalike letters in mixed-alphabet names to plain ASCII (`pаypal.com` → `paypal.com`, including
     fullwidth names); ordinary Russian or Greek prose is left untouched;
  3. remove HTML comment blocks whose hidden text is a scam instruction or a link (benign comments stay);
  4. remove every line the existing detectors still flag — data exfiltration, webhooks, shortened links,
     obfuscation, "act silently" wording, instruction override — repeating until the text is stable, then
     collapse repeated blank lines;
  5. scan the result again with the same eight detectors.
  When nothing risky is left the report says `Re-checked the clean prompt: 0 risks remain.`, shows the clean
  prompt between two lines, and exits `0`. If removing the risky parts leaves nothing (the whole prompt was a
  scam), or anything suspicious still remains after re-checking, the result sets `needs_manual_review` with a
  **Needs manual review** warning and exits `1`. `--json` adds a `clean` object (`text`, `changed`,
  `needs_manual_review`, `review_reason`, `removed.{hidden,homoglyphs,comments,lines,kinds}`, `remaining_risks`)
  and reports `status` as `clean` or `review`.
- **Browser checker tab 1 — Clean & Copy** — after any finding, **🧼 오염 부분 빼고 깨끗한 프롬프트 만들기 /
  Strip the dirty parts and build a clean prompt** opens a clean-prompt panel: a summary of what was removed
  (invisible characters, corrected lookalike letters, HTML comments, risky lines), a read-only `<textarea>`
  preview filled with `.value`, a **📋 깨끗한 프롬프트 복사 / Copy clean prompt** button using
  `navigator.clipboard.writeText` with a copied/failed notice, and the re-check badge — green at 0 remaining
  risks, a yellow manual-review banner when the result is empty or something still looks wrong. The browser
  engine (`cleanPromptText`, `CONFUSABLES`, the same re-scan) mirrors `moya/prompts.py`, in Korean and English.
- **`docs/RELEASE-v0.4.1.md`** — the release body.

### Changed

- `moya --version`, both READMEs and the reports are at `0.4.1`; README examples point at `hodoi-ing/moya@v0.4.1`.
  Both READMEs document `moya prompt --clean` and the browser Clean & Copy button.
- `moya/prompts.py` gained `CleanResult`, `clean_prompt_text`, `render_clean`, `clean_payload` and the small
  cleaning helpers; `moya/cli.py` wires `--clean` into `moya prompt`; new messages in English and Korean.
- `SECURITY.md` and `docs/SECURITY_AUDIT.md` carry the 0.4.1 counts and audit-log row.

### Tests

- The suite grew from 522 to 556 tests (+34). `tests/test_prompts.py` adds 22 tests for the cleaner: each step,
  multiline HTML comment removal, blank-line collapsing, re-scan to zero, empty/all-scam results, residual-risk
  manual review, idempotency, and the CLI `--clean` text/Korean/JSON outputs and exit codes.
  `tests/test_web.py` adds 8 tests for the browser cleaner: engine functions and exports, confusable parity,
  remove-then-recheck logic, the button and panel wiring, the read-only textarea filled with `.value` (no DOM
  sink), the clipboard copy button, KO/EN messages and CSS. `tests/test_security.py` adds 4 tests: clean results
  re-scan to zero, a fully malicious prompt comes back empty with manual review, multiline comments are removed
  whole, and terminal escape sequences cannot survive into output.
- Bandit 1.9.4 over `moya/` at every severity: **0 findings** (17 modules, 8,378 lines). The 7 Low results in
  `tests/` are unchanged. `moya scan . --check-urls` passes (exit 0).

## 0.4.0 — 2026-12-18

The checkup release. One command looks at the whole project the way a health check does — four exams, one score,
and a prescription for every problem — and the zero-install browser checker gets the same checkup as its fourth
tab. Still zero dependencies, still read-only.

### Added

- **`moya doctor [path] [--json] [--lang ko|en] [--offline]`** — a whole-project health check in one pass.
  Four exams run, each read-only and confined to the folder:
  1. **AI rule and prompt files** — `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, `.windsurfrules`, `.clinerules`,
     `.github/copilot-instructions.md`, `prompts/` and the other files an agent reads as instructions, through
     the same detectors behind `moya prompt`.
  2. **MCP config files** — `.mcp.json`, `mcp.json`, `.cursor/mcp.json`, `claude_desktop_config.json` and
     friends: unencrypted remote `http` addresses, risky shell patterns (`curl … | sh`, `bash -c`,
     `powershell -c`, `cmd /c`, `base64 | sh`, `eval/exec`), and hardcoded API keys/tokens
     (`sk-…`, `sk-ant-…`, `ghp_…`, `github_pat_…`, `AIza…`, `xoxb-…`, `AKIA…`, `npm_…`, `glpat-…`, `hf_…`
     and `api_key`/`token`/`password` assignments). **A secret value never appears raw in text or JSON** —
     every match is masked as `sk-12***` at the moment it is recorded, and every emitted string is redacted
     again before output.
  3. **Packages, manifests and trap packages** — the existing scanners feed every name from `package.json`,
     `requirements*.txt`, imports, docs, workflows, Docker files and CDN tags. Online (default) unique names
     are looked up in parallel through the local TTL cache and judged with the `traps` metadata; `--offline`
     makes no network call and runs only manifest structure, typo hints and lookalike-pattern checks.
  4. **Secret files and `.gitignore`** — `.env`, `.env.local`, `.env.production`, `*.pem`, `id_rsa`,
     `credentials.json` and similar are found by name; `.gitignore` (root and nested, last-match-wins with
     `!` negation and directory patterns) is checked for coverage, and every uncovered file gets the exact
     one-line prescription such as `echo '.env' >> .gitignore`.
  The report gives a health score (0–100), a grade (`HEALTHY` / `WARN` / `CRITICAL`), `[PASS]` / `[WARN]` /
  `[FAIL]` for each exam and a plain-language prescription per issue, in Korean (default) or English.
  Exit code `0` for `HEALTHY`, `1` for `WARN`/`CRITICAL`, `2` for a missing folder. Symlinks out of the folder
  and special files are refused by the existing confined reader; nothing is written.
- **Browser checker tab 4 — `04 종합 검진 (Project checkup)`** — the same four exams in `docs/index.html`,
  in Korean and English, with no external library and no change to the Content-Security-Policy. A folder is
  chosen with `<input type="file" webkitdirectory multiple>` or dropped on the drop zone; the folder is read
  inside the tab and never uploaded. `node_modules/`, `.git/`, `.venv/` and the other heavy directories are
  skipped during collection and traversal. Secret files are matched by **name only** — their content is
  never read or stored. MCP secrets are masked with the same `sk-12***` rule before they reach the DOM.
  An optional checkbox asks npm/PyPI about package names through the existing name-only checker; a built-in
  sample folder demonstrates all four exams.
- **`docs/RELEASE-v0.4.0.md`** — the release body.

### Changed

- `moya --version`, the reports, the action examples and both READMEs are at `0.4.0`; the README example
  workflows point at `hodoi-ing/moya@v0.4.0`. Both READMEs document `moya doctor` and the browser checkup tab.
- `SECURITY.md` lists `0.4.x` as the current supported line.
- `docs/SECURITY_AUDIT.md` gains a 0.4.0 addendum and audit-log row for the new module and tests.

### Tests

- The suite grew from 475 to 522 tests (+47). `tests/test_doctor.py` covers the four axes, both languages,
  the score/grade/exit codes, every masking shape, generic credential assignments, placeholder values,
  offline no-network behaviour, online trap metadata, dedupe, gitignore patterns/negation/nesting and
  symlink/read-only safety. `tests/test_web.py` adds eleven tests for tab 4: tab wiring, the folder picker,
  engine functions, skipped directories, name-only secret handling, no upload primitives, masking, KO/EN
  strings, registry reuse and DOM-safe rendering.
- Bandit 1.9.4 over `moya/` at every severity: **0 findings** (18 modules). The seven Low results in `tests/`
  remain the documented fake tokens that prove scrubbing works; no new test finding was added.
- `moya scan . --check-urls` passes on the repository.

## 0.3.1 — 2026-12-18

The release that shows its work. Same code paths, same zero dependencies — plus an external audit with its
commands written down, a browser page the browser itself locks, and release files you can check.

### Added

- **`SECURITY.md`** — supported versions, the private reporting channel
  (GitHub Security Advisories, 3-day acknowledgement, 7-day first assessment, 90-day disclosure), what is in and
  out of scope, the eight design rules the code is written to (zero dependencies, no dynamic execution, one
  argv-list subprocess door, public-address-only network with redirect re-checks, folder confinement, no
  secrets in output or cache, neutralised untrusted text, the locked-down browser page), and the evidence for
  each claim. A Korean summary sits at the end.
- **`docs/SECURITY_AUDIT.md`** — the audit record: Bandit 1.9.4 over `moya/` (17 modules, 5,511 LOC) at every
  severity with **0 findings**, the three annotated results argued individually (B404, B603, B104), the seven
  Low results in `tests/` explained as deliberate fake tokens, a twelve-row threat model (threat → control →
  the test that pins it), the reproduction commands, and a plain "Limits" section (no fuzzing, no formal
  verification, URL-level SSRF checks).
- **Content-Security-Policy on the browser checker** — `default-src 'none'; script-src 'unsafe-inline';
  style-src 'unsafe-inline'; img-src 'self' data:; connect-src registry.npmjs.org pypi.org api.github.com;
  font-src/media-src/object-src/frame-src/worker-src/manifest-src 'none'; form-action 'none'; base-uri 'none';
  require-trusted-types-for 'script'`. The page can load no foreign script, frame or font and can reach no host
  but the three registries. An address pasted into the command tab outside those three is no longer requested:
  the page says it is outside its policy and points at `moya scan . --check-urls`. Ten tests in
  `tests/test_web.py` parse the delivered header (`connect-src` set, no wildcard, no bare scheme, no
  `unsafe-eval`, forms and `<base>` closed, Trusted Types required) and keep the page's own `CSP_HOSTS`
  allowlist in step with it, so the page and the policy cannot drift apart.
- **`SHA256SUMS.txt` on the release** — the wheel and the source distribution are checksummed (and the sdist is
  the tree that was tested); `sha256sum -c SHA256SUMS.txt` is documented in `SECURITY.md`.
- **`docs/security-workflow.yml`** — an optional, ready-to-paste workflow for Bandit and CodeQL, kept in `docs/`
  because the automation token that maintains this repository cannot write to `.github/workflows/`.
- **"How moya proves it is safe"** — a claim/evidence table at the top of `README.md`, and the same table in
  Korean at the top of `README.ko.md`, plus `bandit` and `SECURITY.md` badges.

### Changed

- `moya/install.py` and `moya/scanners.py` carry three `# nosec` annotations where Bandit's pattern matches the
  safe half of a check (the single `subprocess` import, the `shell=False` argv call, and the placeholder host
  string `"0.0.0.0"`). Each reason is written above the line; no behaviour changed.
- `tests/test_summary.py` uses a display-only root (`"demo-project"`) instead of a hard-coded `/tmp/x`, which
  removes Bandit's B108 (insecure temporary directory) from the repository.
- `moya --version`, the reports, the action examples and both READMEs are at `0.3.1`, and the README examples
  now point at `hodoi-ing/moya@v0.3.1`.
### Fixed

- A bracketed address that is not valid IPv6 (`http://[::1]/`, or a half-written one) in a scanned README stopped
  the whole scan with `ValueError: Invalid IPv6 URL` from `urllib.parse.urlsplit`. `looks_like_placeholder` now
  treats such a string as an example and skips it, so one odd line in a document cannot fail a CI job. Found by
  this repository's own self-scan while the audit record was being written; pinned by `tests/test_docs.py`.

- The test suite grew from 464 to 475 tests (ten of them about the CSP, one for the malformed-URL crash below).

## 0.3.0 — 2026-12-18

The release where "does this exist?" gets a second question: *is this the one I meant?* Still zero dependencies,
still nothing installed unless you ask for it.

### Added

- **Trap detection (slopsquatting)** — a package can exist and still be a trap: registered last week, one release
  with no repository or homepage, an npm `preinstall`/`install`/`postinstall` hook, a `-ai`/`-gpt`/`-helper`/
  `-utils`/`-wrapper` copy of a popular name or one within two typos of it, or npm's empty `0.0.1-security`
  parking spot. The signals are judged from the metadata the registry already sent back (no extra request):
  `moya/traps.py` turns it into `safe` / `suspect` with the concrete reasons ("first published 5 days ago ·
  runs a postinstall script · no repository"). A name on the curated popular list is never blocked — `sharp`,
  `esbuild` and `playwright` are supposed to run install scripts — and missing metadata never becomes an
  accusation. Shown in `moya install`, `moya cmd`, `--json`, and as a "looks like a trap" warning in the browser
  checker's package tab.
- **`moya install <packages…> [--ecosystem pypi|npm] [--force] [--dry-run] [--lang]`** — checks first, installs
  second, never both at once. Every name is validated as a name (nothing starting with `-`, no whitespace, shell
  character, path separator, version specifier or character a registry forbids), then looked up and judged in
  parallel. A name that does not exist is never installed; a trap is blocked unless `--force` says otherwise
  (and then it says what it is doing); an unknown answer installs with a warning. pip or npm is started as
  `subprocess.run([...], shell=False)` — an argument list, so no name can become a command. `--dry-run` prints
  the exact command instead. The ecosystem is guessed from the folder when `--ecosystem` is omitted.
- **`moya cmd "<command>"` — the command firewall** — reads a one-line command from an AI before it runs, and
  never executes it. Detect: a script piped into a shell (`curl … | bash`, `wget -O - … | sh`,
  `sh -c "$(curl …)"`, `bash <(curl …)`), download-then-run, decoded-then-executed (`base64 -d | sh`), a private
  file read or sent (`.env`, `~/.ssh`, `id_rsa`, `~/.aws`, keychain), a drop-off address (webhooks, tunnels,
  `transfer.sh`), a destructive command (`rm -rf ~`, `dd of=/dev/sda`, fork bomb), a shortened download, invisible
  characters in the line, `sudo`, and inline code. Every package (`pip install`, `npm i`, `npx -y`, `uvx`,
  `uv tool run`) and every address in the line is checked in parallel for existence and traps. Each finding
  carries "why it is dangerous" and "how to check it safely" in Korean and English; `--json` carries the codes.
  Exit code `1` when something is dangerous, or a name inside is missing or suspect.
- **Browser checker, tab 3 (`03 명령어 방화벽`)** — the same firewall in the zero-install page: a command box, a
  safe sample and a dangerous sample, the findings with advice, and every package/address inside checked against
  the registries. Still no DOM sink, no external CDN, no link of its own, and `moya scan .` passes on the page.
- **Cache schema 2** — a cache entry may now carry the short trap-metadata block (age, release count, links,
  install hooks). A version-1 cache file is ignored rather than half-read; the next run repopulates it. Every
  field is validated on load, and one bad field drops the metadata, not the answer.

### Changed

- The registry client gained `npm_meta()` / `pypi_meta()`: one request that answers "does it exist" and "what does
  its metadata say", with a smaller fallback for a document too large to read (a popular npm packument), so a big
  package never costs a second full download.
- `moya --version`, the reports, the action example and both READMEs are at `0.3.0`.
- `tests/test_security.py` now names the one module allowed to start a program (`install.py`) and asserts it uses
  an argument list with `shell=False`.

### Tests

- 459 unit tests (up from 338). New: every trap signal and its popular-list exception, cache round-trip and
  refusal of bad metadata, name-injection refusals, `moya install` blocking/`--force`/`--dry-run`/runner injection,
  the command firewall's patterns, extraction and severity, and the browser page's tab 3, both languages, and
  engine parity with the CLI.

## 0.2.1 — 2026-12-18

Speed release: the same checks, still zero dependencies, far faster on every run after the first.

### Speed

- **Parallel lookups with bounded threads** — npm, PyPI, GitHub Actions, Docker Hub and URL checks already ran on a
  thread pool; the worker count is now clamped to 1–64 whatever `--jobs` or the config says, and every result is
  collected thread-safely before the report is built.
- **De-duplication before any request** — duplicate targets are merged by a normalised identity (ecosystem, lowercase
  name for registries/GitHub/Docker, exact address for URLs, plus tag). The same package in three files is asked
  about once. Output stays deterministic: findings are sorted by file, line and name afterwards.
- **Local TTL cache** — `~/.cache/moya/cache.json` (`$XDG_CACHE_HOME` and `$MOYA_CACHE_FILE` respected) remembers
  found/missing answers for one hour so a repeated scan finishes in a fraction of a second. Unknowns (offline,
  timeout, rate limit) are never cached. The file is written atomically (`0600`, folder `0700`), symlinked cache
  files or folders are refused, corrupt JSON falls back to an empty cache, entries are bounded (5,000), and no
  token is ever stored.
- **`--no-cache`** — bypass the cache entirely (neither read nor write); also `$MOYA_NO_CACHE=1`.
- **`--clear-cache`** — delete the cache file before scanning.
- **Speed feedback** — the summary line shows elapsed time to two decimals when quick, plus the cache-hit count
  (`· 12 from cache` / `· 캐시 적중 12건`). `--json` adds `summary.elapsed_ms` and `summary.cache_hits`.
- **Browser checker (`docs/index.html`) tab 2** — up to 8 requests in flight (was one at a time), duplicate
  targets removed, and a page-session `Map` cache (results, HTTP responses and in-flight requests) so checking the
  same list again answers immediately. Elapsed time and cache hits are shown in Korean and English. Network errors
  are never cached.

### Tests

- 338 unit tests (up from 308): TTL expiry, corrupt JSON, symlink and path-escape refusals, no-secret cache file,
  parallel timing, de-duplication, deterministic order, `--no-cache` / `--clear-cache`, and the web checker's
  concurrency pool and session cache.

## 0.2.0 — 2026-12-17

Bigger than 0.1.0 in everything except dependencies: still zero.

### Added

- **Dockerfile and compose checker** — `FROM image:tag` in `Dockerfile*` and `image:` in
  `docker-compose*.yml` / `compose*.yml` are verified against the Docker Hub API, including the tag when one is
  pinned. `scratch`, build-stage aliases, `--platform=` flags, `${VAR}` references, digests and non-Docker-Hub
  registries (`ghcr.io`, `quay.io`, private) are skipped rather than guessed at. A real image with a wrong tag says
  so ("has the image, but not the tag").
- **Front-end CDN checker** — `<script src>` and `<link href>` pointing at jsDelivr, unpkg, esm.sh or cdnjs in
  `*.html` / `*.htm` are fetched exactly as the browser would, so a hallucinated package *or* a wrong file path
  inside a real package is caught. `<link rel>` is respected, protocol-relative URLs are understood.
- **"Did you mean …?" hints** — a curated list of 139 popular PyPI and 123 popular npm packages, compared with a
  Damerau-Levenshtein (optimal string alignment) distance. A missing name within two typos shows
  `Hint: did you mean “requests”?` / `혹시 “requests” 오타 아니에요?`, in the text report, the GitHub annotations,
  the job summary and the JSON payload (`hint`, `suggestion`). Only ever shown for a name that is confirmed
  missing, never for one that exists.
- **`moya init [--target codex|claude|cursor|all]`** — writes one short bilingual block between
  `<!-- moya:begin -->` and `<!-- moya:end -->` into `AGENTS.md`, `CLAUDE.md` and/or `.cursorrules`, so the agent
  knows to run `moya check` before installing. Idempotent, and existing content is preserved byte for byte.
- **`moya mcp`** — a zero-dependency Model Context Protocol server (JSON-RPC 2.0 over stdio) exposing
  `moya_check` and `moya_scan` to Codex, Claude Code and Cursor, with `initialize`, `tools/list`, `tools/call`,
  `ping`, notifications, batches and proper JSON-RPC error codes.
- **`moya check`** — the same command as `moya scan`, under the name AI instructions point at.
- **Prompt injection and data-exfiltration detection** — `moya scan` now reads the files an AI agent treats as
  instructions (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.windsurfrules`, `SKILL.md`,
  `copilot-instructions.md`, `GEMINI.md`, `.clinerules`, and anything under `prompts/`), and reports eight kinds
  of risk: hidden Unicode (zero-width, bidi overrides, the `U+E0000–E007F` tag block, BOM), data-exfiltration
  commands next to sensitive paths, exfiltration webhooks (`discord.com/api/webhooks`, `api.telegram.org/bot`,
  `webhook.site`, `pipedream.net`, `ngrok`, `requestbin`) and URL shorteners (`bit.ly`, `tinyurl.com`, `han.gl`,
  `vo.la`, …), instructions hidden in HTML comments, base64/`atob`/`fromCharCode`/encoded-PowerShell
  obfuscation, "act without telling the user" phrasing next to a sensitive target (EN and KO), instruction
  overrides (`ignore previous instructions`, `이전 지시를 무시`, …) and mixed-script lookalike domains and names.
- **`moya prompt [file | --text "…" | -]`** — checks a copied prompt *before* it is pasted into an assistant, with
  `✅ Safe to use` / `❌ Dangerous pattern found — do not paste this.` in English and Korean, `--json` for tools,
  and exit code `1` for anything risky.
- **`moya_prompt` MCP tool** — the same check available to Codex, Claude Code and Cursor.
- **GitHub Actions job summary** — when `GITHUB_STEP_SUMMARY` is set (the runner always sets it), a Markdown table
  of problems is appended to the run's summary page, so a non-developer can read the result without the log. The
  composite action no longer needs its own summary step.
- **`docker`, `cdn` and `prompts` scan kinds**, on by default; `--only` accepts all three. `--ignore` understands
  `docker:image`.
- **A promotional banner** in `docs/moya-banner.png`, embedded at the top of both READMEs.
- **Security hardening** (see below) with a dedicated test suite.

### Security

- **SSRF protection** — only `http` and `https` are ever requested; `file:`, `ftp:`, `data:`, `javascript:` and
  every other scheme are refused before a socket is opened. Host names are resolved and refused when any answer is
  loopback, private, link-local, CGNAT, multicast, reserved or unspecified (`127/8`, `10/8`, `172.16/12`,
  `192.168/16`, `169.254/16` cloud metadata, `::1`, `fc00::/7`, `::ffff:127.0.0.1`), together with `localhost`,
  `*.local`, `*.internal`, `*.home.arpa`, `*.test`, `*.invalid`. A blocked address is reported as *skipped*, never
  as a problem.
- **Redirect targets are re-checked** with the same policy, and the `Authorization` header is dropped when the host
  changes, so a token cannot be forwarded elsewhere.
- **Path traversal** — `read_text` refuses any path that resolves outside the scanned root (including symlinks),
  skips non-regular files (named pipes, device nodes) and files above 1.5 MB; `iter_files` does not follow
  symlinked directories. `moya init` refuses to write through a symlink or a folder that leads outside the project,
  and only ever touches the three known file names. `-r`/`--requirement` lines in requirements files are never
  followed.
- **No dynamic execution anywhere** — no `eval`, `exec`, `compile`, `pickle`, `marshal`, `subprocess` or
  `shell=True`; all parsing is static (`ast`, `json`, `tomllib`). A test walks the package AST to keep it that way.
- **Bounded work** — at most 64 KB of a response body is read, timeouts are clamped to 1–60 seconds, HTML is scanned
  with bounded quantifiers (no catastrophic backtracking), at most 2,000 CDN tags per page, package names longer
  than 64 characters skip the distance matrix, and `moya mcp` refuses a JSON-RPC message larger than 1 MB.
- **Untrusted prompt text is sanitised before printing** — control characters are stripped from every excerpt, so
  a hostile prompt cannot redraw a terminal or hide output.
- **Secret hygiene** — the GitHub token travels in a header, only to `api.github.com`, and is scrubbed (`***`) from
  every error string before it can reach a report, a log line or JSON. Tokens are never put in a URL, and URLs
  carrying embedded credentials are refused.
- **Tests** — `tests/test_security.py` covers SSRF blocking, redirect handling, path traversal, resource limits,
  ReDoS-shaped inputs, token non-leakage and the absence of dynamic execution; `tests/test_prompts.py` covers the
  hidden-Unicode, exfiltration, webhook, HTML-comment, obfuscation, stealth, override and homoglyph detectors.

### Changed

- `--timeout` is clamped to 1–60 seconds; `--jobs` and `--strict` now also fall back to `[tool.moya]` (`jobs`,
  `strict`) instead of only the built-in defaults.
- The JSON report gained `tag`, `hint` and `suggestion` per problem, and `http_status` keeps the raw status.
- `moya --help` and the package description mention Docker, CDN scripts and the MCP server.

### Fixed

- A Docker tag that does not exist is no longer reported as a missing image.
- Reading a file in a scanned repository can no longer hang on a named pipe or follow a symlink out of the project.

### Notes

- Still zero runtime dependencies: Python 3.11+ standard library only.
- Offline, timeouts, rate limits, blocked addresses and 5xx answers are reported as skipped and never fail a run;
  `--strict` opts into failing on them.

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
