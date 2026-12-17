# Contributing to moya

Thanks for looking. moya is small on purpose: one job, no dependencies, and a report a beginner can act on.
Please keep it that way.

## Run it

```bash
git clone https://github.com/hodoi-ing/moya
cd moya
python -m unittest discover -s tests -v    # no network needed
python -m moya scan .                      # the repo passes its own check
python -m moya scan . --check-urls         # the same, links included
```

## House rules

- **No runtime dependencies.** Python 3.11+ standard library only (`argparse`, `ast`, `json`, `re`, `sys`,
  `tomllib`, `urllib.request`, `concurrent.futures`, `subprocess` in `install.py` only). The test suite uses
  `unittest` and `unittest.mock`.
- **Never turn an unknown into a failure.** Offline, timeouts, rate limits, blocked addresses and 5xx answers become
  "💡 could not check". `--strict` is the only way to make them fail.
- **Every finding needs a next step.** If you add a finding kind, add its message *and* its `next:` advice in
  both `en` and `ko` in `moya/messages.py`, and a test for it.
- **False positives are bugs.** Standard library, first-party modules, placeholders, local specifiers and
  non-registry sources must stay excluded. Add a test fixture (`tests/fixtures/`) for anything new.
- **No network in tests.** Use `tests/helpers.py:FakeClient` for scanner and CLI tests, patch
  `moya.registries.open_url` for registry tests, and patch `moya.registries.host_is_public` so no DNS lookup
  happens.
- **Security is a feature, not a pass.** Every request must go through `RegistryClient._request` (scheme check,
  address check, timeout, read cap, redaction). Never add `eval`, `exec`, `pickle` or `shell=True`; never read a
  path that is not inside the scanned root; never print a token. `moya/install.py` is the single place allowed to
  start a program, and only as `subprocess.run([...], shell=False)`.
  `tests/test_security.py` walks the package to enforce this — keep it green and extend it when you add a new way
  of touching the outside world.

## Layout

| File | What lives there |
| --- | --- |
| `moya/scanners.py` | finds names and where they were written (manifests, imports, docs, workflows, links) |
| `moya/containers.py` | `FROM` in Dockerfiles and `image:` in compose files |
| `moya/prompts.py` | hidden Unicode, exfiltration, webhooks, obfuscation, stealth wording, homoglyphs |
| `moya/cdn.py` | `<script src>` / `<link href>` on the four supported CDNs |
| `moya/similar.py` | the popularity lists and the Damerau-Levenshtein "did you mean?" engine |
| `moya/registries.py` | asks npm, PyPI, Docker Hub, GitHub and plain URLs; holds the address policy |
| `moya/messages.py` | every user-facing sentence, in English and Korean |
| `moya/agentfiles.py` | the `moya init` instruction block |
| `moya/mcp.py` | the MCP server (JSON-RPC 2.0 over stdio) |
| `moya/traps.py` | trap signals: a package that exists but is not the one you meant |
| `moya/command.py` | the command firewall — reads a pasted one-liner, runs nothing |
| `moya/install.py` | `moya install`: name validation, then pip/npm as an argument list |
| `moya/cli.py` | arguments, orchestration, and the three output formats plus the job summary |
| `docs/index.html` | the zero-install web checker (its engine is kept in step with Python by tests) |
| `tools/check_engine.py` | maintainer-only: runs the page's engine next to the CLI (needs the `quickjs` package) |
| `tests/fixtures/broken` | a repository that is *meant* to fail — excluded via `[tool.moya]` |

## Adding a new hallucination pattern

1. Add the detector to the matching module and make it return `Target`s.
2. Skip anything that is not a public registry name (local paths, env vars, placeholders).
3. Add a message and advice in `moya/messages.py` for `en` and `ko`.
4. Add the network check to `RegistryClient` — through `_request`, never with a raw `urlopen`.
5. Add a fixture and a unit test; make sure `python -m moya scan .` still exits 0.

## Pull requests

Keep the diff focused, describe the false positive or false negative you are fixing, and mention whether the
self-scan still passes. Translations and clearer wording are welcome — for a beginner, the wording *is* the
feature.
