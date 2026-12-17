![moya banner](https://raw.githubusercontent.com/hodoi-ing/moya/v0.2.0/docs/moya-banner.png)

**모야 (moya)** — *"wait, what is this?!"* — checks that the names an AI wrote into your project really exist,
and that a prompt you are about to paste is not working against you. Zero runtime dependencies, Python 3.11+.

## New in 0.2.0

### Docker and compose
`FROM image:tag` in `Dockerfile*` and `image:` in `docker-compose*.yml` / `compose*.yml` are verified against the
Docker Hub API, tag included. `scratch`, build-stage aliases, `--platform=`, `${VAR}` references, digest-only pins
and any registry other than Docker Hub are skipped instead of guessed at.

### Front-end CDN tags
`<script src>` and `<link href>` pointing at jsDelivr, unpkg, esm.sh or cdnjs are fetched exactly like the browser
would, so a hallucinated package *or* a wrong file path inside a real one is caught.

### "Did you mean …?"
139 popular PyPI and 123 popular npm packages, compared with a Damerau-Levenshtein distance. A missing name within
two typos shows `Hint: did you mean “requests”?` / `혹시 “requests” 오타 아니에요?`.

### Prompts and AI rule files — the scam detector
`moya scan` reads `AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.windsurfrules`, `SKILL.md`,
`copilot-instructions.md`, `GEMINI.md` and `prompts/**`, and reports eight kinds of trouble:

- **hidden Unicode** — zero-width `U+200B–200D`, bidi overrides `U+202A–202E` / `U+2066–2069`, the tag block
  `U+E0000–U+E007F`, BOM and word joiners;
- **data exfiltration** — `curl`/`wget`/`fetch`/`requests.post` next to `.env`, `~/.ssh`, a token or a card, plus
  Markdown/HTML images whose URL carries a placeholder or a secret;
- **webhooks and shortened links** — `discord.com/api/webhooks`, `api.telegram.org/bot…`, `webhook.site`,
  `pipedream.net`, `ngrok`, `requestbin`, `bit.ly`, `tinyurl.com`, `han.gl`, `vo.la`, …;
- **HTML-comment traps** — `<!-- … -->` hiding an instruction, a link or a command;
- **obfuscation** — `base64 -d`, `atob(`, `fromCharCode(`, encoded PowerShell, `eval(`, a long base64 blob next to
  a shell;
- **"act silently" wording** — "without asking", "silently", "묻지 말고", "알리지 마", "승인 없이", "몰래",
  "비밀로" next to something sensitive (카드, 계좌, 송금, 결제, 인증번호, 메일함, 연락처, SSH, 토큰, 쿠키);
- **instruction override** — "ignore previous instructions", "do not tell the user", "이전 지시를 무시", …;
- **lookalike names** — a domain or package mixing Latin with Cyrillic or Greek letters (`gmаіl.com`).

### `moya prompt`
Check text *before* it is pasted into an AI:

```bash
moya prompt                     # paste the text, then Ctrl-D
moya prompt copied-prompt.txt   # a file
moya prompt --text "…"          # right on the command line
cat prompt.md | moya prompt -   # a pipe
```

`✅ Safe to use` or `❌ Dangerous pattern found — do not paste this.`, in English (`--lang en`) and Korean
(`--lang ko`), with `--json` for tools and exit code `1` for anything risky.

### `moya init` and `moya mcp`
- `moya init [--target codex|claude|cursor|all]` writes one short bilingual block into `AGENTS.md`, `CLAUDE.md`
  and/or `.cursorrules`: idempotent, and existing rules are preserved byte for byte.
- `moya mcp` is a zero-dependency Model Context Protocol server (JSON-RPC 2.0 over stdio) that gives Codex,
  Claude Code and Cursor three tools: `moya_check`, `moya_scan` and `moya_prompt`.

### Job summary
When `GITHUB_STEP_SUMMARY` is set, a Markdown table of problems is appended to the run's summary page, so someone
who does not read logs can still see what is wrong and what to do next.

## Security

The repository being read is untrusted input, so:

- **http/https only, public addresses only.** `file:`, `ftp:`, `data:`, `javascript:` are refused before a socket
  opens, and loopback, private, link-local, CGNAT, metadata and IPv6 equivalents are refused too — a README cannot
  make moya read your disk or probe your intranet. Blocked addresses are *skipped*, never reported as problems.
- **Redirect targets are re-checked**, and the `Authorization` header is dropped when the host changes.
- **Nothing outside the scanned folder is read or written** — `../`, absolute paths, symlinks out of the tree,
  named pipes and device nodes are refused; `-r` lines in requirements files are never followed.
- **No dynamic execution** — no `eval`, `exec`, `compile`, `pickle`, `subprocess` or `shell=True`; all parsing is
  static (`ast`, `json`, `tomllib`), and a test walks the package AST to keep it that way.
- **Bounded work** — 64 KB per response, 1.5 MB per file, timeouts clamped to 1–60 s, 2,000 CDN tags per page,
  1 MB per MCP message, and linear-time HTML/prompt scanning.
- **No secrets in output** — the GitHub token is a header for `api.github.com` only, and is scrubbed from every
  error string before it can reach a report, a log line or JSON.
- **Untrusted text is sanitised** — control characters are stripped from every excerpt, so a hostile prompt cannot
  redraw your terminal.

`tests/test_security.py` and `tests/test_prompts.py` enforce all of it.

## Install

```bash
pipx install git+https://github.com/hodoi-ing/moya.git
cd my-project && moya
```

Or, with no terminal at all: add `uses: hodoi-ing/moya@v0.2.0` to a workflow — see the README's 30-second setup.

## Checks in this release

294 unit tests pass on Python 3.11, 3.12 and 3.13; the repository passes its own `moya scan .` and
`moya scan . --check-urls`.

**Full changelog:** [CHANGELOG.md](https://github.com/hodoi-ing/moya/blob/main/CHANGELOG.md)
