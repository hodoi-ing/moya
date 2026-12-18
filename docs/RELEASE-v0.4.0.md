![moya banner](https://raw.githubusercontent.com/hodoi-ing/moya/main/docs/moya-banner.png)

**모야 (moya)** — *"wait, what is this?!"* — v0.4.0 is the checkup release. One command looks at the whole
project the way a health check does, and the zero-install browser checker gets the same checkup as its fourth
tab. Same zero dependencies, same read-only promise.

## New in 0.4.0

### `moya doctor` — four exams, one health score

```bash
moya doctor                # Korean report by default
moya doctor . --lang en
moya doctor . --json       # one object: score, grade, axes[], issues[]
moya doctor . --offline    # no network: structure, typo and lookalike checks only
```

| Exam | What it looks for |
| --- | --- |
| ① AI rule and prompt files | `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, `.windsurfrules`, `.clinerules`, `.github/copilot-instructions.md`, `prompts/` — the same detectors as `moya prompt` |
| ② MCP config files | `.mcp.json`, `mcp.json`, `.cursor/mcp.json`, `claude_desktop_config.json` — unencrypted `http` servers, `curl … \| sh` / `bash -c` commands, hardcoded API keys and tokens |
| ③ Packages and manifests | `package.json`, `requirements*.txt` — online: every unique name looked up in parallel through the local cache and judged by `traps`; `--offline`: manifest structure, typo hints, lookalike patterns |
| ④ Secret files and `.gitignore` | `.env`, `.env.local`, `.env.production`, `*.pem`, `id_rsa`, `credentials.json` … not covered by `.gitignore`, each with the exact one-line prescription |

The report ends in a score (0–100) and a grade — `HEALTHY`, `WARN` or `CRITICAL` — with `[PASS]` / `[WARN]` /
`[FAIL]` for each exam and one plain-language prescription per issue:

```text
moya v0.4.0 · 🩺 moya doctor — whole-project health check
checking . · 12 files · online — registry checks use the local cache

Health score 75/100 · grade CRITICAL
CRITICAL — fix the FAIL items before you push.

[FAIL] ② MCP config files · 0/25
   ❌ MCP config has what looks like a hardcoded secret (OpenAI-style key sk-12***) — anyone who sees this file gets the key
      where: .mcp.json:4
      next: Delete the key and read it from an environment variable such as ${API_KEY}; if the file was ever pushed, revoke and re-issue the key.
```

**Secrets are never printed raw.** A detected key or token is masked at the moment it is recorded — `sk-12***`,
`ghp_a***`, `AIzaS***` — and every message, detail and JSON string is redacted again before output. Generic
assignments such as `"API_KEY": "…"` are caught too, while placeholders (`${API_KEY}`, `your-token-here`,
`changeme`) are left alone.

**Secret files are matched by name only.** `.gitignore` is checked with git's last-match-wins rules (root and
nested `.gitignore`, `!` negation, directory patterns), and the prescription is a line you can paste:

```bash
echo '.env' >> .gitignore
```

Exit code `0` for `HEALTHY`, `1` for `WARN` or `CRITICAL`, `2` when the folder does not exist. Doctor only reads
files; symlinks out of the folder and special files are refused by the existing confined reader, and nothing is
written.

### Browser checker tab 4 — `04 종합 검진 (Project checkup)`

The zero-install page at <https://hodoi-ing.github.io/moya/> now has a fourth tab that runs the same four exams
inside the tab, in Korean and English:

- pick a folder with `<input type="file" webkitdirectory multiple>` or drop a folder / several files on the
  drop zone; nothing is uploaded — no `XMLHttpRequest`, no `FormData`, no `sendBeacon`, and still the same single
  registry `fetch` wrapper;
- `node_modules/`, `.git/`, `.venv/` and the other heavy directories are skipped while collecting and walking
  files, so a large project still finishes quickly;
- secret files are matched by file name only — the content of a secret file is never read into memory;
- MCP key values are masked with the same `sk-12***` rule before they reach the page;
- an optional checkbox asks npm / PyPI about package names through the existing name-only checker, and a
  built-in sample folder shows all four exams at once;
- the Content-Security-Policy is unchanged: three registry hosts, no external script, no wildcard.

### Verification

- **522 unit tests** pass (`python -m unittest discover -s tests`), up from 475:
  `tests/test_doctor.py` adds 36 tests for the four axes, KO/EN, scoring, masking, offline no-network,
  online trap metadata, dedupe, gitignore rules and symlink/read-only safety; `tests/test_web.py` adds 11 tests
  for tab 4 (wiring, picker attributes, skipped directories, name-only secret handling, no upload primitives,
  masking, both languages, registry reuse, DOM-safe rendering, plus the existing CSP and DOM-sink checks).
- **Bandit 1.9.4** over `moya/` at every severity: **0 findings** (17 modules, 8,053 lines). The 7 Low findings in
  `tests/` are still only the documented fake tokens that prove scrubbing works.
- `moya scan . --check-urls` passes on this repository (exit 0).

## Install

```bash
pipx install git+https://github.com/hodoi-ing/moya.git
cd my-project && moya doctor
```

Or with no terminal at all: open the [browser checker](https://hodoi-ing.github.io/moya/) and choose **04**.

**Full changelog:** [CHANGELOG.md](https://github.com/hodoi-ing/moya/blob/main/CHANGELOG.md)
