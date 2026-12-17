![moya banner](https://raw.githubusercontent.com/hodoi-ing/moya/main/docs/moya-banner.png)

**모야 (moya)** — *"wait, what is this?!\"* — v0.3.1 shows its work. Same checks, same zero dependencies; what is
new is the evidence: an external audit with its commands written down, a security policy with a private
reporting channel, a browser page that the browser itself locks, and release files you can check.

## New in 0.3.1

### Bandit: 0 findings, and the three that are written down

[moya's package](https://github.com/hodoi-ing/moya/tree/main/moya) — 17 modules, 5,511 lines — was audited with
[Bandit](https://github.com/PyCQA/bandit) 1.9.4 at every severity, not just High/Medium:

```bash
python -m venv /tmp/audit && /tmp/audit/bin/pip install bandit==1.9.4
/tmp/audit/bin/bandit -r moya -ll      # No issues identified.
/tmp/audit/bin/bandit -r moya -l       # No issues identified.
```

Three results are annotated in the code, with the reason on the line above — the single `subprocess` import, the
`shell=False` argument-list call, and the `"0.0.0.0"` string that is a *placeholder host* in a skip list, never a
bind. The seven Low results in `tests/` are fake tokens placed there so that the tests can prove they never reach
a report, a log or the cache. Everything is argued in
**[docs/SECURITY_AUDIT.md](https://github.com/hodoi-ing/moya/blob/main/docs/SECURITY_AUDIT.md)**, with a
twelve-row threat model and the commands to reproduce it.

### The browser checker is locked by the browser, not only by its code

`docs/index.html` is still one static file with no backend and no DOM sink. On top of that it now carries:

```text
default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';
img-src 'self' data:; connect-src registry.npmjs.org pypi.org api.github.com;
font-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none';
worker-src 'none'; manifest-src 'none'; form-action 'none'; base-uri 'none';
require-trusted-types-for 'script'
```

No foreign script, style, font, frame or image can load; no form can post; no `<base>` can redirect; the only
hosts the page may reach are the three registries. An address pasted into `03 명령어 방화벽` that is not one of
those is not requested at all — the page says it is outside its policy and points at
`moya scan . --check-urls`. Ten tests read the delivered header back and keep the page's own allowlist in step
with it.

### `SECURITY.md`, and a release you can check

**[SECURITY.md](https://github.com/hodoi-ing/moya/blob/main/SECURITY.md)** states the supported versions, the
private reporting channel (GitHub Security Advisories; 3-day acknowledgement, 7-day first assessment, 90-day
disclosure), the scope, the eight design rules and the evidence behind each. Each release from this one carries
**`SHA256SUMS.txt`** beside the wheel and the sdist:

```bash
gh release download v0.3.1 -R hodoi-ing/moya
sha256sum -c SHA256SUMS.txt
```

### Both READMEs answer "how do you know it is safe?"

A claim/evidence table at the top of `README.md` (and in Korean in `README.ko.md`) links every promise to the
test file or record that holds it: 0 runtime dependencies, no `eval`/`exec`/`pickle`/`shell=True`, one argv-list
subprocess door, public-address-only network, the CSP, the audit, the checksums.

## Install

```bash
pipx install git+https://github.com/hodoi-ing/moya.git
cd my-project && moya
```

Or with no terminal at all: add `uses: hodoi-ing/moya@v0.3.1` to a workflow.

**Full changelog:** [CHANGELOG.md](https://github.com/hodoi-ing/moya/blob/main/CHANGELOG.md)
