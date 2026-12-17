# 모야 moya — 한국어 안내

**"이게 뭐야?!"** — AI가 코드에 적어 넣은 패키지·GitHub Action·링크가 실제로 있는지 확인하는 도구입니다.

AI는 코드를 그럴듯하게 써 주면서 없는 이름을 조용히 섞어 놓습니다. 설치하다 실패하고 나서야 알게 되죠.
moya는 프로젝트에 적힌 이름을 하나씩 실제 저장소에 물어보고, **없는 것만** 알려 줍니다.

- 계정도, API 키도, 결제도 필요 없습니다.
- 설치 파일이 없습니다. 파이썬 3.11 이상의 기본 기능만 씁니다.
- 표준 라이브러리·내가 만든 파일·`localhost` 같은 예시 주소는 처음부터 제외합니다.

---

## 1. 개발자가 아니어도 30초면 됩니다 (브라우저만)

터미널을 열 필요가 없습니다. GitHub 웹사이트에서 클릭 몇 번이면 끝납니다.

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
         - uses: hodoi-ing/moya@v0.1.0
   ```

5. 아래로 내려 **Commit changes…** → **Commit changes**를 누릅니다.
6. 저장소 위쪽 **Actions** 탭을 엽니다. 몇 초 안에 **moya**라는 실행이 생깁니다.
7. 그 실행을 눌러 결과를 봅니다.

| 표시 | 뜻 | 할 일 |
| --- | --- | --- |
| ✅ **안전** | 확인한 이름이 모두 실제로 있음 | 없음 |
| ❌ **찾을 수 없음** | AI가 지어낸 이름일 가능성이 큼 | 로그의 **다음:** 문장을 복사해 AI에게 붙여 넣기 |
| 💡 **확인하지 못함** | 네트워크·요청 제한 | 문제가 아닙니다. 잠시 뒤 다시 실행 |

이제 코드를 올릴 때마다 자동으로 검사합니다. 빨간 표시는 **Files changed** 탭에서 문제가 있는 파일
줄에 바로 붙습니다.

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

---

## 3. 무엇을 확인하나요?

| 확인 대상 | 예 | 방법 |
| --- | --- | --- |
| 의존성 파일 | `package.json`, `requirements*.txt`, `pyproject.toml` | npm·PyPI에 실제로 있는지 |
| 코드 안의 import | 파이썬 `import`, JS `require`, `import ... from` | 표준 라이브러리·내 파일은 제외하고 확인 |
| 문서의 설치 명령 | README의 `npm install <name>`, `pip install <name>`, `npx <name>` | 사람이 복사해 쓰는 명령까지 확인 |
| GitHub Actions | `uses: owner/repo@v1` | 그 저장소가 실제로 있는지 |
| 링크 (선택) | 문서·주석 속 `https://...` | `--check-urls`를 줄 때만 응답 확인 |

---

## 4. 결과 읽는 법

```text
❌ 찾을 수 없음 — AI가 지어낸 이름일 가능성이 큽니다. 설치하지 마세요.
  1) npm 패키지 “react-ai-widget-kit” — npm 저장소에 없습니다
     위치: package.json:6
     다음: AI에게 이렇게 말해보세요: "moya가 npm 패키지
           react-ai-widget-kit이(가) 없다고 합니다. 실제로 있는
           패키지로 바꾸거나 그 줄을 지워 주세요."
```

- **위치** — 어느 파일 몇 번째 줄인지. GitHub의 빨간 표시와 같은 위치입니다.
- **다음** — 그대로 복사해 AI에게 붙여 넣으면 되는 문장입니다. 직접 고칠 필요가 없습니다.

---

## 5. 자주 쓰는 옵션

| 옵션 | 설명 |
| --- | --- |
| `--lang ko` | 보고서를 한국어로 |
| `--check-urls` | 링크까지 검사 (느려짐) |
| `--ignore 이름` | 실제로는 문제없는 이름을 허용 (`npm:이름`, `pypi:이름`, `github:owner/repo`) |
| `--exclude 경로` | 검사에서 뺄 파일·폴더 |
| `--only manifests,imports,docs,workflows` | 일부만 검사 |
| `--format json` | 다른 프로그램이 읽기 좋은 형태 |
| `--format github` | PR 파일에 빨간 줄로 표시 |
| `--strict` | 확인하지 못한 항목도 실패로 처리 |

같은 설정을 매번 치기 싫으면 `pyproject.toml`에 적어 둡니다.

```toml
[tool.moya]
ignore = ["우리회사-내부패키지"]
exclude = ["examples/broken"]
lang = "ko"
```

---

## 6. moya가 조용히 넘어가는 것

거짓 경보는 초보자에게 특히 나쁘므로, 확실하지 않으면 말하지 않습니다.

- 표준 라이브러리(`os`, `json`), Node 내장 모듈(`node:fs`), 내 저장소 파일(`./utils`) → 검사 대상 아님
- `import yaml` → 실제 배포 이름인 `pyyaml`로 바꿔서 확인 (`from PIL import Image` → `pillow`)
- 오프라인·시간 초과·요청 제한·서버 오류 → **💡 확인하지 못함**으로만 표시, 실패 아님
- `localhost`, `example.com`, `https://github.com/{owner}/{repo}` 같은 예시 → 건너뜀
- `file:`, `workspace:`, `git+https://`, `docker://`, `./로컬액션` → 건너뜀
- 같은 이름이 여러 파일에 있어도 조회는 한 번만

## 7. 아직 못 하는 것

- **이름**이 있는지만 봅니다. 버전(`^9.9.9`)이 실제로 있는지는 보지 않습니다.
- 파이썬은 import 이름과 배포 이름이 다른 경우가 있습니다. 흔한 것은 자동으로 맞춰 주고, 나머지는 `--ignore`로 넘깁니다.
- 사내 전용 레지스트리·모노레포 `@scope/*`·git 의존성은 `--ignore`가 필요합니다.
- 레지스트리에 물어봐야 하므로 인터넷이 필요합니다. 인터넷이 없으면 아무것도 실패시키지 않습니다.

---

영문 전체 문서는 [README.md](README.md)에 있습니다. 버그·번역 제안은
[Issues](https://github.com/hodoi-ing/moya/issues)로 남겨 주세요.
