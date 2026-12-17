<div align="center">

# 모야 moya

**"Wait — what is this?!"**

*The package your AI just wrote into your project. Does it actually exist?*

[![CI](https://github.com/hodoi-ing/moya/actions/workflows/ci.yml/badge.svg)](https://github.com/hodoi-ing/moya/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Dependencies](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

---

AI coding agents write confident code and quietly invent names: a npm package that was never published,
a GitHub Action that is not a repository, a link that was true in 2021. The code looks finished, the install
fails at 2 a.m., and nothing tells you *which* of the forty names is the fake one.

**moya** (Korean **모야**, *"wait, what is this?!"*) looks at every name your project depends on and answers one
question: **does this exist?** It checks four things that basic tools skip:

| Where AI invents things | What moya checks | How |
| --- | --- | --- |
| **Dependency files** | `package.json`, `requirements*.txt`, `pyproject.toml` | asks the real npm and PyPI registries |
| **The code itself** | `import x` in Python, `require('x')` / `from 'x'` in JS/TS | standard library and your own modules excluded, so only outside names are checked |
| **Install commands in docs** | `npm install <name>`, `pip install <name>`, `npx <name>` inside `*.md` | the name people copy from your README is checked too |
| **GitHub Actions** | `uses: owner/repo@v1` in `.github/workflows/*.yml` | asks GitHub whether `owner/repo` is a real repository |
| **Links** (optional) | URLs in docs and code comments (`--check-urls`) | HTTP status, with timeouts handled quietly |

No account. No API key. No paid service. No dependencies — Python 3.11 and its standard library.

---

## Start here: 30-second setup for non-developers

You do not need a terminal, and you do not need to install anything. You need a GitHub account and a
browser. This works the same whether you write code yourself or let an AI write all of it.

**1.** Open your project on GitHub, e.g. `https://github.com/your-name/your-project`.

**2.** Click **Add file** → **Create new file**.

**3.** In the file name box at the top, type exactly this (typing `/` creates the folders for you):

```text
.github/workflows/moya.yml
```

**4.** Paste this into the big text box:

```yaml
name: moya
on: [push, pull_request]
jobs:
  moya:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v4
      - uses: hodoi-ing/moya@v0.1.0
```

**5.** Click **Commit changes…**, then **Commit changes** again.

**6.** Open the **Actions** tab of your project. A run called **moya** starts within a few seconds.

**7.** Click it and read the result:

- ✅ **Safe** — every package, action and link really exists. Nothing to do.
- ❌ **Not found** — the log shows the file, the line, and a **`next:`** sentence. Copy that sentence into the AI
  that wrote the code. It is already written as an instruction the AI will understand.

That is the whole setup. From now on every push is checked automatically, and the red line lands right on the
offending file in the **Files changed** tab. See [30-second setup in Korean](README.ko.md) if you prefer 한국어.

> **Why this is safe to add:** the job only reads your repository and asks public registries about names.
> `permissions: contents: read` makes that explicit. Nothing is installed, nothing is changed, no secrets are used.

---

## If you do use a terminal

```bash
pipx install git+https://github.com/hodoi-ing/moya.git   # installs the `moya` command
cd my-project
moya                                                     # checks the folder you are in
```

`moya` with no arguments checks the current folder — that is the intended way to use it. To run it without
installing anything permanent:

```bash
uvx --from git+https://github.com/hodoi-ing/moya moya
```

The exit code is `0` when everything exists and `1` when something does not, so it also drops straight into any
CI you already have.

### Read it in Korean

```bash
moya --lang ko
```

Every finding, every heading and every "what to do next" sentence is translated. Same checks, same exit codes.

---

## What you will see

Real output from a small project where an AI invented three names and one link:

```text
moya v0.1.0 · 모야 — is everything in this repo real?
checking . · 4 files

❌ Not found — most likely invented by an AI. Do not install it.
  1) GitHub Action “octo-org/deploy-to-moon” is not a real repository, so this workflow step will fail
     where: .github/workflows/deploy.yml:8
     next: Ask your AI: "moya says octo-org/deploy-to-moon is not a real GitHub Action. Use a
           real action such as actions/checkout, or remove that step."
  2) the install command tells people to install PyPI package “super-json-utils”, which does not exist
     where: README.md:4
     next: Ask your AI: "The install command in README.md names super-json-utils, which does not
           exist. Fix the command."
  3) npm package “react-ai-widget-kit” is not on the npm registry
     where: package.json:6
     next: Ask your AI: "moya says the npm package react-ai-widget-kit does not exist. Replace
           it with a real package or delete that line."
  4) the code imports the Python module “openai_helpers_v2”, and nothing by that name can be installed from PyPI
     where: src/app.py:2
     next: Ask your AI: "moya says the module openai_helpers_v2 cannot be installed from PyPI.
           Replace it with a real library or remove that import."

👉 4 problem(s) in 4 files · 7 checks · 0.1s
Fix the lines above, then run moya again.
moya only reads files and looks names up. Nothing was installed or changed.
```

The same run with `--lang ko`:

```text
moya v0.1.0 · 모야 — 이 저장소의 이름들이 진짜인지 확인합니다
. 확인 중 · 파일 4개

❌ 찾을 수 없음 — AI가 지어낸 이름일 가능성이 큽니다. 설치하지 마세요.
  1) npm 패키지 “react-ai-widget-kit” — npm 저장소에 없습니다
     위치: package.json:6
     다음: AI에게 이렇게 말해보세요: "moya가 npm 패키지
           react-ai-widget-kit이(가) 없다고 합니다. 실제로 있는
           패키지로 바꾸거나 그 줄을 지워 주세요."

👉 문제 4건 · 파일 4개 · 검사 7건 · 0.1초
위 줄을 고친 뒤 moya를 다시 실행하세요.
moya는 파일을 읽고 이름만 조회합니다. 설치하거나 바꾼 것은 없습니다.
```

A clean project:

```text
✅ Safe — every name checked really exists.
Nothing to fix. You can relax.

✅ 12 checks · no problems · 0.4s
```

### Machine-readable output

```bash
moya --format json    # one object: summary + problems[] with path, line, message, advice
moya --format github  # ::error file=package.json,line=6::… annotations on the PR
```

---

## Options

| Option | What it does |
| --- | --- |
| `moya` / `moya scan [path]` | check a folder (default: the one you are in) |
| `--lang en\|ko` | language of the report (default `en`) |
| `--check-urls` | also test links in docs and comments (slower, off by default) |
| `--only manifests,imports,docs,workflows,urls` | check a subset |
| `--ignore NAME` | allow a name you know is fine (`name`, `npm:name`, `pypi:name`, `github:owner/repo`) |
| `--exclude PATH` | skip a file or folder, glob allowed |
| `--format text\|json\|github` | report format (default `text`), `--json` is a shortcut |
| `--strict` | also fail when a name could not be checked (offline, rate limit) |
| `--timeout SECONDS`, `--jobs N` | per-request timeout (10) and parallel checks (8) |
| `--quiet` | print only the summary line |

---

## The GitHub Action, in full

```yaml
- uses: hodoi-ing/moya@v0.1.0
  with:
    path: "."              # folder to check
    lang: "ko"             # en (default) or ko
    check-urls: "true"     # also test links (slower, off by default)
    format: "github"       # github annotations (default), text or json
    args: "--ignore some-internal-package"
```

| Input | Default | Notes |
| --- | --- | --- |
| `path` | `.` | folder to check |
| `lang` | `en` | `en` or `ko` |
| `check-urls` | `false` | `true` tests links; slower and can be noisy on rate-limited sites |
| `format` | `github` | `github` puts red lines on the files in the PR |
| `args` | | extra flags for `moya scan` |

Output `status` is `clean` or `problems`, so a later step can react to it.

---

## Configuration

Put the shared settings in `pyproject.toml` so nobody has to remember flags:

```toml
[tool.moya]
exclude = ["tests/fixtures", "examples/broken"]   # folders that are *meant* to contain fake names
ignore = ["my-private-package", "github:my-org/private-action"]
lang = "ko"                                       # default report language
check_urls = false
timeout = 10
```

`--exclude` and `--ignore` on the command line add to these.

---

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | everything that was checked exists (skipped checks do not fail a run) |
| `1` | at least one name does not exist — or, with `--strict`, could not be checked |
| `2` | moya could not run (bad folder, bad arguments) |

---

## When moya stays quiet

A false alarm is worse than a missed clue for a beginner, so moya is deliberately conservative:

- **Standard library and your own files are never reported.** `import json`, `import os`, `require('node:fs')`,
  `./utils` and your own modules are filtered out before any network call.
- **Common import-name/package-name pairs are mapped**, so `import yaml` is checked as `pyyaml` and
  `from PIL import Image` as `pillow` — not as two packages that "do not exist".
- **Offline, timeouts, rate limits and 5xx answers are "💡 could not check"**, printed in one compact list and
  never counted as a problem. Add `--strict` if you want them to fail CI anyway.
- **Placeholders are skipped**: `localhost`, `example.com`, `https://github.com/{owner}/{repo}`, `your-domain.com`.
- **Local and non-registry specifiers are skipped**: `file:`, `workspace:`, `link:`, `git+https://…`,
  `user/repo` shorthand, `docker://` actions, `./local-action`.
- **Each name is looked up once**, even when it appears in ten files.

## What it does not do yet

- It checks that a **name** exists, not that a **version** exists (`^9.9.9` of a real package still passes).
- Python import names do not always equal package names; the common cases are mapped, and `--ignore` covers the rest.
- Packages from a private registry, a monorepo `@scope/*` or a git dependency need `--ignore`.
- It needs network access to ask the registries; with no network it reports nothing and fails nothing.

---

## For AI agents: paste this into your instructions

moya is most useful when the thing writing the code knows it will be checked:

```text
Never invent a package name, GitHub Action or documentation link. When you finish a change,
run `moya` in the project root and fix every ❌ before telling me you are done. If a name
really does not exist, replace it with one that does — or remove the code that needs it.
```

---

## Development

```bash
git clone https://github.com/hodoi-ing/moya
cd moya
python -m unittest discover -s tests -v    # 64 tests, no network needed
python -m moya scan .                     # self-check
```

Layout: `moya/scanners.py` finds the names and their locations, `moya/registries.py` asks the registries,
`moya/messages.py` holds the plain-language text for each language, `moya/cli.py` ties them together and
renders the report. `tests/fixtures/` deliberately contains fake names and is excluded in `pyproject.toml`.

Pull requests are welcome — especially new hallucination patterns, new registry checks, and translations.

## License

MIT © 2026 hodori. See [LICENSE](LICENSE).

---

<details>
<summary><b>한국어 요약 (Korean summary)</b></summary>

### 모야 (moya) — "이게 뭐야?!" 라고 묻는 검사기

AI가 코드를 써 주면 그럴듯해 보이지만, 없는 패키지 이름·없는 GitHub Action·죽은 링크를 조용히 섞어 놓습니다.
moya는 프로젝트에 적힌 **모든 이름이 실제로 있는지** 네 군데에서 확인합니다.

1. **의존성 파일** — `package.json`, `requirements*.txt`, `pyproject.toml` → npm·PyPI에 실제로 있는지
2. **코드 안의 import** — 파이썬 `import`, JS `require`/`import` → 표준 라이브러리와 내 파일은 빼고 확인
3. **문서의 설치 명령** — README의 `npm install <name>`, `pip install <name>`, `npx <name>`
4. **GitHub Actions** — `uses: owner/repo@v1` → 그 저장소가 진짜 있는지
5. **링크** (선택) — `--check-urls`를 주면 문서·주석 속 링크의 응답까지 확인

### 개발자가 아니어도 30초면 됩니다

1. GitHub에서 내 저장소를 엽니다.
2. **Add file → Create new file**을 누릅니다.
3. 파일 이름에 `.github/workflows/moya.yml`을 그대로 입력합니다.
4. 아래 내용을 붙여 넣고 **Commit changes**를 누릅니다.

   ```yaml
   name: moya
   on: [push, pull_request]
   jobs:
     moya:
       runs-on: ubuntu-latest
       permissions:
         contents: read
       steps:
         - uses: actions/checkout@v4
         - uses: hodoi-ing/moya@v0.1.0
   ```

5. **Actions** 탭에서 **moya**를 엽니다. ✅면 안전, ❌면 로그에 파일·줄 번호와 함께
   **"다음:"** 문장이 나옵니다. 그 문장을 코드를 써 준 AI에게 그대로 붙여 넣으면 됩니다.

터미널이 편하다면: `moya` (설치 후 폴더에서 그냥 실행) · 한국어 보고서는 `moya --lang ko`.
자세한 한국어 안내는 [README.ko.md](README.ko.md)에 있습니다.

</details>
