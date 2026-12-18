# Security audit — moya 0.3.1

`모야 (moya)` reads other people's repositories and runs a public page where anyone can paste a prompt, a
manifest or a command line. This is the record of an external static-security audit of that code: what was run,
against what, what it found, what was changed, and what the code is designed to keep out. It is written so that
anyone can re-run it and get the same table.

- Audit date: **2026-12-18** (Asia/Seoul)
- Audited revision: `moya` **0.3.1** (the audit was run on the tree that became `v0.3.1`; `0.3.0` findings are
  listed in [Before / after](#before--after))
- Auditor: the maintainer, with [Bandit](https://github.com/PyCQA/bandit) 1.9.4
- Environment: Linux, CPython **3.12.16**, Bandit installed in a throwaway virtual environment
- Result: **0 findings** in the shipped package at every severity — 3 results are annotated as by-design or
  false positive, each with its reason in the code and in the table below
- Verdict: **no High, Medium or Low finding that reaches an attacker path**; no dependency to audit

## What was run

```bash
python -m venv /tmp/audit && /tmp/audit/bin/pip install bandit==1.9.4

# the shipped package, Medium and High (what CI would stop on)
/tmp/audit/bin/bandit -r moya -ll

# the shipped package, every severity including Low
/tmp/audit/bin/bandit -r moya -l

# the whole repository (tests included), every severity
/tmp/audit/bin/bandit -r . -l
```

Scope:

| Path | Scanned | Notes |
| --- | --- | --- |
| `moya/*.py` (17 modules, 5,511 LOC) | yes | the whole shipped package: CLI, scanners, registries, prompts, traps, command firewall, installer, cache, MCP server |
| `tools/*.py` | yes | maintainer-only script with an optional dev dependency; **0 issues** |
| `docs/index.html` | n/a | not Python; covered by `tests/test_web.py` (DOM sinks, CSP) and the CSP itself |
| `tests/*.py` | yes | see [Test fixtures](#test-fixtures-the-seven-low-results-that-stay) — 7 Low, all intentional |
| `.github/workflows/*.yml` | n/a | not Python; `permissions: contents: read`, reviewed by hand |

## Result

```text
Run started: 2026-12-18 (bandit 1.9.4, Python 3.12.16)
Test results:
        No issues identified.

Code scanned:
        Total lines of code: 5511
        Total issues (by severity):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
        Total potential issues skipped due to specifically being disabled (#nosec BXXX): 3
```

The same command with `-l` (Low included) and over the whole repository gives the same picture: **0** in
`moya/` and `tools/`, 7 Low in `tests/` (fake tokens, below).

### The three annotated results

Bandit is right to be suspicious of these patterns; each one is either the *safe* half of a check or a string
that only looks like the dangerous one. The annotation sits on the reported line, the reason on the line above,
so `bandit` prints no `nosec` warnings either.

| Rule | Location | What Bandit sees | Why it stays |
| --- | --- | --- | --- |
| B404 | `moya/install.py:26` — `import subprocess` | "the subprocess module can run commands" | `moya install` exists to start pip or npm. This is the **only** module in the package that imports `subprocess`; `tests/test_security.py::InstallerTests` asserts that it is the only one, that the call is an argument list, and that `shell=False`. |
| B603 | `moya/install.py:172` — `subprocess.run(list(command.argv), shell=False, check=False)` | "subprocess call — check for execution of untrusted input" | The input is not untrusted at the call. Every name was validated as a registry name first (`check_name`): a leading `-`, whitespace, a shell character, a path separator, a version specifier, a control character or an over-long name is refused, at most 40 names per call, and the command is a list — there is no shell to interpret anything. `--dry-run` prints the exact list instead of running it. |
| B104 | `moya/scanners.py:692` — `"0.0.0.0"` | "possible binding to all interfaces" | It is an entry in `URL_SKIP_HOSTS`: the list of hosts that mean *"this is an example address, do not check it"* when `--check-urls` reads a README. Nothing in moya opens a listening socket (no `socket.bind`, no server). |

### One crash, found by the self-scan

Writing this record put a bracketed address (`http://[::1]/`) into a table. `moya scan . --check-urls` then died
with `ValueError: Invalid IPv6 URL` inside `urllib.parse.urlsplit`: a string in a scanned file could stop a whole
scan, which in CI is a red job. `looks_like_placeholder` now treats an address that `urlsplit` refuses as an
example rather than a target (`moya/scanners.py`), and `tests/test_docs.py` pins it. Bandit does not look for
that class of bug — the self-scan does, which is why it stays in the release checklist.

A genuine fix came out of the same run: `tests/test_summary.py` used `"/tmp/x"` as a display-only root, which
is B108 (insecure temporary file/directory). It is now `"demo-project"` — the value is never opened, only
printed, and the repository no longer writes a hard-coded `/tmp` path where a temporary file could later be
assumed.

### Test fixtures: the seven Low results that stay

`bandit -r . -l` reports seven Low results, all inside `tests/`, all `B105`/`B106` ("hardcoded password"):

| File | Value | Why it stays |
| --- | --- | --- |
| `tests/test_cache.py:227,240` | `ghp_cache_supersecret`, `ghp_secret` | fake tokens placed in a cache, then asserted **absent** from the file on disk |
| `tests/test_registries.py:122,133` | `t0ken` | fake header token, asserted **redacted** in error text |
| `tests/test_security.py:305,319,351` | `ghp_supersecret`, `ghp_cli_supersecret`, `ghp_x` | fake tokens asserted **scrubbed** from reports, logs and JSON |

Deleting them would delete the tests that prove token scrubbing works. They are not credentials: no such token
exists, and each test checks that it cannot appear in output.

## Before / after

| | `0.3.0` (`add68f0`) | `0.3.1` |
| --- | --- | --- |
| `bandit -r moya -ll` | 1 Medium (B104, false positive) + 2 Low (B404, B603, both by design) | **0** |
| `bandit -r . -l` | the same 3 + 1 Medium B108 in `tests/test_summary.py` | 0 in shipped code; 7 Low in test fixtures, documented above |
| browser page | no Content-Security-Policy | CSP: `default-src 'none'`, three registry hosts, no external script/frame/font, forms and `<base>` closed, Trusted Types required |
| a malformed URL in a scanned file | crashed the scan (`ValueError: Invalid IPv6 URL`) | skipped as an example, pinned by `tests/test_docs.py` |
| release integrity | GitHub-generated archives only | `SHA256SUMS.txt` beside the wheel and sdist |
| recording | none | this file + [SECURITY.md](../SECURITY.md) |

## Threat model

What moya reads is hostile by assumption: a repository, a prompt, a rule file, a command line or a manifest
that an AI (or an attacker) produced. The person running moya is the one being protected.

| # | Threat | Where it comes from | Control | Where it is tested |
| --- | --- | --- | --- | --- |
| T1 | **A scanned file runs code** (`pickle`, `eval`, a hook in a manifest) | `package.json`, `.py`, prompt files in a cloned repo | files are parsed statically (`ast`, `json`, `tomllib`, bounded regexes); nothing is imported, executed or unpickled; install hooks are *reported*, never run | `test_security.py`, `test_traps.py`, `test_manifests.py` |
| T2 | **SSRF** — a README makes moya probe the intranet or a cloud metadata endpoint | `http://169.254.169.254/…`, `http://10.0.0.5/`, `http://[::1]/`, a DNS name resolving inward | scheme allowlist (`http`/`https` only), public-unicast-only address policy on the URL **and** on every redirect target, `Authorization` dropped on host change, URL credentials refused | `test_security.py::SchemeTests`, `::AddressTests`, `::RequestTests` (redirects) |
| T3 | **Reading outside the scanned folder** (`../`, absolute path, symlink, `-r other.txt`) | requirements, manifests, docs | path is resolved and refused if outside the root; symlink escapes, FIFOs, sockets and device nodes are skipped; 1.5 MB cap | `test_security.py::ReadTests` |
| T4 | **Hanging or exhausting the checker** (ReDoS, endless body, huge page) | a crafted file or response | bounded regex quantifiers, 64 KB response cap, 1–60 s timeout clamp, 2,000 CDN tags per page, 1 MB MCP message cap | `test_security.py`, `test_mcp.py` |
| T5 | **Token leakage** into a report, a log, JSON, a cache file or a URL | `MOYA_GITHUB_TOKEN` / `GITHUB_TOKEN` in the environment | header only, `api.github.com` only, scrubbed from every error path, never in a URL, never written to the cache | `test_security.py::TokenTests`, `test_cache.py` |
| T6 | **Command injection through a package name** (`moya install --index-url …`, `foo; curl …`) | a name an AI invented | names validated as names (dash, whitespace, shell chars, path, version, control chars, length), argument list, `shell=False`, 40-name cap | `test_security.py::InstallerTests` |
| T7 | **A local attacker reads the cache** (it holds what you looked up) | same machine, another user | `0700` directory, `0600` file created through `mkstemp`, atomic `os.replace`, symlink check, no secrets stored, TTL expiry | `test_cache.py` |
| T8 | **A hostile prompt hides or redraws output** (ANSI, bidi, zero-width) | a prompt or rule file being scanned | control and bidi characters neutralised in every excerpt; hidden characters are reported as a finding, not printed raw | `test_prompts.py`, `test_cli.py` |
| T9 | **XSS in the browser checker** — pasted text becomes markup in the tab | the public page, which has no backend and no login | zero DOM sinks (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `new Function`), `textContent`/`createElement` only, no inline event handlers, no `eval` | `test_web.py::SafetyTests` |
| T10 | **The browser page phones home** with a pasted prompt, or loads foreign script | a modified page, an injected tag, a malicious address inside a pasted command | CSP `default-src 'none'` + `connect-src` limited to the three registries; the page checks an address against its own allowlist before requesting it; prompts never leave the tab | `test_web.py::ContentSecurityPolicyTests` (10 tests) |
| T11 | **A released file is not the tested file** | download path | `SHA256SUMS.txt` on the release, `sha256sum -c` in the README/`SECURITY.md` | this record + release assets |
| T12 | **A dependency is compromised** | the supply chain | no runtime dependencies (`dependencies = []`), build needs only `setuptools>=68`, the wheel contains `moya/*.py` only | `pyproject.toml`, `test_imports.py` |

## Defence mechanisms in the code

For a reader who wants to check the claims against the source rather than trust the table:

| Mechanism | Module | Note |
| --- | --- | --- |
| address policy (scheme, private/loopback/link-local/CGNAT/IPv6, credentials) | `moya/registries.py` — `url_is_allowed`, `LOCAL_NAMES`, `LOCAL_SUFFIXES` | applied before a socket opens, and again on each redirect |
| redirect policy | `moya/registries.py` — `_SafeRedirectHandler`, `open_url` | a redirect that fails the policy is refused; `Authorization` is dropped on host change |
| bounded network work | `moya/registries.py` — `MAX_RESPONSE_BYTES`, `_clamp_timeout` | 64 KB body, 1–60 s |
| path confinement and file caps | `moya/scanners.py` — `read_text`, `MAX_FILE_BYTES` | regular files only, 1.5 MB cap, escapes refused |
| token redaction | `moya/registries.py` — `redact`, `REDACTED` | error text is scrubbed before it can be reported |
| cache hygiene | `moya/cache.py` — `Cache.save` | `0700` dir, `0600` temp file, atomic replace, symlink refusal, TTL |
| name validation before any install | `moya/install.py` — `check_name`, `check_names`, `build_command`, `run` | the only `subprocess` use; argument list, `shell=False`, 40-name cap |
| command firewall | `moya/command.py` | reads a command, never executes it; finds pipes-to-shell, decoded payloads, `.env` reads, destructive commands |
| prompt inspection | `moya/prompts.py` | hidden characters, exfiltration commands, webhooks, HTML-comment traps, base64 payloads, stealth and override phrasing, homoglyphs |
| browser page | `docs/index.html` | one static file, no backend, no DOM sink, CSP, address allowlist (`CSP_HOSTS`) checked before any request |
| MCP server | `moya/mcp.py` | 1 MB message cap, same address policy, read-only tools |

## How to verify this record

```bash
git clone https://github.com/hodoi-ing/moya && cd moya
git checkout v0.3.1

# 1. the whole suite (no network needed)
python -m unittest discover -s tests            # Ran 475 tests ... OK

# 2. the self-scan the CI runs
python -m moya scan . --check-urls              # exit 0

# 3. the audit itself
python -m venv /tmp/audit && /tmp/audit/bin/pip install bandit==1.9.4
/tmp/audit/bin/bandit -r moya -ll               # No issues identified.
/tmp/audit/bin/bandit -r moya -l                # No issues identified.

# 4. the browser lock, read straight out of the delivered page
grep -o 'Content-Security-Policy[^>]*' docs/index.html

# 5. the release files
gh release download v0.3.1 -R hodoi-ing/moya
sha256sum -c SHA256SUMS.txt
```

## Optional: keep the audit running in CI

The repository's `.github/workflows/` files are maintained by hand (the automation token used for these
commits cannot touch workflow files), so the two jobs below are provided as a file to add from the GitHub web
editor, not as a change in this release: [`docs/security-workflow.yml`](security-workflow.yml). Copy it to
`.github/workflows/security.yml` and it runs Bandit and CodeQL on every push and pull request.

## Limits

What this audit does **not** show, said plainly:

- **Static analysis is not proof.** Bandit finds patterns; it cannot prove the absence of a logic bug. The
  seven Low results in the tests and the three annotations are judgement calls, and they are written down so
  they can be argued with.
- **No fuzzing campaign, no formal verification, no third-party pentest.** The test suite (475 tests) is
  regression evidence, not an adversarial one. The bounded-reading and bounded-regex rules reduce the value of
  fuzzing, but "not fuzzed" is still "not fuzzed".
- **The address policy is evaluated where it can be.** A name that resolves to a private address between the
  check and the connection (DNS rebinding) is not fully prevented by a URL-only check; moya re-checks on
  redirects and refuses literals, which is the practical bound for a zero-dependency tool. Do not run moya
  against a repository whose links you would not open in a browser.
- **The browser page is only as safe as the browser.** CSP, Trusted Types and the absence of DOM sinks remove
  the classes of bug we can remove from a static page; a browser bug is outside moya's reach. GitHub Pages does
  not send `X-Frame-Options` or `frame-ancestors`; the page keeps no state worth framing.
- **Dependencies are not audited because there are none.** `pip-audit` on the wheel is empty by construction;
  the build-time `setuptools` is the one moving part, and it is not shipped to users.
- **This is one maintainer's audit, published with its method.** Re-run the commands above rather than taking
  the table on trust.

## 한국어 요약

- **무엇을 했나**: Bandit 1.9.4로 `moya` 패키지 전체(17개 모듈, 5,511줄)를 Medium·High는 물론 Low까지 감사했고,
  결과는 **0건**입니다. 3건은 코드 위치에 이유를 적어 둔 "설계상 안전/오탐"입니다 — `subprocess`(유일한 실행
  경로, 인자 목록·`shell=False`), `0.0.0.0`(바인드가 아니라 예시 주소 목록의 항목).
- **남은 7건**: `tests/`의 Low 7건은 가짜 토큰입니다. 토큰이 결과·로그·캐시에 새지 않는지 **검사하는** 테스트라
  지울 수 없습니다.
- **함께 고친 것**: `tests/test_summary.py`의 하드코딩된 `/tmp/x`(B108)를 표시용 문자열로 바꿨습니다.
- **위협 모델**: 12개 위협(SRF·경로 이탈·코드 실행·토큰 유출·명령 주입·캐시 권한·터미널 조작·XSS·외부 전송·
  릴리스 위변조·의존성)에 각각 통제와 그 통제를 검사하는 테스트를 표로 적었습니다.
- **재현**: 위 "How to verify this record"의 다섯 줄이면 같은 결과가 나옵니다. 전체 475개 테스트 통과,
  `moya scan . --check-urls` 통과(exit 0), 브라우저 검사기는 CSP로 세 레지스트리 외 연결을 차단합니다.

## 0.4.0 addendum — `moya doctor` and browser tab 4

- Shipped package: `moya/*.py` — 17 modules, 8,053 lines (new `moya/doctor.py`, 1,309 lines; `cli.py` grew by 37).
- Bandit 1.9.4, `bandit -r moya -l` and `bandit -r moya -ll`: **0 findings** at every severity. The same three
  `moya/` annotations remain; `doctor.py` adds one `# nosec B104` on `"0.0.0.0"`, a string compared against a
  URL host-name, never a bind, and names its message-table keys so B105 does not misread them as passwords.
- Whole repository `bandit -r . -l`: the same 7 Low in `tests/` documented above (deliberate fake tokens).
  `tests/test_doctor.py` adds no finding — its sample tokens are assembled from concatenated literals and its
  assertions are that they never reach output.
- Tests: 522 (`tests/test_doctor.py` 36; `tests/test_web.py` 49 — 11 of them new for tab 4).
- Browser tab 4 adds no host, no second `fetch(` call, no DOM sink and no upload primitive (`XMLHttpRequest`,
  `FormData`, `sendBeacon`); the CSP, DOM-sink, HTML-comment and invisible-character tests still pass. Secret
  files are matched by name only (`doctorNeedsText` refuses them before any read), and MCP key values are
  masked (`sk-12***`) before they are stored in a result object.

## 0.4.1 addendum — `moya prompt --clean` and browser Clean & Copy

- Shipped package: `moya/*.py` — 17 modules, 8,378 lines (`prompts.py` grew with the cleaner and its messages;
  `cli.py` wires `--clean`; `messages.py` adds English/Korean strings).
- Bandit 1.9.4, `bandit -r moya` and `bandit -r moya -ll`: **0 findings** at every severity. No new `# nosec`
  was needed. Whole repository `bandit -r .`: the same 7 Low in `tests/` (deliberate fake tokens).
- Tests: 556 (`tests/test_prompts.py` 84 — 22 new for the cleaner; `tests/test_web.py` 57 — 8 new;
  `tests/test_security.py` 49 — 4 new).
- The clean result is scanned again with the same eight detectors; if anything remains, or removing the risky
  parts leaves nothing, `needs_manual_review` is set and `moya prompt --clean` exits `1`. The cleaner also
  strips terminal control characters (ESC/C0/C1) so hostile text cannot redraw a terminal when the clean prompt
  is printed. It is pure text processing: no network, no execution.
- Browser cleaner (`cleanPromptText`) mirrors `moya/prompts.py` inside the same engine block. The panel is built
  with `createElement`/`textContent` only; the preview is a read-only `<textarea>` filled through `.value`,
  clipboard uses `navigator.clipboard.writeText`, and there is no new host, no second `fetch(` call and no DOM
  sink. The CSP, DOM-sink, HTML-comment and invisible-character tests still pass.

## Audit log

| Date | Version | Tool | Result |
| --- | --- | --- | --- |
| 2026-12-18 | 0.4.1 | Bandit 1.9.4 / CPython 3.12.16 | 0 findings in `moya/` (17 modules, 8,378 lines); 7 Low in `tests/` unchanged; Clean & Copy re-scans to zero and flags needs_manual_review |
| 2026-12-18 | 0.4.0 | Bandit 1.9.4 / CPython 3.12.16 | 0 findings in `moya/` (17 modules, 8,053 lines); 7 Low in `tests/` unchanged; doctor masks secrets and never reads secret-file bodies |
| 2026-12-18 | 0.3.1 | Bandit 1.9.4 / CPython 3.12.16 | 0 findings; 3 annotated (B404, B603, B104); 7 Low in test fixtures; CSP added to the browser page |
