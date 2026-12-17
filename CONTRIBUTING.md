# Contributing to moya

Thanks for looking. moya is small on purpose: one job, no dependencies, and a report a beginner can act on.
Please keep it that way.

## Run it

```bash
git clone https://github.com/hodoi-ing/moya
cd moya
python -m unittest discover -s tests -v   # no network needed
python -m moya scan .                     # the repo passes its own check
```

## House rules

- **No runtime dependencies.** Python 3.11+ standard library only (`argparse`, `ast`, `json`, `re`, `sys`,
  `tomllib`, `urllib.request`, `concurrent.futures`). The test suite uses `unittest` and `unittest.mock`.
- **Never turn an unknown into a failure.** Offline, timeouts, rate limits and 5xx answers become
  "💡 could not check". `--strict` is the only way to make them fail.
- **Every finding needs a next step.** If you add a finding kind, add its message *and* its `next:` advice in
  both `en` and `ko` in `moya/messages.py`, and a test for it.
- **False positives are bugs.** Standard library, first-party modules, placeholders, local specifiers and
  non-registry sources must stay excluded. Add a test fixture (`tests/fixtures/`) for anything new.
- **No network in tests.** Use `tests/helpers.py:FakeClient` for scanner and CLI tests, and patch
  `moya.registries.urllib.request.urlopen` for registry tests.

## Layout

| File | What lives there |
| --- | --- |
| `moya/scanners.py` | finds names and where they were written (manifests, imports, docs, workflows, links) |
| `moya/registries.py` | asks npm, PyPI, GitHub and plain URLs; returns found / missing / unknown |
| `moya/messages.py` | every user-facing sentence, in English and Korean |
| `moya/cli.py` | arguments, orchestration, and the three output formats |
| `tests/fixtures/broken` | a repository that is *meant* to fail — excluded via `[tool.moya]` |

## Adding a new hallucination pattern

1. Add the detector to the matching scanner in `moya/scanners.py` and make it return `Target`s.
2. Skip anything that is not a public registry name (local paths, env vars, placeholders).
3. Add a message and advice in `moya/messages.py` for `en` and `ko`.
4. Add a fixture and a unit test; make sure `python -m moya scan .` still exits 0.

## Pull requests

Keep the diff focused, describe the false positive or false negative you are fixing, and mention whether the
self-scan still passes. Translations and clearer wording are welcome — for a beginner, the wording *is* the
feature.
