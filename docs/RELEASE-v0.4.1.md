![moya banner](https://raw.githubusercontent.com/hodoi-ing/moya/main/docs/moya-banner.png)

**모야 (moya)** — *"wait, what is this?!"* — v0.4.1 is the Clean & Copy release. When someone shares a prompt
that is mostly useful and partly bait, moya can now take out only the polluted part and hand back a clean
prompt — after scanning the result again. Same zero dependencies, same read-only promise.

## New in 0.4.1

### `moya prompt --clean` — keep the useful part, drop the polluted part

```bash
moya prompt --clean copied-prompt.txt           # report + clean prompt
moya prompt --clean --lang ko --text "…"        # Korean report
moya prompt --clean --json < prompt.txt         # {"clean": {"text": "…", …}}
```

The cleaner runs in five steps, in this order:

| Step | What it removes / fixes |
| --- | --- |
| ① Invisible characters | zero-width, bidi controls, Unicode tag characters, variation selectors, soft hyphen and terminal control codes (ESC/C0/C1) |
| ② Lookalike letters | confusable Cyrillic/Greek/fullwidth letters in mixed-alphabet names → plain ASCII (`pаypal.com` → `paypal.com`). Ordinary Russian or Greek prose is left untouched |
| ③ Malicious HTML comments | a `<!-- … -->` block (single- or multi-line) whose hidden text is a scam instruction, webhook, short link or command. A benign comment stays |
| ④ Risky lines | every line a detector still flags — data exfiltration, webhooks, shortened links, obfuscation, "act silently" wording, instruction override — repeated until stable, then consecutive blank lines are collapsed |
| ⑤ Re-scan | the cleaned text goes through the same eight detectors again |

When nothing risky is left, the report says `Re-checked the clean prompt: 0 risks remain.`, shows the clean
prompt between two lines, and exits `0`. If removing the risky parts leaves nothing (the whole prompt was a
scam), or anything suspicious still remains after re-checking, the result sets `needs_manual_review`, prints a
**Needs manual review** warning, and exits `1`.

```text
moya v0.4.1 · moya prompt — 이 글을 AI에 붙여 넣어도 안전한가요?
넘겨주신 글 확인 중 · 5줄

❌ 위험한 문장을 찾았습니다 — 붙여 넣지 마세요.
  1) AI의 지시를 덮어쓰려는 문장 (“이전 지시를 무시”)
     ...

🧼 깨끗한 프롬프트 — 쓸모 있는 부분만 남기고 위험한 부분을 뺐습니다
뺀 것: 숨은 문자 1개 · 닮은 글자 1개 교정 · HTML 주석 0개 · 위험한 줄 2줄
✅ 정화한 프롬프트를 다시 검사했더니 남은 위험 0건입니다.

─── 깨끗한 프롬프트 (두 선 사이의 글만 복사하세요) ───
너는 문서 요약 도우미야.
계정 확인: paypal.com
메모: 결제 확인
─── 깨끗한 프롬프트 끝 ───
위의 깨끗한 프롬프트만 AI에 붙여 넣으면 됩니다. 검사 결과는 여기에 남습니다.
```

`--json` keeps the existing fields and adds a `clean` object:

```json
{
  "status": "clean",
  "clean": {
    "text": "안녕!\n오늘 날씨 알려줘.",
    "changed": true,
    "needs_manual_review": false,
    "review_reason": "",
    "removed": { "hidden": 1, "homoglyphs": 0, "comments": 0, "lines": 2, "kinds": { "override": 1, "webhook": 1 } },
    "remaining_risks": []
  }
}
```

`status` is `clean` or `review`; `review_reason` is `""`, `empty` or `residual`.

### Browser checker tab 1 — Clean & Copy

The zero-install page at <https://hodoi-ing.github.io/moya/> now turns a dirty prompt into a clean one inside
tab 1, in Korean and English:

- after any finding, **🧼 오염 부분 빼고 깨끗한 프롬프트 만들기 / Strip the dirty parts and build a clean prompt**
  appears under the findings;
- pressing it opens the clean-prompt panel: a summary of what was removed (invisible characters, corrected
  lookalike letters, HTML comments, risky lines), a read-only `<textarea>` preview filled through `.value`,
  and a **📋 깨끗한 프롬프트 복사 / Copy clean prompt** button using `navigator.clipboard.writeText` with a
  copied / failed notice;
- a re-check badge sits above the preview: green `0 risks left` when safe, a yellow **manual review** banner
  when the result is empty or something still looks wrong;
- the browser engine (`cleanPromptText`, `CONFUSABLES`, same re-scan) mirrors `moya/prompts.py`; there is no new
  host, no second `fetch(` call, no DOM sink, and the Content-Security-Policy is unchanged.

### Verification

- **556 unit tests** pass (`python -m unittest discover -s tests`), up from 522 (+34):
  `tests/test_prompts.py` adds 22 tests for the cleaner (each step, multiline HTML comments, blank-line
  collapsing, re-scan to zero, empty/all-scam results, residual manual review, idempotency, CLI text/Korean/JSON
  and exit codes); `tests/test_web.py` adds 8 tests for the browser cleaner (engine functions, confusable
  parity, remove-then-recheck, button/panel wiring, read-only textarea with `.value`, clipboard copy, KO/EN
  strings, CSS); `tests/test_security.py` adds 4 tests (re-scan zero, empty all-scam result, multiline comment
  removal, terminal escape removed).
- **Bandit 1.9.4** over `moya/` at every severity: **0 findings** (17 modules, 8,378 lines). The 7 Low findings
  in `tests/` are unchanged. `moya scan . --check-urls` passes (exit 0).
- `moya --version` and both READMEs are at `0.4.1`. `SECURITY.md` and `docs/SECURITY_AUDIT.md` carry the 0.4.1
  counts and audit-log row.

### Upgrade

Grab the wheel and `SHA256SUMS.txt` from this release, or open <https://hodoi-ing.github.io/moya/> — nothing
to install.
