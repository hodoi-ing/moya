# Security policy

moya runs while it reads **somebody else's repository** — often a repository an AI just produced — and it
opens the browser page that thousands of people paste prompts into. Both of those are reasons to be held to a
higher standard than "it seems fine": this page says what moya promises, how that promise is tested, and how
to tell us if it is wrong.

- [Supported versions](#supported-versions)
- [Reporting a vulnerability](#reporting-a-vulnerability)
- [What is in scope](#what-is-in-scope)
- [Security design](#security-design)
- [How the promises are verified](#how-the-promises-are-verified)
- [Release integrity](#release-integrity)
- [한국어 요약](#한국어-요약)

## Supported versions

| Version | Supported | Notes |
| --- | --- | --- |
| `0.4.x` | ✅ | current line — fixes land here |
| `0.3.x` | ❌ | upgrade to `0.4.x`; `moya doctor` and browser tab 4 are new in `0.4.0` |
| `0.2.x` | ❌ | upgrade to `0.4.x`; the CSP and the audit record are new in `0.3.1` |
| `0.1.x` | ❌ | first release, no longer maintained |

moya has no runtime dependencies, so "upgrade" means installing a newer `moya` — nothing else moves with it.
Only the latest patch of the current line receives security fixes.

## Reporting a vulnerability

**Please do not open a public issue for a security problem.** Use GitHub's private advisory form:

> **https://github.com/hodoi-ing/moya/security/advisories/new**
> (also reachable from the repository's **Security** tab → **Report a vulnerability**)

If the form is not available (the button appears once the repository has private reporting switched on), open a
normal issue that says only *"security report — please contact me"* with no details, and the maintainer will start
a private channel from there.

Please include:

- the version (`moya --version`) and how you run moya (CLI, GitHub Action, the browser checker, MCP);
- the platform and Python version;
- a minimal reproducer — a small folder, file, prompt or command line that triggers it;
- what an attacker gains: reading a file outside the scanned folder, reaching a private address, running code,
  leaking a token, hiding a finding, making the browser page load foreign content…;
- if it is about the browser checker, the browser and version, and the console text of any policy violation.

What to expect, from one maintainer doing this in his own time:

| Step | Target |
| --- | --- |
| acknowledgement | within 3 days |
| first assessment (real / not, severity, plan) | within 7 days |
| fix in the current line | as fast as the severity deserves; a detection bypass is a bug release |
| public advisory + credit | when the fix ships, or 90 days after the report, whichever comes first |

Credit is given by name or handle unless you ask otherwise. If you plan to publish, tell us the date and we will
coordinate. Good-faith research on your own account and on the public demo page is welcome; we will not pursue
anyone who follows this policy.

## What is in scope

In scope — the code and pages this repository ships:

- `moya/` (scanners, registries, prompts, traps, command firewall, installer, MCP server, doctor, CLI);
- `docs/index.html` — the zero-install browser checker served at <https://hodoi-ing.github.io/moya/>;
- `action.yml` and the composite-action entry point;
- packaging (`pyproject.toml`) and anything that decides what a wheel built from this repository puts on a
  machine (the wheel contains `moya/*.py` and nothing else).

Out of scope — evidence that is not a vulnerability here, or not ours to fix:

- a package, image, GitHub repository or link being malicious, missing, or badly run (moya's whole job is to
  report that — tell us instead if moya **missed** it or **lied** about it);
- rate limits or outages on npm, PyPI, Docker Hub or the GitHub API — we do not control those hosts;
- reports produced only by a static scanner (Bandit, pip-audit, a linter) with no path to harm — say what an
  attacker could actually do instead;
- social engineering, a compromised laptop or account, or anything that needs the user's machine to be already
  owned;
- the GitHub-generated "Source code (zip/tar.gz)" archives: they are produced by GitHub, not signed here — see
  [Release integrity](#release-integrity) for what is checksummed.

## Security design

These are the rules the code is written to. Each one has a test, so a future change cannot quietly remove it.

1. **Zero runtime dependencies.** `dependencies = []` in `pyproject.toml`. The wheel contains `moya/*.py` and
   nothing else, and every promise below is kept with Python's standard library only (3.11+). There is no
   transitive supply chain to review, and no dependency update can change moya's behaviour. The build itself
   needs `setuptools>=68` and nothing more.
2. **No dynamic execution.** No `eval`, `exec`, `compile`, `pickle`, `marshal` or `shell=True` anywhere in the
   package. Files are parsed statically with `ast`, `json`, `tomllib` and regular expressions. Reading a
   repository never runs it.
3. **One door to starting a program.** `moya/install.py` is the only module that imports `subprocess`, and it
   starts pip or npm as an **argument list** with `shell=False` — no shell exists to interpret a name. Before
   that, every name is validated as a registry name: a leading `-` (option injection), whitespace, a shell
   character, a path separator, a version specifier, a control character or an over-long name is refused, and a
   single call may name at most 40 packages. `--dry-run` prints the exact argument list instead of running it.
4. **Untrusted network, narrowly allowed.** Only `http` and `https`; `file:`, `ftp:`, `data:`, `javascript:`
   and every other scheme is refused before a socket opens. Only public unicast addresses: loopback, RFC 1918,
   link-local (`169.254.0.0/16`, the cloud metadata range), CGNAT, unique-local IPv6 and their IPv4-mapped
   forms are refused, and a name that resolves to one is refused too. A redirect is followed only when its
   target passes the same check, and the `Authorization` header is dropped when the host changes. Credentials
   inside a URL are refused. Timeouts are clamped to 1–60 s and at most 64 KB of any response body is read.
5. **Confined to the folder that was scanned.** `../`, absolute paths and symlinks that point outside the
   project are refused; a `-r other.txt` line inside a requirements file is not followed; named pipes, sockets
   and device nodes are skipped, so a hostile repository cannot make moya hang or read the disk. Files above
   1.5 MB, more than 2,000 CDN tags in one page, and MCP messages above 1 MB are refused — every regular
   expression is written with bounded quantifiers.
6. **No secrets, and none remembered.** A GitHub token is read from the environment only, sent as a header
   only to `api.github.com`, never placed in a URL, and scrubbed from error text before it can reach a report,
   a log line or JSON output. The local cache stores existence and metadata answers with an expiry — never a
   token, never a secret — in a `0700` directory, written atomically through a `0600` temporary file.
7. **Untrusted text is never echoed raw.** Every excerpt taken from a scanned prompt or rule file has control
   and bidi characters neutralised before printing, so a hostile prompt cannot hide output or redraw a
   terminal. Findings name what was found; they never re-print a payload that would execute.
8. **The browser page is locked down, twice.** `docs/index.html` is one static file with no backend: prompts
   and commands are analysed in the tab and are never sent anywhere. It writes its findings through
   `textContent`/`createElement` only — no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` or
   `new Function` — and it loads no external script, style, font, frame or image. On top of that the page
   carries a **Content-Security-Policy** that makes the browser refuse anything the code might one day try:

   ```text
   default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';
   img-src 'self' data:; connect-src registry.npmjs.org pypi.org api.github.com;
   font-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none';
   worker-src 'none'; manifest-src 'none'; form-action 'none'; base-uri 'none';
   require-trusted-types-for 'script'
   ```

   The only reachable hosts are the three registries the package tab asks. Any other address pasted into the
   command tab is not requested at all: the page says the address is outside its policy and points at the CLI
   (`moya scan . --check-urls`). Links to npmjs.com and github.com are links a reader may open, not hosts the
   page may call. Note that `frame-ancestors` and `X-Frame-Options` are not available on GitHub Pages; the page
   has no frame-bustable state to protect, which is why it is not needed here.

## How the promises are verified

Claims are worth what their evidence is. These are the checks, and where to read the result:

| Claim | Evidence |
| --- | --- |
| the rules above hold in the code | `tests/test_security.py` — 49 tests pinning the address policy, the redirect policy, the path confinement, token scrubbing, the one-subprocess rule and the cache permissions |
| the browser page is locked | `tests/test_web.py` — 57 tests, including 10 that parse the delivered CSP: `default-src 'none'`, `connect-src` equal to the three registries, no wildcard, no external script/frame/font, forms and `<base>` closed, Trusted Types required, and the page's own allowlist in step with the header. Eleven cover tab 4 (folder picker, name-only secret handling, masking, no upload primitives, DOM-safe rendering) and eight cover the tab 1 prompt cleaner (engine, button, read-only preview, clipboard copy, KO/EN, DOM safety) |
| no known static-analysis finding | [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md) — Bandit 1.9.4, `bandit -r moya -ll`: **0 issues** (3 annotated false positives/by-design, each with its reason), Python 3.12 |
| the whole suite passes | `python -m unittest discover -s tests` — 556 tests, no network needed; CI runs it on Python 3.11, 3.12 and 3.13 |
| moya does not break its own rules | `python -m moya scan . --check-urls` in CI ("self scan"), exit code 0 |
| the released files are the tested files | `SHA256SUMS.txt` attached to every release from `v0.3.1`, see below |

Reproduce all of it in a few seconds:

```bash
git clone https://github.com/hodoi-ing/moya && cd moya
python -m unittest discover -s tests -v          # 556 tests
python -m moya scan . --check-urls               # self scan
python -m venv .venv && .venv/bin/pip install bandit
.venv/bin/bandit -r moya -ll                     # 0 issues
```

A static analyser reporting nothing is not a proof of safety, and neither is a test suite; both are evidence
that the stated rules are the implemented ones. What is *not* covered is in the audit record's "Limits"
section — no fuzzing campaign and no formal proof, and the GitHub Action and PyPI publication paths are thin by
design (they install nothing and run only moya's own code).

## Release integrity

From `v0.3.1` each release carries **`SHA256SUMS.txt`** beside the built artifacts (wheel and source
distribution). To check a download:

```bash
gh release download v0.4.1 -R hodoi-ing/moya -p 'moya_check-0.4.1*' -p SHA256SUMS.txt
sha256sum -c SHA256SUMS.txt        # or: shasum -a 256 -c SHA256SUMS.txt
```

A `FAILED` line means the file is not the one that was released — do not install it. The
"Source code (zip)" and "Source code (tar.gz)" entries GitHub adds to every release are generated by GitHub
from the tag; compare them against the tag's tree if you need to, or build from the checksummed sdist instead.

## 한국어 요약

- **지원 버전**: `0.4.x`만 지원합니다. `0.3.x` 이하는 `0.4.x`로 올려 주세요.
- **취약점 제보**: 공개 이슈 대신 GitHub 비공개 제보
  (<https://github.com/hodoi-ing/moya/security/advisories/new>)를 써 주세요. 버전·재현 방법·공격자가 얻는
  것을 적어 주시면 3일 안에 답하고 7일 안에 첫 판단을 드립니다. 고친 뒤(또는 90일 뒤) 공개하고, 원하시면
  이름을 남깁니다.
- **범위**: `moya/`, 브라우저 검사기(`docs/index.html`), `action.yml`, 패키징. npm·PyPI·Docker Hub·GitHub API의
  장애나 제한, 이미 악성인 패키지 자체는 범위 밖입니다(moya가 그걸 **놓쳤거나 거짓으로 판정**했다면 범위 안).
- **설계 원칙**: 실행 시 의존성 0개 · `eval`/`exec`/`pickle`/`shell=True` 없음 · 프로그램 실행은
  `moya install` 한 곳에서 인자 목록으로만 · 사설/루프백/메타데이터 주소 차단과 리다이렉트 재검사 · 검사한
  폴더 밖은 읽지 않음 · 토큰은 헤더로만 보내고 결과에서 지움 · 캐시에 비밀 값 없음 · 출력은 제어 문자를 지운
  뒤 · 브라우저 페이지는 DOM 싱크 0개에 CSP로 세 레지스트리 외 연결 차단.
- **검증**: `tests/test_security.py`(49개)·`test_web.py`(57개, CSP 10개·종합 검진 탭 11개·프롬프트 정화 8개 포함), 전체 556개 테스트, Bandit 0건
  ([docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)), 자체 검사(`moya scan . --check-urls`), 릴리스마다
  `SHA256SUMS.txt` 첨부(`sha256sum -c SHA256SUMS.txt`).
