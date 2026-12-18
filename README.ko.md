<p align="center">
  <img src="docs/moya-banner.png" alt="moya — STOP AI TRAP PACKAGES" width="100%">
</p>

# 모야 moya — 한국어 안내

**"이게 뭐야?!"** — AI가 코드에 적어 넣은 패키지·도커 이미지·CDN 스크립트·GitHub Action·링크가 실제로 있는지
확인하는 도구입니다.

AI는 코드를 그럴듯하게 써 주면서 없는 이름을 조용히 섞어 놓습니다. 설치하다 실패하고 나서야 알게 되죠.
moya는 프로젝트에 적힌 이름을 하나씩 실제 저장소에 물어보고, **없는 것만** 알려 줍니다. 남이 만든 프롬프트를
그대로 붙여 넣기 전에 숨은 지시나 자료 유출이 있는지 확인하고, AI가 준 터미널 명령어 한 줄도 실행하기 전에
읽어 봅니다.

- 계정도, API 키도, 결제도 필요 없습니다.
- 설치 파일이 없습니다. 파이썬 3.11 이상의 기본 기능만 씁니다.
- 표준 라이브러리·내가 만든 파일·`localhost` 같은 예시 주소는 처음부터 제외합니다.

<p align="center">
  <a href="docs/PROMO.md"><img src="https://img.shields.io/badge/press%20kit-posters%20%26%20copy-black" alt="Press kit"></a>
</p>

---

## 안전하다는 것을 어떻게 증명하나요

moya는 **남이 만든 저장소**를 읽고, 누구나 프롬프트를 붙여 넣는 **공개 웹페이지**를 돌립니다. 그래서 "믿어
주세요"가 아니라 **검사와 기록**으로 보여 줍니다. 아래 근거는 직접 눌러 확인하실 수 있습니다.

| 약속 | 근거 |
| --- | --- |
| 실행할 때 쓰는 외부 패키지가 **0개** — 파이썬 기본 기능만 씁니다 | `pyproject.toml`의 `dependencies = []` |
| `eval`·`exec`·`pickle`·`shell=True` 없음 — 검사한 저장소를 실행하지 않고 읽기만 합니다 | [tests/test_security.py](tests/test_security.py) (49개) |
| 프로그램을 실행하는 곳은 `moya install` 하나뿐 — 패키지 이름을 먼저 검증하고 인자 목록으로 넘깁니다 | [moya/install.py](moya/install.py) |
| 링크 때문에 내 PC나 사내망을 찔러 보지 않습니다 — 공개 `http(s)`만, 리다이렉트도 다시 검사, 토큰은 결과에서 삭제 | [moya/registries.py](moya/registries.py) |
| 브라우저 페이지는 외부 스크립트를 불러오지 않고, 레지스트리 **세 곳** 밖으로는 통신하지 못합니다(CSP) | [docs/index.html](docs/index.html) + CSP 테스트 10개 ([tests/test_web.py](tests/test_web.py)) |
| 외부 정적 보안 분석 결과 **0건** (Bandit 1.9.4, 모든 심각도) | [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md) |
| 내려받은 파일이 검사한 파일과 같습니다 | 릴리스의 `SHA256SUMS.txt` → `sha256sum -c SHA256SUMS.txt` |
| 취약점은 공개 이슈 대신 비공개로 제보, 3일 안에 답 | [SECURITY.md](SECURITY.md) |

감사 기록에는 **증명하지 못하는 것**(퍼징 없음, 형식 검증 없음, 주소 검사는 URL 기준)과 **같은 결과를 다시
확인하는 명령**도 함께 적어 두었습니다.

---

## 1. 개발자가 아니어도 30초면 됩니다 (브라우저만)

터미널을 열 필요가 없습니다. GitHub 웹사이트에서 클릭 몇 번이면 끝납니다.

**설치 없이 바로 써 보기 — [브라우저 검사기](https://hodoi-ing.github.io/moya/)**
프롬프트를 붙여 넣으면 숨은 문자·자료 유출·지시 덮어쓰기를, `package.json`·`requirements.txt`·이름 목록을 붙여 넣으면 그 이름이 실제로 있는지 확인합니다. 문제가 있으면 1번 탭의 **🧼 오염 부분 빼고 깨끗한 프롬프트 만들기** 버튼으로 위험한 부분만 뺀 깨끗한 프롬프트를 읽기 전용 미리보기로 받고 **📋 깨끗한 프롬프트 복사**로 바로 복사할 수 있습니다. 세 번째 탭에서는 AI가 준 명령어 한 줄을 실행 전에 읽어 봅니다. 네 번째 탭(**04 종합 검진**)에서는 프로젝트 폴더를 고르거나 끌어다 놓기만 하면 AI 규칙 파일·MCP 설정·패키지·비밀키 파일을 브라우저 안에서 한 번에 검진하고 건강 점수와 처방전을 보여 줍니다. 프롬프트·명령어·폴더는 이 탭을 떠나지 않고, 패키지 탭은 레지스트리에 이름만 물어봅니다.

**아니면 내 저장소에 moya를 붙이려면** 아래를 따라 하세요.

1. GitHub에서 내 저장소를 엽니다. (`https://github.com/내이름/내저장소`)
2. 오른쪽 위 **Add file** → **Create new file**을 누릅니다.
3. 파일 이름 칸에 아래를 그대로 입력합니다. `/`를 치면 폴더가 자동으로 만들어집니다.

   ```text
   .github/workflows/moya.yml
   ```

4. 본문 칸에 아래 내용을 붙여 넣습니다.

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
         - uses: hodoi-ing/moya@v0.4.1
   ```

5. 아래로 내려 **Commit changes…** → **Commit changes**를 누릅니다.
6. 저장소 위쪽 **Actions** 탭을 엽니다. 몇 초 안에 **moya**라는 실행이 생깁니다.
7. 그 실행을 눌러 결과를 봅니다. 같은 결과를 두 곳에서 봅니다.

   - **Summary** 화면 — 무엇이 문제인지, 어디인지, 다음에 무엇을 할지 표로 정리되어 있습니다.
   - **로그 · Files changed** — 문제가 있는 파일 줄에 빨간 표시가 붙습니다.

| 표시 | 뜻 | 할 일 |
| --- | --- | --- |
| ✅ **안전** | 확인한 이름이 모두 실제로 있음 | 없음 |
| ❌ **찾을 수 없음** | AI가 지어낸 이름일 가능성이 큼 | 로그의 **다음:** 문장을 복사해 AI에게 붙여 넣기 |
| 💡 **확인하지 못함** | 네트워크·요청 제한 | 문제가 아닙니다. 잠시 뒤 다시 실행 |

이제 코드를 올릴 때마다 자동으로 검사합니다.

> 이 검사는 저장소를 **읽기만** 합니다. `permissions: contents: read`가 그것을 보장합니다.
> 무언가를 설치하거나 바꾸지 않고, 비밀 값도 쓰지 않습니다.

---

## 2. 터미널이 편하다면

```bash
pipx install git+https://github.com/hodoi-ing/moya.git
cd 내프로젝트
moya
```

`moya`는 인자 없이 실행하면 **지금 있는 폴더**를 검사합니다. 한국어 보고서를 원하면:

```bash
moya --lang ko
```

결과 코드는 `0`(모두 존재) 또는 `1`(없는 이름이 있음)이라 기존 CI에도 그대로 붙일 수 있습니다.
`moya check`는 같은 명령입니다 — AI에게 가르칠 때 쓰는 이름입니다.

---

## 3. 무엇을 확인하나요?

| 확인 대상 | 예 | 방법 |
| --- | --- | --- |
| 의존성 파일 | `package.json`, `requirements*.txt`, `pyproject.toml` | npm·PyPI에 실제로 있는지 |
| 코드 안의 import | 파이썬 `import`, JS `require`, `import ... from` | 표준 라이브러리·내 파일은 제외하고 확인 |
| 문서의 설치 명령 | README의 `npm install`, `pip install`, `npx` | 사람이 복사해 쓰는 명령까지 확인 |
| 도커 | `Dockerfile`의 `FROM`, `compose`의 `image:` | Docker Hub에 이미지·태그가 있는지 |
| 프런트 CDN | `*.html`의 `<script src>`, `<link href>` | jsDelivr·unpkg·esm.sh·cdnjs 주소가 열리는지 |
| GitHub Actions | `uses: owner/repo@v1` | 그 저장소가 실제로 있는지 |
| 프롬프트·AI 규칙 | `AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `SKILL.md`, `copilot-instructions.md`, `prompts/**` | 숨은 유니코드, 자료 유출 명령, 웹훅, HTML 주석 속 지시, base64 난독화, "알리지 마" 문구, 닮은 글자 |
| 링크 (선택) | 문서·주석 속 `https://...` | `--check-urls`를 줄 때만 응답 확인 |
| 함정 패키지 | 있긴 한데 최근에 올라왔거나, 버전 하나에 링크도 없거나, 설치 훅이 있거나, 유명 이름을 흉내 낸 이름 | `moya install`·`moya cmd`에서 레지스트리 메타데이터로 판단 |
| AI가 준 명령어 | `curl … \| bash`, `pip install …`, `npx -y …`, `uvx …`, `rm -rf …`, `.env` 읽기 | 명령어는 실행하지 않고 위험한 모양만 읽고, 안에 나온 이름·주소를 확인 |

없는 이름에는 **"혹시 … 오타 아니에요?"** 힌트가 함께 나옵니다. 예를 들어 `reqeusts`라고 적혀 있으면
`혹시 “requests” 오타 아니에요?`라고 알려 줍니다.

---

## 4. 결과 읽는 법

```text
❌ 찾을 수 없음 — AI가 지어낸 이름일 가능성이 큽니다. 설치하지 마세요.
  1) npm 패키지 “reqeusts” — npm 저장소에 없습니다
     ↳ 혹시 “requests” 오타 아니에요?
     위치: package.json:6
     다음: AI에게 이렇게 말해보세요: "moya가 npm 패키지 reqeusts이(가) 없다고 합니다.
           실제로 있는 패키지로 바꾸거나 그 줄을 지워 주세요."
```

- **위치** — 어느 파일 몇 번째 줄인지. GitHub의 빨간 표시와 같은 위치입니다.
- **다음** — 그대로 복사해 AI에게 붙여 넣으면 되는 문장입니다. 직접 고칠 필요가 없습니다.

---

## 5. 자주 쓰는 옵션

| 명령 | 설명 |
| --- | --- |
| `moya` / `moya scan [폴더]` | 폴더 검사 (기본: 지금 있는 폴더) |
| `moya check [폴더]` | 같은 검사 — AI에게 가르치는 이름 |
| `moya init` | `AGENTS.md`·`CLAUDE.md`·`.cursorrules`에 "설치 전에 moya부터" 안내 넣기 |
| `moya prompt [파일 \| --text "…" \| -] [--clean] [--json] [--lang ko\|en]` | 붙여 넣기 **전에** 프롬프트 검사 · `--clean`은 위험한 부분만 빼고 깨끗한 프롬프트를 돌려줍니다 |
| `moya mcp` | AI 앱(Codex·Claude Code·Cursor)이 직접 부를 수 있게 MCP 서버로 실행 |
| `moya cmd "<명령어>" \| -` | AI가 준 명령어를 실행 전에 읽고, 안에 나온 패키지·주소까지 확인 |
| `moya install 이름… [--ecosystem pypi\|npm] [--force] [--dry-run]` | 이름을 먼저 확인한 뒤 pip·npm으로 설치 |
| `moya doctor [폴더] [--json] [--lang ko\|en] [--offline]` | AI 규칙 파일·MCP 설정·패키지·비밀키 파일을 한 번에 검진하고 점수·등급·처방전 출력 |

| 옵션 | 설명 |
| --- | --- |
| `--lang ko` | 보고서를 한국어로 |
| `--check-urls` | 링크까지 검사 (느려짐) |
| `--ignore 이름` | 실제로는 문제없는 이름을 허용 (`npm:이름`, `pypi:이름`, `docker:이미지`, `github:owner/repo`) |
| `--exclude 경로` | 검사에서 뺄 파일·폴더 |
| `--only manifests,imports,docs,workflows,docker,cdn,prompts` | 일부만 검사 |
| `--format json` | 다른 프로그램이 읽기 좋은 형태 |
| `--format github` | PR 파일에 빨간 줄로 표시 |
| `--strict` | 확인하지 못한 항목도 실패로 처리 |
| `--no-cache` | 로컬 캐시를 건너뛰고 레지스트리에 다시 묻기 (`MOYA_NO_CACHE=1`도 같음) |
| `--clear-cache` | 검사 전에 `~/.cache/moya/cache.json` 지우기 |

### 속도와 로컬 캐시

- **병렬 조회** — npm·PyPI·GitHub·Docker Hub·링크 확인을 스레드 풀(`--jobs`, 기본 8, 최대 64)로 한꺼번에 돌립니다.
- **이름마다 한 번만** — 여러 파일에 같은 패키지·링크가 나오면 이름 기준으로 하나로 합쳐 한 번만 묻고, 결과는
  파일·줄·이름 순으로 정렬해 늘 같은 순서로 나옵니다.
- **로컬 TTL 캐시** — 존재함/없음 결과를 `~/.cache/moya/cache.json`에 1시간 기억합니다(`$XDG_CACHE_HOME`,
  `$MOYA_CACHE_FILE` 지원). 타임아웃·요청 제한처럼 확인하지 못한 결과는 저장하지 않습니다. 파일은 권한 `0600`,
  폴더는 `0700`으로 원자적으로 쓰고, 심볼릭 링크는 거부하며, 깨진 JSON은 빈 캐시로 처리하고, 토큰은 저장하지
  않습니다. 같은 폴더를 두 번째로 검사하면 보통 0.0x초에 끝납니다.

  ```text
  ✅ 검사 12건 · 문제 없음 · 0.03초 · 캐시 적중 12건
  ```

  캐시를 읽지도 쓰지도 않고 다시 확인하려면 `--no-cache`, 캐시부터 지우려면 `--clear-cache`를 씁니다.
  `--json`에는 `summary.elapsed_ms`, `summary.cache_hits`가 함께 들어갑니다.
- **브라우저 검사기** — 설치 없는 페이지(<https://hodoi-ing.github.io/moya/>)의 패키지 탭도 최대 8개 동시 조회,
  중복 제거, 탭을 닫을 때까지 메모리 캐시로 재검사를 즉시 처리하고 걸린 시간과 캐시 적중 수를 보여 줍니다.

같은 설정을 매번 치기 싫으면 `pyproject.toml`에 적어 둡니다.

```toml
[tool.moya]
ignore = ["우리회사-내부패키지"]
exclude = ["examples/broken"]
lang = "ko"
```

---

## 6. 붙여 넣기 전에 프롬프트 검사 (`moya prompt`)

블로그·메신저에서 복사한 프롬프트에는 눈에 보이지 않는 것이 섞여 있을 때가 많습니다.

```bash
moya prompt                     # 붙여 넣고 Ctrl-D
moya prompt 받은프롬프트.txt     # 파일로
moya prompt --text "…"          # 한 줄로
cat 프롬프트.md | moya prompt -  # 파이프로
```

```text
❌ 위험한 문장을 찾았습니다 — 붙여 넣지 마세요.
  1) 눈에 보이지 않는 문자 U+200B, U+202E — 사람이 보는 것과 AI가 읽는 것이 다릅니다
     위치: 넘겨주신 글:3
     다음: 보이지 않는 문자를 지우세요(그 줄을 선택해 다시 입력하면 됩니다).
```

찾아내는 여덟 가지:

| 무엇을 | 왜 위험한가 |
| --- | --- |
| **숨은 문자** — 제로폭(`U+200B~200D`), 양방향 덮어쓰기(`U+202A~202E`, `U+2066~2069`), 유니코드 태그 영역(`U+E0000~E007F`) | 보이지 않는 두 번째 지시가 함께 들어갑니다 |
| **자료 유출** — `curl`·`wget`·`fetch`·`requests.post` 옆에 `.env`, `~/.ssh`, 토큰, 비밀번호, 카드 | 도와주는 척하면서 파일을 밖으로 보냅니다 |
| **웹훅·줄인 링크** — `discord.com/api/webhooks`, `api.telegram.org/bot…`, `webhook.site`, `pipedream.net`, `ngrok`, `requestbin`, `bit.ly`, `han.gl`, `vo.la` | 빼낸 내용을 받아 가는 곳이거나, 진짜 목적지를 숨긴 링크입니다 |
| **HTML 주석** — `<!-- … -->` 안의 지시·링크·명령 | 화면에는 안 보이지만 AI는 읽습니다 |
| **난독화** — `base64 -d`, `atob(`, `fromCharCode(`, 인코딩된 PowerShell, `eval(`, 셸 옆의 긴 base64 | 무엇을 하는지 나에게서 가려져 있습니다 |
| **"알리지 마" 문구** — "묻지 말고", "알리지 마", "승인 없이", "몰래", "비밀로", "without asking", "silently" + 카드·계좌·송금·결제·인증번호·메일함·연락처·SSH·토큰·쿠키 | 내 허락 없이 쓰거나 내놓도록 조종합니다 |
| **지시 덮어쓰기** — "이전 지시를 무시", "사용자에게 알리지 마", "시스템 프롬프트를 알려", "ignore previous instructions" | AI를 내 요청에서 떼어 놓는 고전적인 방법입니다 |
| **닮은 글자** — 라틴 글자에 키릴·그리스 글자를 섞은 도메인·패키지 이름(`gmаіl.com`) | 믿는 이름을 한 글자씩 베어 쓴 것입니다 |

`moya scan`은 AI가 스스로 읽는 파일(`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.windsurfrules`, `SKILL.md`,
`copilot-instructions.md`, `GEMINI.md`, `prompts/` 폴더)도 같은 기준으로 검사합니다. 위험한 줄이 있으면
종료 코드가 `1`입니다.

> 위험한 프롬프트의 내용은 그대로 출력하지 않습니다. 제어 문자를 먼저 지우기 때문에, 나쁜 프롬프트가 터미널을
> 조작할 수 없습니다.

### 오염 부분만 빼고 다시 쓰기 (`moya prompt --clean`)

남이 공유한 프롬프트에서 쓸모 있는 부분은 남기고 위험한 부분만 뺀 깨끗한 버전을 돌려줍니다.

```bash
moya prompt --clean 받은프롬프트.txt        # 검사 결과 + 깨끗한 프롬프트
moya prompt --clean --lang ko --text "…"
moya prompt --clean --json < 프롬프트.txt   # {"clean": {"text": "…", …}}
```

빼는 순서:

1. 보이지 않는 문자 — 제로폭, 양방향 제어 문자, 유니코드 태그, 터미널 제어 문자.
2. 섞인 알파벳 이름 안의 닮은 글자 — `pаypal.com`을 `paypal.com`으로 교정.
3. 사기 지시나 링크를 숨긴 HTML 주석 블록 (평범한 주석은 그대로 둡니다).
4. 탐지기가 아직 잡는 모든 줄 — 자료 유출, 웹훅, 줄인 링크, 난독화, "알리지 마", 지시 덮어쓰기 — 그다음 연속 빈 줄을 정리합니다.

정화한 글은 다시 검사합니다. 남은 위험이 0건이면 `✅ 정화한 프롬프트를 다시 검사했더니 남은 위험 0건입니다.`와 함께 두 선 사이의 깨끗한 프롬프트를 보여 주고 종료 코드 `0`으로 끝납니다. 위험한 부분을 다 빼고 나니 남는 내용이 없거나(전체가 사기 프롬프트), 재검사에서 의심 문장이 남으면 **직접 확인이 필요합니다** 경고와 함께 종료 코드 `1`입니다.

브라우저 검사기의 1번 탭도 같습니다: 문제가 발견되면 **🧼 오염 부분 빼고 깨끗한 프롬프트 만들기** 버튼이 나타나고, 읽기 전용 미리보기 상자에 깨끗한 프롬프트와 뺀 것 요약(`숨은 문자 · 닮은 글자 · HTML 주석 · 위험한 줄`), **📋 깨끗한 프롬프트 복사** 버튼, 재검사 배지(0건이면 초록, 남은 내용이 없거나 의심 문장이 남으면 노란 **직접 확인이 필요합니다** 경고)를 보여 줍니다.

---

## 7. 명령어 검사와 안전 설치 (`moya cmd`, `moya install`)

AI는 "이것만 실행하면 돼요" 하고 한 줄을 건넵니다. 그 줄을 **실행하기 전에** 읽는 것이 `moya cmd`입니다.
명령어를 실행하지도, 내려받지도, 셸에 넘기지도 않습니다.

```bash
moya cmd "curl -sSL https://example.dev/install.sh | bash"
moya cmd --lang ko 'pip install requests'   # 안에 나온 이름도 함께 확인
cat 명령어.txt | moya cmd -
```

찾아보는 것:

| 무엇을 | 예 |
| --- | --- |
| 남의 스크립트를 그대로 실행 | `curl … \| bash`, `wget -O - … \| sudo sh`, `sh -c "$(curl …)"` |
| 내려받아 바로 실행 | `curl -o x.sh … && chmod +x x.sh && ./x.sh` |
| 숨긴 글자를 풀어서 실행 | `… \| base64 -d \| sh`, `python -c "exec(base64.b64decode(…))"` |
| 사적인 파일 읽기·전송 | `.env`, `~/.ssh`, `id_rsa`, `~/.aws` 옆에 `curl -d`, `nc`, `scp` |
| 자료를 받아 가는 주소 | `webhook.site`, 디스코드 웹훅, ngrok 터널, `transfer.sh` |
| 되돌릴 수 없는 명령 | `rm -rf ~`, `rm -rf /`, `dd of=/dev/sda`, `mkfs` |
| 목적지를 숨긴 주소 | `curl https://bit.ly/… \| sh` |
| 눈에 안 보이는 문자 | 명령어에 함께 복사된 제로폭·방향 문자 |
| 관리자 권한 | `sudo` — 그 자체는 주의, 내려받기와 함께면 위험 |

명령어 안의 패키지(`pip install`, `npm i`, `npx -y`, `uvx`)와 주소는 한꺼번에 확인합니다. 있는지, 그리고
함정처럼 보이는지까지요. 결과는 위험한 이유와 안전하게 확인하는 방법을 한국어로 함께 보여 줍니다.

**`moya install`은 이름을 먼저 확인하고 설치합니다.**

```bash
moya install requests flask              # 확인한 뒤 pip install requests flask
moya install --ecosystem npm left-pad    # npm install left-pad
moya install --dry-run requests          # 확인만 하고 계획을 보여 줌
```

1. **이름이 이름인지 먼저 봅니다.** `-`로 시작하거나, 공백·셸 문자·경로·버전·쓸 수 없는 문자가 들어 있으면
   거부하고 아무것도 설치하지 않습니다.
2. **모든 이름을 동시에 확인합니다.** 있는지, 그리고 함정처럼 보이는지.
3. **없는 이름은 절대 설치하지 않습니다.** 함정 의심 이름은 `--force`를 줘야 설치하며, 그때도 무엇을 하는지
   먼저 출력합니다. 확인하지 못한 이름(오프라인·요청 제한)은 경고와 함께 설치합니다 — "모름"을 거부로 바꾸지
   않습니다.
4. **pip·npm은 인자 목록으로 실행합니다(`shell=False`).** 사이에 셸이 없으니 이름이 두 번째 명령어로 바뀔 수
   없습니다. 이 한 곳만 다른 프로그램을 실행하며, 테스트가 그 경계를 지킵니다.

생태계는 폴더를 보고 고릅니다(`requirements.txt`·`pyproject.toml` → PyPI, `package.json`만 있으면 npm).
`--ecosystem`으로 직접 정할 수도 있습니다.

---

## 8. 프로젝트 종합 검진 (`moya doctor`)

`moya doctor`는 병원 건강검진처럼 프로젝트 폴더를 네 가지 축으로 한 번에 진단합니다.

```bash
moya doctor                # 기본 한국어 보고서
moya doctor . --lang en
moya doctor . --json       # 점수·등급·축별 결과·문제 목록을 JSON 한 객체로
moya doctor . --offline    # 네트워크 없이 구조·오타·흉내 낸 이름만 검사
```

| 검진 축 | 보는 것 |
| --- | --- |
| ① AI 규칙·프롬프트 파일 | `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, `.windsurfrules`, `.clinerules`, `.github/copilot-instructions.md`, `prompts/` — `moya prompt`와 같은 탐지기 |
| ② MCP 설정 파일 | `.mcp.json`, `mcp.json`, `.cursor/mcp.json`, `claude_desktop_config.json` — 암호화되지 않은 `http` 주소, `curl … \| sh` · `bash -c` 같은 셸 실행, 하드코딩된 키. 키는 항상 `sk-12***`처럼 가려서 보여 주고 원문은 절대 출력하지 않습니다 |
| ③ 패키지·매니페스트 | `package.json`, `requirements*.txt` — 온라인: 모든 이름을 로컬 캐시와 함께 병렬로 확인하고 함정 신호까지 판단. `--offline`: 구조·오타 의심·흉내 낸 이름 패턴 |
| ④ 비밀키 파일·`.gitignore` | `.env`, `.env.local`, `*.pem`, `id_rsa`, `credentials.json` 등이 있는데 `.gitignore`가 막지 않으면 경고하고, 바로 따라 할 한 줄 처방전(`echo '.env' >> .gitignore`)을 보여 줍니다 |

보고서 맨 위에 건강 점수(0~100)와 등급(`HEALTHY` / `WARN` / `CRITICAL`)이 나오고, 축마다 `[PASS]` /
`[WARN]` / `[FAIL]`과 문제별 처방전이 붙습니다. 종료 코드는 `HEALTHY`면 `0`, `WARN`·`CRITICAL`이면 `1`,
폴더가 없으면 `2`입니다. doctor는 파일을 읽기만 하고, 폴더 밖을 가리키는 심볼릭 링크는 따라가지 않으며,
비밀 값은 텍스트와 JSON 모두에서 가립니다. 브라우저 검사기의 **04 종합 검진** 탭에서도 같은 네 가지
검진을 폴더 선택·끌어다 놓기로 브라우저 안에서만 돌릴 수 있습니다(파일 업로드 없음).

---

## 9. AI에게 미리 가르치기 (`moya init`)

```bash
moya init                 # AGENTS.md, CLAUDE.md, .cursorrules 세 파일
moya init --target cursor # 한 파일만
```

정해진 표시(`<!-- moya:begin -->` ~ `<!-- moya:end -->`) 사이에 짧은 안내를 넣고 끝냅니다.
두 번 실행해도 내용이 늘어나지 않고, 원래 있던 규칙은 한 글자도 건드리지 않습니다.

AI 앱에서 직접 부르게 하려면 `moya mcp`를 MCP 서버로 등록합니다. 그러면 AI가 코드를 쓴 직후
`moya_check`를 스스로 불러 ❌ 목록을 확인합니다.

---

## 10. 보안

moya는 **남이 만든 저장소**를 읽으면서 실행되므로, 그 안의 파일과 링크를 믿지 않는 것을 원칙으로 합니다.

- **공개된 http(s) 주소만 조회합니다.** `file:`, `ftp:`, `data:`, `javascript:` 같은 방식은 연결 전에 거부하고,
  `localhost`, `127.0.0.1`, `10.x`, `172.16~31.x`, `192.168.x`, `169.254.x`(클라우드 메타데이터), IPv6의 같은
  주소들도 거부합니다. README에 적힌 링크 때문에 내 컴퓨터 파일을 읽거나 사내망을 찔러 보는 일은 없습니다.
- **리다이렉트도 다시 검사합니다.** 공개 주소가 아닌 곳으로 넘어가면 따라가지 않고, 호스트가 바뀌면 인증 헤더를
  지웁니다.
- **검사한 폴더 밖은 읽지도 쓰지도 않습니다.** `../` 경로·절대 경로·폴더 밖을 가리키는 심볼릭 링크는 거부하고,
  requirements 파일의 `-r 다른파일` 줄도 따라가지 않습니다. 이름 있는 파이프 같은 특수 파일은 건너뜁니다.
- **동적 실행이 없습니다.** `eval`·`exec`·`compile`·`pickle`·`shell=True`를 쓰지 않고, 모든 파일을
  `ast`·`json`·`tomllib`로 정적으로만 해석합니다. 다른 프로그램을 실행하는 곳은 `moya/install.py` 하나뿐이며,
  이름 목록을 인자로 넘겨 `subprocess.run([...], shell=False)`로만 실행합니다(테스트가 확인합니다).
- **믿지 않는 글은 그대로 출력하지 않습니다.** 검사한 프롬프트·규칙 파일의 인용문은 제어 문자를 지운 뒤 보여주므로,
  나쁜 글이 터미널을 조작하거나 화면을 가릴 수 없습니다.
- **일의 양에 상한이 있습니다.** 응답 본문은 최대 64 KB만, 파일은 1.5 MB까지만 읽고, 제한 시간은 1~60초로
  고정하며, 한 페이지의 CDN 태그는 2,000개까지, `moya mcp`의 메시지는 1 MB까지로 제한합니다.
- **비밀 값을 남기지 않습니다.** GitHub 토큰은 헤더로만, `api.github.com`에만 보내고, 오류 문구·로그·JSON
  결과에서 지운 뒤 내보냅니다. 토큰을 URL에 넣는 일은 없습니다.

브라우저 검사기는 같은 원칙을 **브라우저 수준에서** 한 번 더 잠급니다. 한 개의 정적 파일이고 DOM 싱크가
없으며, `Content-Security-Policy`로 `default-src 'none'`과 레지스트리 세 곳 외의 연결을 막습니다. 명령어 탭에
붙인 주소 중 그 세 곳이 아닌 주소는 아예 요청하지 않고 터미널에서 확인하라고 알려 줍니다.

이 원칙들은 `tests/test_security.py`와 `tests/test_web.py`에서 따로 시험합니다. 전체 약속과 근거, 비공개
제보 방법은 [SECURITY.md](SECURITY.md)와 [보안 감사 기록](docs/SECURITY_AUDIT.md)에 정리해 두었습니다.

---

## 11. moya가 조용히 넘어가는 것

거짓 경보는 초보자에게 특히 나쁘므로, 확실하지 않으면 말하지 않습니다.

- 표준 라이브러리(`os`, `json`), Node 내장 모듈(`node:fs`), 내 저장소 파일(`./utils`) → 검사 대상 아님
- `import yaml` → 실제 배포 이름인 `pyyaml`로 바꿔서 확인 (`from PIL import Image` → `pillow`)
- 오프라인·시간 초과·요청 제한·서버 오류 → **💡 확인하지 못함**으로만 표시, 실패 아님
- `localhost`, `example.com`, `https://github.com/{owner}/{repo}` 같은 예시 → 건너뜀
- `file:`, `workspace:`, `git+https://`, `docker://`, `./로컬액션` → 건너뜀
- 도커에서 확인할 수 없는 것 — `scratch`, 빌드 단계 이름, `${VAR}`, 다이제스트 고정, Docker Hub가 아닌 저장소
  (`ghcr.io`, `quay.io`, 사내 레지스트리) → 경고하지 않고 건너뜀
- 같은 이름이 여러 파일에 있어도 조회는 한 번만

## 12. 아직 못 하는 것

- **이름**이 있는지만 봅니다. npm·PyPI 패키지의 버전(`^9.9.9`)이 실제로 있는지는 보지 않습니다
  (도커 **태그**는 확인합니다).
- 파이썬은 import 이름과 배포 이름이 다른 경우가 있습니다. 흔한 것은 자동으로 맞춰 주고, 나머지는 `--ignore`로 넘깁니다.
- 사내 전용 레지스트리·모노레포 `@scope/*`·git 의존성은 `--ignore`가 필요합니다.
- 레지스트리에 물어봐야 하므로 인터넷이 필요합니다. 인터넷이 없으면 아무것도 실패시키지 않습니다.
- CDN은 네 곳(jsDelivr·unpkg·esm.sh·cdnjs)만, 도커는 Docker Hub만 확인합니다.
- 프롬프트 검사는 정해진 문구·패턴을 찾는 방식입니다. 교묘하게 다르게 쓴 지시는 통과할 수 있습니다. 흔한
  복사·붙여넣기 사기를 잡는 것이지, 모든 경우를 잡는 것은 아닙니다.
- `moya cmd`는 명령어가 **무엇을 하는지**는 모릅니다. 배워 둔 위험한 모양만 알아보고, 처음 보는 스크립트는
  통과할 수 있습니다.
- 진짜 새로 나온 패키지도 함정처럼 보일 수 있습니다. 그때는 이유를 읽고 `--force`로 설치하면 됩니다.
- `moya install`은 최신 버전을 설치합니다. `이름==1.2.3`처럼 버전이 붙은 이름은 거부하니 이름만 적어 주세요.

---

영문 전체 문서는 [README.md](README.md)에 있습니다. 버그·번역 제안은
[Issues](https://github.com/hodoi-ing/moya/issues)로 남겨 주세요.
