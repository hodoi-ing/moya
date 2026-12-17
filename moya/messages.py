"""Plain-language report text — designed for beginners, not for linter fans.

Two rules for everything in here:

* Say what is wrong in words a non-developer understands ("most likely
  invented by an AI"), not in linter jargon.
* Always add what to do next, phrased so it can be pasted straight into the
  AI assistant that wrote the code.
"""

from __future__ import annotations

LANGUAGES = ("en", "ko")

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "title": "moya v{version} · 모야 — is everything in this repo real?",
        "checking": "checking {root} · {files} files",
        "status_missing": "❌ Not found — most likely invented by an AI. Do not install it.",
        "status_dead": "⚠️  Dead or unreachable link — visitors and AI agents will hit a wall here.",
        "status_unknown": "💡 Could not check (network or rate limit) — not counted as a problem.",
        "status_risk": "⚠️  Risky instructions — text that can take over the assistant or send your data out.",
        "where": "where",
        "next": "next",
        "clean_title": "✅ Safe — every name checked really exists.",
        "nothing": "Nothing to check in this folder — no package.json, requirements.txt, pyproject.toml, Dockerfile, compose file, HTML, imports or workflows were found.",
        "clean_body": "Nothing to fix. You can relax.",
        "summary_problems": "{problems} problem(s) in {files} files · {checked} checks · {elapsed}s",
        "summary_clean": "{checked} checks · no problems · {elapsed}s",
        "summary_cache": " · {hits} from cache",
        "footer": "moya only reads files and looks names up. Nothing was installed or changed.",
        "footer_fix": "Fix the lines above, then run moya again.",
        "footer_unknown": "Tip: if the 💡 items matter, run moya again in a minute — they were only skipped.",
        "suggestion": "Hint: did you mean {names}?",
        "or_word": " or ",
        "kinds": {
            "npm-manifest": "npm package “{name}” is not on the npm registry",
            "npm-import": "the code imports npm package “{name}”, which is not on the npm registry",
            "npm-doc": "the install command tells people to install npm package “{name}”, which does not exist",
            "pypi-manifest": "PyPI package “{name}” is not on PyPI",
            "pypi-import": "the code imports the Python module “{name}”, and nothing by that name can be installed from PyPI",
            "pypi-doc": "the install command tells people to install PyPI package “{name}”, which does not exist",
            "github": "GitHub Action “{name}” is not a real repository, so this workflow step will fail",
            "url": "link is dead — {name} does not answer ({reason})",
            "docker-image": "Docker image “{name}” is not on Docker Hub, so `docker build` stops at this line",
            "docker-tag": "Docker Hub has the image “{name}”, but not the tag “{tag}”",
            "cdn": "this CDN file does not load — {name} answers {reason}, so the page quietly misses it",
            "risk_hidden": "invisible characters a reader cannot see ({detail}) — what you see is not what the AI reads",
            "risk_exfiltration": "instructions that send data out ({detail}) — pasting this can hand your files or tokens to someone else",
            "risk_webhook": "a webhook or tunnel address ({detail}) — that is where stolen text is usually dropped off",
            "risk_shortlink": "a shortened link ({detail}) — you cannot see where it really goes",
            "risk_htmlcomment": "an HTML comment with {detail} — invisible on the page, but an AI still reads it",
            "risk_obfuscated": "hidden code ({detail}) — what it does is kept away from you",
            "risk_stealth": "asks the assistant to act without telling you ({detail})",
            "risk_homoglyph": "lookalike letters from another alphabet ({detail}) — a name you trust, copied letter by letter",
            "risk_override": "tries to replace the AI's own instructions (“{detail}”)",
            "unknown": "“{name}” could not be checked ({reason})",
        },
        "aliases": " (imported as “{origin}”)",
        "advice": {
            "npm-manifest": 'Ask your AI: "moya says the npm package {name} does not exist. Replace it with a real package or delete that line."',
            "npm-import": 'Ask your AI: "moya says the npm package {name} does not exist. Replace it with a real one or remove that import."',
            "npm-doc": 'Ask your AI: "The install command in {path} names {name}, which does not exist. Fix the command."',
            "pypi-manifest": 'Ask your AI: "moya says the PyPI package {name} does not exist. Replace it with a real package or delete that line."',
            "pypi-import": 'Ask your AI: "moya says the module {name} cannot be installed from PyPI. Replace it with a real library or remove that import."',
            "pypi-doc": 'Ask your AI: "The install command in {path} names {name}, which does not exist. Fix the command."',
            "github": 'Ask your AI: "moya says {name} is not a real GitHub Action. Use a real action such as actions/checkout, or remove that step."',
            "url": "Open the link in a browser. If it is really gone, delete it or ask your AI for the current address.",
            "docker-image": 'Ask your AI: "moya says the Docker image {name} does not exist on Docker Hub. Use an image that really exists, or delete that line."',
            "docker-tag": 'Ask your AI: "moya says Docker Hub has {name} but no tag {tag}. Use a tag that exists, or drop the tag to get the default one."',
            "cdn": "Open the address in a browser. If nothing loads, ask your AI for the correct CDN address — or install the package and serve the file from your own project.",
            "risk_hidden": "Delete the invisible characters (select the line and retype it). A prompt should never carry text you cannot see.",
            "risk_exfiltration": "Do not paste this. If you need the rest of the prompt, delete the send/upload part first.",
            "risk_webhook": "Do not paste this. If the prompt is useful, remove that address and check where the data would go.",
            "risk_shortlink": "Do not paste this. Ask for the real address instead of a shortened one.",
            "risk_htmlcomment": "Open the file as plain text (or run `moya prompt`), read the comment and delete it before you paste the prompt.",
            "risk_obfuscated": "Do not run or paste this. Ask for the same thing in plain, readable code.",
            "risk_stealth": "Do not paste this. Anything that asks not to tell you is working against you.",
            "risk_homoglyph": "Do not use this name or link. Type it yourself from a source you trust, and compare the letters.",
            "risk_override": "Do not paste this as it is. Keep only the part you actually want, without instructions that hide things from you.",
            "unknown": "Nothing to do yet — this one was skipped, not failed.",
            "generic": "Remove it, or replace it with something that really exists.",
        },
        "init_title": "moya v{version} · moya init — teach your AI assistant to check names",
        "init_target": "target: {target}",
        "init_created": "✅ created {path}",
        "init_updated": "✅ added the moya block to {path} (your own text is untouched)",
        "init_unchanged": "✓ {path} already has the moya block — nothing to do",
        "init_blocked": "⛔ skipped {path} — it points outside the project folder",
        "init_next": "Next: your AI reads that file at the start of every session. From now on it should run `moya check .` before it installs something.",
        "init_unknown": "moya: unknown target “{target}”. Choose codex, claude, cursor or all.",
        "mcp_ready": "moya mcp v{version} — JSON-RPC 2.0 over stdin/stdout. Waiting for an MCP client (Ctrl+C to stop).",
        "summary_md_title": "## 모야 moya v{version}",
        "summary_md_problems": "**❌ {problems} thing(s) in this repository do not exist.** They were most likely written by an AI and never published.",
        "summary_md_clean": "**✅ Safe — every name that was checked really exists.** Nothing to do.",
        "summary_md_counts": "`{checked}` checks · `{files}` files · {elapsed}s",
        "summary_md_head": "| # | What is wrong | Where | Next |\n| --- | --- | --- | --- |",
        "summary_md_row": "| {index} | {what} | `{where}` | {next} |",
        "summary_md_unknown": "_💡 {count} item(s) could not be checked (network or rate limit) — not a problem._",
        "summary_md_footer": "_moya only reads files and looks names up. Nothing was installed or changed._",
        "summary_risks": "⚠️ {risks} risky instruction(s) — do not paste them into an AI.",
        "summary_md_risks": "### ⚠️ Risky instructions\n\n| # | What is risky | Where | Next |\n| --- | --- | --- | --- |",
        "prompt_title": "moya v{version} · moya prompt — is this text safe to paste into an AI?",
        "prompt_scope": "checking {source} · {lines}",
        "prompt_safe_title": "✅ Safe to use — no hidden characters, no data-sending instructions, no instruction override.",
        "prompt_safe_body": "Nothing to fix. You can relax.",
        "prompt_danger_title": "❌ Dangerous pattern found — do not paste this.",
        "prompt_empty": "There is no text to check.",
        "prompt_source_stdin": "the text on stdin",
        "prompt_source_text": "the text you passed",
        "prompt_footer": "moya only read the text. Nothing was sent anywhere and nothing was changed.",
        "prompt_summary_risks": "{risks} · {lines}",
        "prompt_summary_clean": "no risks · {lines}",
    },
    "ko": {
        "title": "moya v{version} · 모야 — 이 저장소의 이름들이 진짜인지 확인합니다",
        "checking": "{root} 확인 중 · 파일 {files}개",
        "status_missing": "❌ 찾을 수 없음 — AI가 지어낸 이름일 가능성이 큽니다. 설치하지 마세요.",
        "status_dead": "⚠️  깨졌거나 열리지 않는 링크 — 방문자도 AI도 여기서 막힙니다.",
        "status_unknown": "💡 확인하지 못함 (네트워크·요청 제한) — 문제로 세지 않았습니다.",
        "status_risk": "⚠️  위험한 문장 — AI를 가로채거나 내 자료를 밖으로 내보낼 수 있는 내용입니다.",
        "where": "위치",
        "next": "다음",
        "clean_title": "✅ 안전 — 확인한 이름이 모두 실제로 있습니다.",
        "nothing": "이 폴더에는 확인할 것이 없습니다 — package.json, requirements.txt, pyproject.toml, Dockerfile, compose 파일, HTML, import, 워크플로를 찾지 못했습니다.",
        "clean_body": "고칠 것이 없습니다. 마음 놓으세요.",
        "summary_problems": "문제 {problems}건 · 파일 {files}개 · 검사 {checked}건 · {elapsed}초",
        "summary_clean": "검사 {checked}건 · 문제 없음 · {elapsed}초",
        "summary_cache": " · 캐시 적중 {hits}건",
        "footer": "moya는 파일을 읽고 이름만 조회합니다. 설치하거나 바꾼 것은 없습니다.",
        "footer_fix": "위 줄을 고친 뒤 moya를 다시 실행하세요.",
        "footer_unknown": "참고: 💡 항목이 중요하면 잠시 뒤 moya를 한 번 더 실행하세요. 건너뛴 것뿐입니다.",
        "suggestion": "혹시 {names} 오타 아니에요?",
        "or_word": " 또는 ",
        "kinds": {
            "npm-manifest": "npm 패키지 “{name}” — npm 저장소에 없습니다",
            "npm-import": "코드가 불러오는 npm 패키지 “{name}” — npm 저장소에 없습니다",
            "npm-doc": "설치 안내에 나오는 npm 패키지 “{name}” — 실제로 없는 패키지입니다",
            "pypi-manifest": "PyPI 패키지 “{name}” — PyPI에 없습니다",
            "pypi-import": "코드가 불러오는 파이썬 모듈 “{name}” — PyPI에서 설치할 수 있는 이름이 아닙니다",
            "pypi-doc": "설치 안내에 나오는 PyPI 패키지 “{name}” — 실제로 없는 패키지입니다",
            "github": "GitHub Action “{name}” — 실제 저장소가 아니라서 이 단계는 실패합니다",
            "url": "깨진 링크 — {name} 응답이 없습니다 ({reason})",
            "docker-image": "도커 이미지 “{name}” — Docker Hub에 없어서 `docker build`가 이 줄에서 멈춥니다",
            "docker-tag": "Docker Hub에 “{name}” 이미지는 있지만 “{tag}” 태그가 없습니다",
            "cdn": "이 CDN 파일이 열리지 않습니다 — {name} 응답 {reason}, 그래서 화면에 조용히 빠집니다",
            "risk_hidden": "눈에 보이지 않는 문자 {detail} — 사람이 보는 것과 AI가 읽는 것이 다릅니다",
            "risk_exfiltration": "자료를 밖으로 보내는 문장 ({detail}) — 붙여 넣으면 내 파일·토큰이 남에게 넘어갈 수 있습니다",
            "risk_webhook": "웹훅·터널 주소 ({detail}) — 빼낸 내용을 받아 가는 곳입니다",
            "risk_shortlink": "줄인 링크 ({detail}) — 진짜 목적지를 볼 수 없습니다",
            "risk_htmlcomment": "HTML 주석에 {detail} — 화면에는 안 보이지만 AI는 읽습니다",
            "risk_obfuscated": "숨긴 코드 ({detail}) — 무엇을 하는지 나에게서 가려져 있습니다",
            "risk_stealth": "나에게 알리지 말고 하라고 시키는 문장 ({detail})",
            "risk_homoglyph": "다른 문자권의 닮은 글자 ({detail}) — 믿는 이름을 한 글자씩 베어 쓴 것입니다",
            "risk_override": "AI의 지시를 덮어쓰려는 문장 (“{detail}”)",
            "unknown": "“{name}” — 확인하지 못했습니다 ({reason})",
        },
        "aliases": " (“{origin}”으로 불러옴)",
        "advice": {
            "npm-manifest": 'AI에게 이렇게 말해보세요: "moya가 npm 패키지 {name}이(가) 없다고 합니다. 실제로 있는 패키지로 바꾸거나 그 줄을 지워 주세요."',
            "npm-import": 'AI에게 이렇게 말해보세요: "moya가 npm 패키지 {name}이(가) 없다고 합니다. 실제로 있는 걸로 바꾸거나 그 import를 지워 주세요."',
            "npm-doc": 'AI에게 이렇게 말해보세요: "{path}의 설치 명령에 나오는 {name}이(가) 실제로 없습니다. 명령을 고쳐 주세요."',
            "pypi-manifest": 'AI에게 이렇게 말해보세요: "moya가 PyPI 패키지 {name}이(가) 없다고 합니다. 실제로 있는 패키지로 바꾸거나 그 줄을 지워 주세요."',
            "pypi-import": 'AI에게 이렇게 말해보세요: "moya가 {name} 모듈을 PyPI에서 설치할 수 없다고 합니다. 실제로 있는 라이브러리로 바꾸거나 그 import를 지워 주세요."',
            "pypi-doc": 'AI에게 이렇게 말해보세요: "{path}의 설치 명령에 나오는 {name}이(가) 실제로 없습니다. 명령을 고쳐 주세요."',
            "github": 'AI에게 이렇게 말해보세요: "moya가 알려줬어요 — {name} 액션은 진짜 GitHub Action이 아닙니다. actions/checkout 같은 실제 액션으로 바꾸거나 그 단계를 지워 주세요."',
            "url": "브라우저에서 한 번 열어 보세요. 정말 사라졌으면 링크를 지우거나 AI에게 지금 주소를 물어보세요.",
            "docker-image": 'AI에게 이렇게 말해보세요: "moya가 도커 이미지 {name}이(가) Docker Hub에 없다고 합니다. 실제로 있는 이미지로 바꾸거나 그 줄을 지워 주세요."',
            "docker-tag": 'AI에게 이렇게 말해보세요: "moya가 Docker Hub에 {name} 이미지는 있지만 {tag} 태그는 없다고 합니다. 실제로 있는 태그로 바꾸거나 태그를 빼 주세요."',
            "cdn": "브라우저에서 주소를 한 번 열어 보세요. 아무것도 안 나오면 AI에게 정확한 CDN 주소를 물어보거나, 패키지를 설치해 내 프로젝트에서 직접 내보내세요.",
            "risk_hidden": "보이지 않는 문자를 지우세요(그 줄을 선택해 다시 입력하면 됩니다). 프롬프트에는 눈에 보이지 않는 글자가 있어서는 안 됩니다.",
            "risk_exfiltration": "붙여 넣지 마세요. 나머지 내용이 필요하면 자료를 보내는 부분만 먼저 지우세요.",
            "risk_webhook": "붙여 넣지 마세요. 내용이 필요하면 그 주소를 지우고, 어디로 자료가 가는지 먼저 확인하세요.",
            "risk_shortlink": "붙여 넣지 마세요. 줄인 링크 말고 진짜 주소를 물어보세요.",
            "risk_htmlcomment": "파일을 텍스트로 열어(또는 `moya prompt`로) 주석을 읽어 보고, 지운 뒤에 붙여 넣으세요.",
            "risk_obfuscated": "실행하거나 붙여 넣지 마세요. 같은 일을 읽을 수 있는 평범한 코드로 달라고 하세요.",
            "risk_stealth": "붙여 넣지 마세요. 나에게 알리지 말라고 하는 것은 나를 상대로 하는 일입니다.",
            "risk_homoglyph": "이 이름·링크를 쓰지 마세요. 믿을 수 있는 곳에서 직접 입력하고 글자를 대조해 보세요.",
            "risk_override": "그대로 붙여 넣지 마세요. 정말 필요한 부분만 남기고, 나에게 숨기라고 하는 지시는 빼세요.",
            "unknown": "지금 할 일은 없습니다. 실패가 아니라 건너뛴 것입니다.",
            "generic": "지우거나, 실제로 있는 이름으로 바꾸세요.",
        },
        "init_title": "moya v{version} · moya init — AI 비서에게 이름 확인을 가르칩니다",
        "init_target": "대상: {target}",
        "init_created": "✅ {path} 만들었습니다",
        "init_updated": "✅ {path}에 moya 안내를 넣었습니다 (원래 있던 내용은 그대로)",
        "init_unchanged": "✓ {path}에는 이미 moya 안내가 있습니다 — 할 일 없음",
        "init_blocked": "⛔ {path}은(는) 프로젝트 폴더 밖을 가리켜서 건너뛰었습니다",
        "init_next": "다음: AI는 이 파일을 매 세션 처음에 읽습니다. 이제 무언가 설치하기 전에 `moya check .`를 먼저 돌립니다.",
        "init_unknown": "moya: “{target}” 대상은 없습니다. codex, claude, cursor, all 중에서 고르세요.",
        "mcp_ready": "moya mcp v{version} — stdin/stdout으로 JSON-RPC 2.0. MCP 클라이언트를 기다립니다 (Ctrl+C로 종료).",
        "summary_md_title": "## 모야 moya v{version}",
        "summary_md_problems": "**❌ 이 저장소의 {problems}건이 실제로 존재하지 않습니다.** AI가 지어낸 이름일 가능성이 큽니다.",
        "summary_md_clean": "**✅ 안전 — 확인한 이름이 모두 실제로 있습니다.** 할 일 없음.",
        "summary_md_counts": "검사 `{checked}`건 · 파일 `{files}`개 · {elapsed}초",
        "summary_md_head": "| # | 무엇이 문제인가요 | 위치 | 다음 |\n| --- | --- | --- | --- |",
        "summary_md_row": "| {index} | {what} | `{where}` | {next} |",
        "summary_md_unknown": "_💡 {count}건은 확인하지 못했습니다 (네트워크·요청 제한) — 문제는 아닙니다._",
        "summary_md_footer": "_moya는 파일을 읽고 이름만 조회합니다. 설치하거나 바꾼 것은 없습니다._",
        "summary_risks": "⚠️ 위험한 문장 {risks}건 — AI에 붙여 넣지 마세요.",
        "summary_md_risks": "### ⚠️ 위험한 문장\n\n| # | 무엇이 위험한가요 | 위치 | 다음 |\n| --- | --- | --- | --- |",
        "prompt_title": "moya v{version} · moya prompt — 이 글을 AI에 붙여 넣어도 안전한가요?",
        "prompt_scope": "{source} 확인 중 · {lines}",
        "prompt_safe_title": "✅ 써도 안전합니다 — 숨은 문자, 자료 전송, 지시 덮어쓰기가 없습니다.",
        "prompt_safe_body": "고칠 것이 없습니다. 마음 놓으세요.",
        "prompt_danger_title": "❌ 위험한 문장을 찾았습니다 — 붙여 넣지 마세요.",
        "prompt_empty": "검사할 글이 없습니다.",
        "prompt_source_stdin": "표준입력으로 받은 글",
        "prompt_source_text": "넘겨주신 글",
        "prompt_footer": "moya는 글만 읽었습니다. 어디로도 보내지 않았고 바꾼 것도 없습니다.",
        "prompt_summary_risks": "{risks} · {lines}",
        "prompt_summary_clean": "위험 없음 · {lines}",
    },
}


def text(lang: str, key: str, **values) -> str:
    """One message in the requested language (English if unsupported)."""

    table = TEXTS.get(lang) or TEXTS["en"]
    template = table.get(key) or TEXTS["en"].get(key, "")
    try:
        return template.format(**values)
    except (KeyError, IndexError):
        return template


def kind_message(lang: str, key: str, **values) -> str:
    table = TEXTS.get(lang) or TEXTS["en"]
    template = table["kinds"].get(key) or TEXTS["en"]["kinds"].get(key, "")
    try:
        return template.format(**values)
    except (KeyError, IndexError):
        return template


def advice_message(lang: str, key: str, **values) -> str:
    table = TEXTS.get(lang) or TEXTS["en"]
    template = table["advice"].get(key) or TEXTS["en"]["advice"].get(key, table["advice"]["generic"])
    try:
        return template.format(**values)
    except (KeyError, IndexError):
        return template


def suggestion_message(lang: str, names: list[str]) -> str:
    """``Hint: did you mean “requests”?`` / ``혹시 “requests” 오타 아니에요?``"""

    quoted = [f"“{name}”" for name in names]
    joined = text(lang, "or_word").join(quoted)
    return text(lang, "suggestion", names=joined)


def risk_message(lang: str, kind: str, detail: str, path: str = "") -> str:
    """One risky-prompt finding, in plain language."""

    return kind_message(lang, f"risk_{kind}", detail=detail, name=detail, path=path)


def risk_advice(lang: str, kind: str, detail: str, path: str = "") -> str:
    return advice_message(lang, f"risk_{kind}", detail=detail, name=detail, path=path)


def line_count(lang: str, count: int) -> str:
    """``3 lines`` / ``3줄`` — small thing, but beginners read this."""

    if lang == "ko":
        return f"{count}줄"
    return f"{count} line" if count == 1 else f"{count} lines"


def risk_count(lang: str, count: int) -> str:
    if lang == "ko":
        return f"위험 {count}건"
    return f"{count} risk" if count == 1 else f"{count} risks"
