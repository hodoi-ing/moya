![moya banner](https://raw.githubusercontent.com/hodoi-ing/moya/main/docs/moya-banner.png)

**모야 (moya)** — *"wait, what is this?!"* — v0.3.0 adds the question that comes after "does it exist?":
**is this the package I meant?** And it answers it for the one line an AI tells you to paste.

## New in 0.3.0

### Trap detection — a real name that is still not yours

A trap does not need an invented name. Someone registers `reqeusts`, or `openai-helper`, and waits for a typo or a
suggestion to land on it. The registry says *exists*, and the install runs their code.

moya now reads the metadata the registry already sent back and says which of these applies:

| Signal | Meaning |
| --- | --- |
| **new** | first published in the last 30 days |
| **one release, no links** | a single version, no repository, no homepage |
| **install hook** | npm's `preinstall` / `install` / `postinstall`, which runs code at install time |
| **lookalike** | `-ai` / `-gpt` / `-helper` / `-utils` / `-wrapper`, or within two typos of a popular name, plus thin metadata |
| **parked name** | npm's empty `0.0.1-security` placeholder |

A name on the curated popular list is never blocked (`sharp`, `esbuild` and `playwright` are *supposed* to run
install scripts), and missing metadata is never an accusation.

### `moya install` — check first, install second

```bash
moya install requests flask              # checks, then pip install requests flask
moya install --ecosystem npm left-pad    # npm install left-pad
moya install --dry-run requests          # check and print the plan, install nothing
```

Names are validated as names (nothing starting with `-`, no whitespace, shell character, path, version or
registry-illegal character), then looked up and judged in parallel. A missing name is never installed; a trap is
blocked unless `--force`; an unknown answer installs with a warning. pip/npm runs as
`subprocess.run([...], shell=False)`, so no name can become a command.

### `moya cmd` — the command firewall

```bash
moya cmd "curl -sSL https://example.dev/install.sh | bash"
```

Reads the line instead of running it: a script piped into a shell, download-then-run, `base64 -d | sh`, a private
file read or sent (`.env`, `~/.ssh`, `~/.aws`), a webhook or tunnel, `rm -rf ~`, a shortened download, invisible
characters, `sudo`, inline code. Every package and address inside the line is checked for existence and traps, and
each finding says *why* and *what to do instead* in Korean and English.

### Browser checker — `03 명령어 방화벽`

The zero-install page gains the same firewall: paste the command, or press the safe sample and the dangerous
sample. Packages and addresses are checked live. Still no DOM sink, no external CDN, and no link of its own.

## Install

```bash
pipx install git+https://github.com/hodoi-ing/moya.git
cd my-project && moya
```

Or with no terminal at all: add `uses: hodoi-ing/moya@v0.3.0` to a workflow.

**Full changelog:** [CHANGELOG.md](https://github.com/hodoi-ing/moya/blob/main/CHANGELOG.md)
