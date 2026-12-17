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
        "where": "where",
        "next": "next",
        "clean_title": "✅ Safe — every name checked really exists.",
        "nothing": "Nothing to check in this folder — no package.json, requirements.txt, pyproject.toml, imports or workflows were found.",
        "clean_body": "Nothing to fix. You can relax.",
        "summary_problems": "{problems} problem(s) in {files} files · {checked} checks · {elapsed}s",
        "summary_clean": "{checked} checks · no problems · {elapsed}s",
        "footer": "moya only reads files and looks names up. Nothing was installed or changed.",
        "footer_fix": "Fix the lines above, then run moya again.",
        "footer_unknown": "Tip: if the 💡 items matter, run moya again in a minute — they were only skipped.",
        "kinds": {
            "npm-manifest": "npm package “{name}” is not on the npm registry",
            "npm-import": "the code imports npm package “{name}”, which is not on the npm registry",
            "npm-doc": "the install command tells people to install npm package “{name}”, which does not exist",
            "pypi-manifest": "PyPI package “{name}” is not on PyPI",
            "pypi-import": "the code imports the Python module “{name}”, and nothing by that name can be installed from PyPI",
            "pypi-doc": "the install command tells people to install PyPI package “{name}”, which does not exist",
            "github": "GitHub Action “{name}” is not a real repository, so this workflow step will fail",
            "url": "link is dead — {name} does not answer ({reason})",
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
            "unknown": "Nothing to do yet — this one was skipped, not failed.",
            "generic": "Remove it, or replace it with something that really exists.",
        },
    },
    "ko": {
        "title": "moya v{version} · 모야 — 이 저장소의 이름들이 진짜인지 확인합니다",
        "checking": "{root} 확인 중 · 파일 {files}개",
        "status_missing": "❌ 찾을 수 없음 — AI가 지어낸 이름일 가능성이 큽니다. 설치하지 마세요.",
        "status_dead": "⚠️  깨졌거나 열리지 않는 링크 — 방문자도 AI도 여기서 막힙니다.",
        "status_unknown": "💡 확인하지 못함 (네트워크·요청 제한) — 문제로 세지 않았습니다.",
        "where": "위치",
        "next": "다음",
        "clean_title": "✅ 안전 — 확인한 이름이 모두 실제로 있습니다.",
        "nothing": "이 폴더에는 확인할 것이 없습니다 — package.json, requirements.txt, pyproject.toml, import, 워크플로를 찾지 못했습니다.",
        "clean_body": "고칠 것이 없습니다. 마음 놓으세요.",
        "summary_problems": "문제 {problems}건 · 파일 {files}개 · 검사 {checked}건 · {elapsed}초",
        "summary_clean": "검사 {checked}건 · 문제 없음 · {elapsed}초",
        "footer": "moya는 파일을 읽고 이름만 조회합니다. 설치하거나 바꾼 것은 없습니다.",
        "footer_fix": "위 줄을 고친 뒤 moya를 다시 실행하세요.",
        "footer_unknown": "참고: 💡 항목이 중요하면 잠시 뒤 moya를 한 번 더 실행하세요. 건너뛴 것뿐입니다.",
        "kinds": {
            "npm-manifest": "npm 패키지 “{name}” — npm 저장소에 없습니다",
            "npm-import": "코드가 불러오는 npm 패키지 “{name}” — npm 저장소에 없습니다",
            "npm-doc": "설치 안내에 나오는 npm 패키지 “{name}” — 실제로 없는 패키지입니다",
            "pypi-manifest": "PyPI 패키지 “{name}” — PyPI에 없습니다",
            "pypi-import": "코드가 불러오는 파이썬 모듈 “{name}” — PyPI에서 설치할 수 있는 이름이 아닙니다",
            "pypi-doc": "설치 안내에 나오는 PyPI 패키지 “{name}” — 실제로 없는 패키지입니다",
            "github": "GitHub Action “{name}” — 실제 저장소가 아니라서 이 단계는 실패합니다",
            "url": "깨진 링크 — {name} 응답이 없습니다 ({reason})",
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
            "unknown": "지금 할 일은 없습니다. 실패가 아니라 건너뛴 것입니다.",
            "generic": "지우거나, 실제로 있는 이름으로 바꾸세요.",
        },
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
