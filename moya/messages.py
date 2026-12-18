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
        "prompt_clean_title": "🧼 Clean prompt — kept what is useful, removed what was risky",
        "prompt_clean_summary": "removed: {hidden} invisible character(s), {homoglyphs} lookalike letter(s) fixed, {comments} HTML comment(s), {lines} risky line(s)",
        "prompt_clean_recheck_ok": "Re-checked the clean prompt: 0 risks remain.",
        "prompt_clean_recheck_fail": "Needs manual review — {risks} suspicious pattern(s) still remain. Read the clean prompt yourself before you paste it.",
        "prompt_clean_empty": "Needs manual review — nothing is left after removing the risky parts. The whole prompt was probably a scam; do not use it.",
        "prompt_clean_unchanged": "Nothing to remove — this prompt was already clean.",
        "prompt_clean_start": "─── clean prompt (copy only the text between the lines) ───",
        "prompt_clean_end": "─── end of clean prompt ───",
        "prompt_clean_hint": "Paste only the clean prompt above into your AI; the report stays here.",
        "why": "why",
        "cmd_title": "moya v{version} · 모야 — is this command safe to run?",
        "cmd_scope": "checking the command · {lines} · {chars} characters",
        "cmd_danger_title": "❌ Do not run this yet — {count} dangerous parts in this line.",
        "cmd_danger_title_one": "❌ Do not run this yet — 1 dangerous part in this line.",
        "cmd_caution_title": "⚠️ Read these {count} parts before you run it.",
        "cmd_caution_title_one": "⚠️ Read this part before you run it.",
        "cmd_safe_title": "✅ No dangerous pattern moya knows about.",
        "cmd_safe_body": "moya only recognises the tricks it has been taught, so a script it has never seen can still do anything. Read the line once before you press Enter.",
        "cmd_empty": "There is no command to check. Paste the line the AI gave you.",
        "cmd_packages_title": "Packages named in this command",
        "cmd_urls_title": "Addresses in this command",
        "cmd_pkg_ok": "exists on {registry}",
        "cmd_pkg_missing": "not on {registry} — most likely a name an AI invented",
        "cmd_pkg_trap": "exists, but looks like a trap: {reasons}",
        "cmd_pkg_unknown": "could not check ({reason}) — not a problem",
        "cmd_pkg_note": "found as “{detail}”",
        "cmd_url_ok": "answers",
        "cmd_url_dead": "does not answer ({reason}) — nothing will come of that address",
        "cmd_url_unknown": "could not check ({reason}) — not a problem",
        "cmd_pkg_missing_hint": "Hint: did you mean {names}?",
        "cmd_summary": "{findings} to read · packages {packages} · addresses {urls} · {elapsed}s",
        "cmd_summary_note": " · {n} name(s) need another look",
        "cmd_name_title": "⚠️ The command itself looks ordinary, but {count} name(s) inside it need another look.",
        "cmd_summary_safe": "no dangerous pattern · packages {packages} · addresses {urls} · {elapsed}s",
        "cmd_footer": "moya did not run anything: nothing was downloaded, installed or changed.",
        "cmd_line": "line {n}",
        "cmd_k_remote_pipe": "Remote script, run unseen",
        "cmd_k_download_run": "Download, then run",
        "cmd_k_decode_exec": "Decoded code, run unseen",
        "cmd_k_exfiltration": "Your data sent out",
        "cmd_k_webhook": "A place data is collected",
        "cmd_k_sensitive_read": "A private file read",
        "cmd_k_destructive": "Nothing to undo",
        "cmd_k_shortlink": "Destination hidden",
        "cmd_k_hidden": "Invisible characters",
        "cmd_k_elevated": "Administrator rights",
        "cmd_k_inline_code": "Code inside the line",
        "cmd_k_truncated": "Too long to read",
        "cmd_m_remote_pipe": "downloads a script and runs it in the same breath ({detail}) — nobody read that script before it ran",
        "cmd_m_download_run": "downloads a file, makes it executable and runs it ({detail}) — the file is never opened in between",
        "cmd_m_decode_exec": "decodes hidden text and runs the result ({detail}) — what it does is kept away from you",
        "cmd_m_exfiltration": "reads something private and sends it out ({detail}) — that is how files and tokens leave a machine",
        "cmd_m_webhook": "a drop-off address ({detail}) — this is where stolen text is collected",
        "cmd_m_sensitive_read": "reads a file that is supposed to stay on this machine ({detail}) — its contents end up on screen, in logs, or in what you paste next",
        "cmd_m_destructive": "a destructive command ({detail}) — it deletes or overwrites data, and there is no undo",
        "cmd_m_shortlink": "a shortened address ({detail}) — you cannot see where the download really comes from",
        "cmd_m_hidden": "invisible characters ({detail}) — what you see is not what the shell runs",
        "cmd_m_elevated": "asks for administrator rights ({detail}) — a mistake here reaches the whole machine",
        "cmd_m_inline_code": "runs code written inside the command ({detail}) — you would have to read it to know what it does",
        "cmd_m_truncated": "the line was {detail} characters long, so moya read only the beginning",
        "cmd_a_remote_pipe": "Download the script and read it first: open the address in a browser, or `curl -O` it and open the file. Then run the file you read, not the `| bash` version.",
        "cmd_a_download_run": "Open the downloaded file before running it. If you do not understand it, ask the AI to explain it line by line first.",
        "cmd_a_decode_exec": "Do not run it. Ask for the same thing in plain, readable code — encoded text cannot be checked by reading.",
        "cmd_a_exfiltration": "Do not run it. If you need the command for something else, remove the part that reads the private file and the part that sends it.",
        "cmd_a_webhook": "Do not run it. Anything pointing at a webhook or a tunnel only makes sense if data is leaving your machine.",
        "cmd_a_sensitive_read": "Ask what the value is for and read it yourself (open the file). A command does not need your whole `.env` or your SSH keys.",
        "cmd_a_destructive": "Check the path twice before you press Enter, and leave out `-f`. If it names `/`, `~` or `*`, do not run it at all.",
        "cmd_a_shortlink": "Ask for the full address and open it in a browser first.",
        "cmd_a_hidden": "Delete the invisible characters by selecting the line and retyping it, or retype only what you can see.",
        "cmd_a_elevated": "Run it without `sudo` unless you know why you need it. If it asks for your password, ask what it does first.",
        "cmd_a_inline_code": "Ask the AI to put that code in a file you can read, then run the file.",
        "cmd_a_truncated": "Check it in pieces — long pasted lines usually hide something at the end.",
        "trap_new": "first published {detail} days ago",
        "trap_new_today": "first published today",
        "trap_new_one": "first published 1 day ago",
        "trap_sparse": "one release, no repository and no homepage",
        "trap_hooks": "runs a script during install ({detail})",
        "trap_lookalike": "copies a popular package name ({detail})",
        "trap_placeholder": "an empty name parked on npm, with no package behind it",
        "trap_deprecated": "marked deprecated, so nobody maintains it",
        "install_ecosystem_unknown": "moya: unknown ecosystem “{name}”. Choose pypi or npm.",
        "install_empty": "No package names to install. Example: moya install requests",
        "install_title": "moya v{version} · 모야 — safe install",
        "install_scope": "ecosystem {ecosystem} · {count} package(s)",
        "install_status_safe": "✅ {name} — exists on {registry}",
        "install_status_note": "✅ {name} — exists on {registry} ({reasons})",
        "install_status_trap": "{name} — exists, but looks like a trap: {reasons}",
        "install_status_missing": "{name} — not on {registry}; most likely a name an AI invented",
        "install_status_unknown": "{name} — could not check ({reason}); not blocked, but you are installing it blind",
        "install_blocked": "👉 Nothing was installed. {missing} name(s) do not exist and {traps} look like a trap.",
        "install_blocked_missing": "👉 Nothing was installed. {missing} name(s) do not exist.",
        "install_blocked_trap": "👉 Nothing was installed. {traps} name(s) look like a trap.",
        "install_force": "⚠️ --force: {count} suspicious name(s) will be installed anyway. You asked for that.",
        "install_dry_run": "👉 Dry run — nothing was installed. Without --dry-run this would run: {command}",
        "install_running": "👉 Installing with {tool}: {command}",
        "install_done": "✅ {tool} finished with exit code {code}. Nothing else was changed.",
        "install_failed": "❌ {tool} failed with exit code {code}. Read its message above.",
        "install_no_tool": "❌ {tool} is not available here, so nothing was installed. {hint}",
        "install_no_pip": "Install pip first (python -m ensurepip), or use a virtual environment.",
        "install_no_npm": "Install Node.js first, then run the command again.",
        "install_invalid_title": "⛔ These are not package names, so nothing was installed:",
        "install_invalid": "  ⛔ {name} — {reason}",
        "install_reason_dash": "it starts with “-”, which is how a command-line option is written",
        "install_reason_space": "it contains a space",
        "install_reason_shell": "it contains a shell character (; | & $ ` > < \\ * ? ! …)",
        "install_reason_path": "it is a path, not a package name",
        "install_reason_long": "it is longer than a package name can be",
        "install_reason_empty": "it is empty",
        "install_reason_version": "it carries a version. Install it by name only (moya install installs the latest).",
        "install_reason_charset": "it has characters a registry name cannot have",
        "install_summary_clean": "{count} package(s) checked · {elapsed}s",
        "install_summary_blocked": "{blocked} of {count} package(s) blocked · {elapsed}s",
        "install_footer": "moya install starts pip or npm with an argument list and no shell, so a name can never become a command. A blocked name is never installed.",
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
        "prompt_clean_title": "🧼 깨끗한 프롬프트 — 쓸모 있는 부분만 남기고 위험한 부분을 뺐습니다",
        "prompt_clean_summary": "뺀 것: 숨은 문자 {hidden}개 · 닮은 글자 {homoglyphs}개 교정 · HTML 주석 {comments}개 · 위험한 줄 {lines}줄",
        "prompt_clean_recheck_ok": "정화한 프롬프트를 다시 검사했더니 남은 위험 0건입니다.",
        "prompt_clean_recheck_fail": "직접 확인이 필요합니다 — 정화한 글에 아직 의심스러운 문장이 {risks}건 남아 있습니다. 붙여 넣기 전에 직접 읽어 보세요.",
        "prompt_clean_empty": "직접 확인이 필요합니다 — 위험한 부분을 빼고 나니 남은 내용이 없습니다. 전체가 사기 프롬프트였을 수 있으니 쓰지 마세요.",
        "prompt_clean_unchanged": "뺄 것이 없습니다 — 이미 깨끗한 프롬프트입니다.",
        "prompt_clean_start": "─── 깨끗한 프롬프트 (두 선 사이의 글만 복사하세요) ───",
        "prompt_clean_end": "─── 깨끗한 프롬프트 끝 ───",
        "prompt_clean_hint": "위의 깨끗한 프롬프트만 AI에 붙여 넣으면 됩니다. 검사 결과는 여기에 남습니다.",
        "why": "왜",
        "cmd_title": "moya v{version} · 모야 — 이 명령어, 실행해도 될까요?",
        "cmd_scope": "명령어 확인 중 · {lines} · {chars}자",
        "cmd_danger_title": "❌ 아직 실행하지 마세요 — 위험한 부분이 {count}곳 있습니다.",
        "cmd_danger_title_one": "❌ 아직 실행하지 마세요 — 위험한 부분이 1곳 있습니다.",
        "cmd_caution_title": "⚠️ 실행 전에 이 {count}곳을 먼저 읽어 보세요.",
        "cmd_caution_title_one": "⚠️ 실행 전에 이 1곳을 먼저 읽어 보세요.",
        "cmd_safe_title": "✅ moya가 아는 위험한 모양은 없습니다.",
        "cmd_safe_body": "moya는 배워 둔 수법만 알아봅니다. 처음 보는 스크립트는 무엇이든 할 수 있으니, 엔터를 누르기 전에 한 번은 읽어 보세요.",
        "cmd_empty": "확인할 명령어가 없습니다. AI가 준 줄을 그대로 붙여 넣어 주세요.",
        "cmd_packages_title": "이 명령어에 나오는 패키지",
        "cmd_urls_title": "이 명령어에 나오는 주소",
        "cmd_pkg_ok": "{registry}에 있습니다",
        "cmd_pkg_missing": "{registry}에 없습니다 — AI가 지어낸 이름일 가능성이 큽니다",
        "cmd_pkg_trap": "있긴 한데 함정 의심: {reasons}",
        "cmd_pkg_unknown": "확인하지 못했습니다 ({reason}) — 문제로 세지 않습니다",
        "cmd_pkg_note": "“{detail}”로 찾았습니다",
        "cmd_url_ok": "응답합니다",
        "cmd_url_dead": "응답이 없습니다 ({reason}) — 그 주소로는 아무것도 되지 않습니다",
        "cmd_url_unknown": "확인하지 못했습니다 ({reason}) — 문제는 아닙니다",
        "cmd_pkg_missing_hint": "혹시 {names} 오타 아니에요?",
        "cmd_summary": "확인할 곳 {findings} · 패키지 {packages} · 주소 {urls} · {elapsed}초",
        "cmd_summary_note": " · 이름 {n}개 다시 확인",
        "cmd_name_title": "⚠️ 명령 자체는 평범해 보이지만, 안에 나온 이름 {count}개를 다시 확인하세요.",
        "cmd_summary_safe": "위험한 모양 없음 · 패키지 {packages} · 주소 {urls} · {elapsed}초",
        "cmd_footer": "moya는 명령어를 실행하지 않았습니다. 내려받거나 설치하거나 바꾼 것은 없습니다.",
        "cmd_line": "{n}번째 줄",
        "cmd_k_remote_pipe": "남의 스크립트를 그대로 실행",
        "cmd_k_download_run": "내려받아 바로 실행",
        "cmd_k_decode_exec": "숨긴 코드를 풀어서 실행",
        "cmd_k_exfiltration": "자료가 밖으로 나감",
        "cmd_k_webhook": "자료를 받아 가는 주소",
        "cmd_k_sensitive_read": "사적인 파일을 읽음",
        "cmd_k_destructive": "되돌릴 수 없음",
        "cmd_k_shortlink": "목적지를 숨긴 주소",
        "cmd_k_hidden": "눈에 안 보이는 문자",
        "cmd_k_elevated": "관리자 권한",
        "cmd_k_inline_code": "명령 안에 적힌 코드",
        "cmd_k_truncated": "너무 길어 앞부분만 확인",
        "cmd_m_remote_pipe": "스크립트를 내려받아 그대로 실행합니다 ({detail}) — 그 스크립트는 아무도 읽지 않은 채로 돌아갑니다",
        "cmd_m_download_run": "파일을 내려받아 실행 권한을 주고 바로 실행합니다 ({detail}) — 그 사이에 파일을 열어 보는 사람이 없습니다",
        "cmd_m_decode_exec": "숨긴 글자를 풀어서 실행합니다 ({detail}) — 무엇을 하는지 나에게서 가려져 있습니다",
        "cmd_m_exfiltration": "사적인 파일을 읽어 밖으로 보냅니다 ({detail}) — 내 파일과 토큰이 이렇게 빠져나갑니다",
        "cmd_m_webhook": "자료를 받아 가는 주소입니다 ({detail}) — 빼낸 내용이 모이는 곳입니다",
        "cmd_m_sensitive_read": "이 컴퓨터에 있어야 할 파일을 읽습니다 ({detail}) — 내용이 화면·로그·다음에 붙여 넣을 글에 남습니다",
        "cmd_m_destructive": "되돌릴 수 없는 명령입니다 ({detail}) — 자료를 지우거나 덮어씁니다",
        "cmd_m_shortlink": "줄인 주소입니다 ({detail}) — 어디서 내려받는지 볼 수 없습니다",
        "cmd_m_hidden": "눈에 보이지 않는 문자 ({detail}) — 내가 보는 것과 셸이 실행하는 것이 다릅니다",
        "cmd_m_elevated": "관리자 권한을 요구합니다 ({detail}) — 여기서 실수하면 컴퓨터 전체에 영향을 줍니다",
        "cmd_m_inline_code": "명령어 안에 적힌 코드를 바로 실행합니다 ({detail}) — 읽어야 무엇을 하는지 알 수 있습니다",
        "cmd_m_truncated": "명령어가 {detail}자라서 moya는 앞부분만 읽었습니다",
        "cmd_a_remote_pipe": "먼저 내려받아 읽어 보세요. 주소를 브라우저로 열거나 `curl -O`로 받아 파일을 열면 됩니다. 그래도 실행해야 한다면 읽은 파일을 직접 실행하고, `| bash` 형태로는 실행하지 마세요.",
        "cmd_a_download_run": "내려받은 파일을 실행하기 전에 열어 보세요. 읽어도 모르겠으면 AI에게 한 줄씩 설명해 달라고 하세요.",
        "cmd_a_decode_exec": "실행하지 마세요. 같은 일을 읽을 수 있는 평범한 코드로 달라고 하세요. 인코딩된 글은 읽어서 확인할 수 없습니다.",
        "cmd_a_exfiltration": "실행하지 마세요. 다른 일에 필요한 명령이면 사적인 파일을 읽는 부분과 밖으로 보내는 부분을 지우세요.",
        "cmd_a_webhook": "실행하지 마세요. 웹훅·터널 주소가 나오는 명령은 내 자료가 밖으로 나가는 경우에만 필요합니다.",
        "cmd_a_sensitive_read": "이 값이 왜 필요한지 물어보고, 직접 파일을 열어 확인하세요. 명령어가 `.env`나 SSH 키를 통째로 볼 이유는 없습니다.",
        "cmd_a_destructive": "엔터 전에 경로를 두 번 확인하고, `-f`는 빼세요. 경로가 `/`, `~`, `*`라면 아예 실행하지 마세요.",
        "cmd_a_shortlink": "줄인 주소 말고 진짜 주소를 받아 브라우저에서 먼저 열어 보세요.",
        "cmd_a_hidden": "그 줄을 다시 입력해 보이지 않는 문자를 지우세요. 눈에 보이는 것만 다시 쳐도 됩니다.",
        "cmd_a_elevated": "왜 관리자 권한이 필요한지 모르겠으면 `sudo`를 빼고 실행하세요. 비밀번호를 물으면 무엇을 하는지 먼저 물어보세요.",
        "cmd_a_inline_code": "그 코드를 읽을 수 있는 파일로 만들어 달라고 하고, 파일을 확인한 뒤 실행하세요.",
        "cmd_a_truncated": "길게 붙은 명령은 나눠서 확인하세요. 끝부분에 뭔가 숨겨져 있는 경우가 많습니다.",
        "trap_new": "{detail}일 전에 처음 올라옴",
        "trap_new_today": "오늘 처음 올라옴",
        "trap_new_one": "1일 전에 처음 올라옴",
        "trap_sparse": "배포 버전이 하나뿐이고 저장소도 홈페이지도 없음",
        "trap_hooks": "설치할 때 자동으로 도는 스크립트({detail})가 있음",
        "trap_lookalike": "유명 패키지 이름을 흉내 냄({detail})",
        "trap_placeholder": "npm에 이름만 잡아 둔 빈 자리, 안에 든 패키지가 없음",
        "trap_deprecated": "더 이상 관리되지 않는다고 표시됨",
        "install_ecosystem_unknown": "moya: “{name}” 생태계는 없습니다. pypi나 npm 중에서 고르세요.",
        "install_empty": "설치할 패키지 이름이 없습니다. 예: moya install requests",
        "install_title": "moya v{version} · 모야 — 안전 설치",
        "install_scope": "생태계 {ecosystem} · 패키지 {count}개",
        "install_status_safe": "✅ {name} — {registry}에 있습니다",
        "install_status_note": "✅ {name} — {registry}에 있습니다 ({reasons})",
        "install_status_trap": "{name} — 있긴 한데 함정 의심: {reasons}",
        "install_status_missing": "{name} — {registry}에 없습니다. AI가 지어낸 이름일 가능성이 큽니다",
        "install_status_unknown": "{name} — 확인하지 못했습니다 ({reason}). 막지는 않지만 확인 없이 설치하는 셈입니다",
        "install_blocked": "👉 설치하지 않았습니다. 없는 이름 {missing}개, 함정 의심 {traps}개입니다.",
        "install_blocked_missing": "👉 설치하지 않았습니다. 없는 이름이 {missing}개입니다.",
        "install_blocked_trap": "👉 설치하지 않았습니다. 함정 의심 이름이 {traps}개입니다.",
        "install_force": "⚠️ --force: 의심스러운 이름 {count}개도 그대로 설치합니다. 직접 선택하신 것입니다.",
        "install_dry_run": "👉 예행 실행입니다 — 아무것도 설치하지 않았습니다. --dry-run을 빼면 이 명령이 실행됩니다: {command}",
        "install_running": "👉 {tool}로 설치합니다: {command}",
        "install_done": "✅ {tool}가 코드 {code}로 끝났습니다. 다른 것은 바뀌지 않았습니다.",
        "install_failed": "❌ {tool}가 코드 {code}로 실패했습니다. 위에 나온 메시지를 읽어 보세요.",
        "install_no_tool": "❌ {tool}가 없어서 아무것도 설치하지 않았습니다. {hint}",
        "install_no_pip": "먼저 pip를 준비하세요(python -m ensurepip). 가상환경을 쓰는 편이 더 안전합니다.",
        "install_no_npm": "먼저 Node.js를 설치한 뒤 다시 실행하세요.",
        "install_invalid_title": "⛔ 패키지 이름이 아니라서 아무것도 설치하지 않았습니다:",
        "install_invalid": "  ⛔ {name} — {reason}",
        "install_reason_dash": "“-”로 시작합니다. 명령줄 옵션을 쓰는 방식입니다",
        "install_reason_space": "공백이 들어 있습니다",
        "install_reason_shell": "셸에서 특별한 뜻을 가지는 문자(; | & $ ` > < * ? ! 등)가 들어 있습니다",
        "install_reason_path": "패키지 이름이 아니라 경로입니다",
        "install_reason_long": "패키지 이름보다 깁니다",
        "install_reason_empty": "비어 있습니다",
        "install_reason_version": "버전이 붙어 있습니다. 이름만 적어 주세요(moya install은 최신 버전을 설치합니다)",
        "install_reason_charset": "레지스트리 이름에 쓸 수 없는 문자가 들어 있습니다",
        "install_summary_clean": "패키지 {count}개 확인 · {elapsed}초",
        "install_summary_blocked": "패키지 {count}개 중 {blocked}개 차단 · {elapsed}초",
        "install_footer": "moya install은 셸을 거치지 않고 pip·npm에 이름 목록을 그대로 넘깁니다. 그래서 이름이 명령어로 바뀌지 않습니다. 차단된 이름은 설치되지 않습니다.",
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


def trap_message(lang: str, signal) -> str:
    """One trap signal as a plain-language reason (``5 days ago``, ``postinstall``)."""

    code = getattr(signal, "code", "")
    detail = getattr(signal, "detail", "") or ""
    if code == "new":
        # "first published 0 days ago" is not a sentence anyone writes.
        if detail == "0":
            return text(lang, "trap_new_today")
        if detail == "1":
            return text(lang, "trap_new_one")
    return text(lang, f"trap_{code}", detail=detail)


def reasons_message(lang: str, signals) -> str:
    """All reasons for one verdict, joined the way a report reads them."""

    parts = [trap_message(lang, signal) for signal in signals]
    return " · ".join(part for part in parts if part)


def line_count(lang: str, count: int) -> str:
    """``3 lines`` / ``3줄`` — small thing, but beginners read this."""

    if lang == "ko":
        return f"{count}줄"
    return f"{count} line" if count == 1 else f"{count} lines"


def risk_count(lang: str, count: int) -> str:
    if lang == "ko":
        return f"위험 {count}건"
    return f"{count} risk" if count == 1 else f"{count} risks"
