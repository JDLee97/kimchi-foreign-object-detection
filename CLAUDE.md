## Git 작업 규칙 (커밋·PR 자동 작성)

이 섹션은 이 저장소에서 일하는 모든 Claude Code가 따르는 규칙이다. 팀원이 "커밋 메시지 써줘", "커밋해줘", "PR 써줘", "PR 설명 써줘"라고 하면 아래 절차를 그대로 따른다.

### 1. 공통 원칙

- main 브랜치에서 직접 커밋·push하지 않는다. 작업 전에 `git branch --show-current`로 확인하고, main이면 멈추고 브랜치를 먼저 만들자고 안내한다.
- 새 작업 브랜치는 최신 main에서 `type/짧은설명`으로 만든다. 문서 ID가 있으면 넣는다. (예: `feat/API-08-inspection`, `fix/V19-bbox-check`, `docs/readme`, `chore/gitignore`)
- 커밋, push, PR 생성은 팀원이 요청했을 때만 한다. 메시지를 제안한 뒤 팀원이 "좋아", "ㅇㅋ" 등으로 확인하기 전에는 실행하지 않는다.
- `.env`, 키 파일, `*.pt`, `db.sqlite3`, `media/`, `warehouse/`, `.venv/`는 절대 `git add` 하지 않는다. `git add .`, `git add -A`는 쓰지 않고 파일 이름을 지정한다.
- 커밋 메시지와 PR 본문에 Co-Authored-By, "Generated with" 등 AI 도구 표기를 넣지 않는다.
- 실제로 실행하지 않은 테스트를 "통과"라고 쓰지 않는다.

### 2. 형식 (커밋 메시지 = PR 제목)

```
type(scope): 제목 (문서ID)
```

| 항목 | 규칙 |
| --- | --- |
| type | `feat` 새 기능, `fix` 버그 수정, `docs` 문서, `chore` 설정·의존성·기타, `refactor` 동작 같고 구조만 개선, `test` 테스트. 이 6개 외 금지 |
| scope | 선택. 영어 소문자 한 단어, 바뀐 기능 영역 (예: inspection, auth, dashboard, ai-server, erd) |
| 제목 | 한국어, "~ 추가/수정/삭제"로 끝냄, 마침표 없음, 72자 이내. type 바로 뒤에 `:`를 붙이고 `:` 뒤에 한 칸 띄운다 |
| 문서ID | 브랜치 이름·변경 내용에 `API-08`, `FR-O-01`, `S02`, `V19` 같은 ID가 있으면 제목 끝 괄호에. 없으면 생략 |

- 좋은 예: `feat(inspection): 검사 결과 조회 API 추가 (API-08)`, `fix(auth): 토큰 만료 시 재발급 오류 수정 (V12)`, `docs: README 실행 방법 추가`
- 나쁜 예: `docs : 수정`(콜론 앞 띄어쓰기), `style: 정리`(허용 밖 type), `검사 API 추가`(type 없음)
- GitHub CI(`.github/workflows/pr-check.yml`)가 PR 제목을 이 규칙으로 검사하고, 틀리면 merge가 막힌다.

### 3. "커밋 메시지 써줘" / "커밋해줘" 절차

1. `git branch --show-current`, `git status`, `git diff --cached`를 실행한다.
2. 현재 브랜치가 main이면 멈추고 브랜치를 만들자고 안내한다.
3. staged 파일이 없으면 변경된 파일 목록을 보여주고 `git add 파일이름` 명령을 제안한 뒤 멈춘다.
4. staged 목록에 금지 파일(1장)이 있으면 메시지를 쓰지 말고 `git restore --staged 파일이름`을 안내한 뒤 멈춘다.
5. 서로 관련 없는 변경이 섞여 있으면 어떻게 나눠 커밋할지(파일별 add 명령) 제안하고 멈춘다.
6. 2장 형식으로 커밋 메시지 1개를 코드블록에 제안한다. 왜 바꿨는지가 필요하면 제목 아래 한 줄 띄우고 본문 1~3줄을 쓴다.
7. 팀원이 확인하면 `git commit -m "제목" [-m "본문"]`을 실행하고, 결과(`git log --oneline -1`)를 보여준다.

### 4. "PR 써줘" / "PR 설명 써줘" 절차

**① 정보 모으기**
```bash
git branch --show-current
git fetch origin
git log --oneline origin/main..HEAD
git diff --stat origin/main...HEAD
git diff origin/main...HEAD
git status
```
- 커밋 안 된 변경이 있으면 먼저 커밋할지 묻는다.
- `origin/main..HEAD`에 커밋이 없으면 "PR로 올릴 변경이 없다"고 알리고 멈춘다.
- 원격에 브랜치가 없거나 로컬이 앞서 있으면 `git push -u origin 브랜치이름`이 필요하다고 알린다(push는 확인 후에만).
- `.github/pull_request_template.md`를 읽어 섹션 순서를 그대로 따른다.
- 문서 ID는 브랜치 이름, 커밋 메시지, 바뀐 코드·주석, `docs/`의 명세서에서 찾는다. 확실하지 않으면 "확인 필요"로 표시한다.

**② PR 제목**
- 2장 형식. 커밋이 여러 개면 PR 전체를 대표하는 한 줄로 요약한다. type은 가장 중요한 변경 기준(새 기능이 있으면 `feat`).

**③ PR 본문 (템플릿 섹션별 작성법)**

| 섹션 | 작성법 |
| --- | --- |
| `Closes #` | 팀원이 이슈 번호를 말했으면 `Closes #번호`. 모르면 "관련 이슈 번호가 있나요?"라고 묻고, 없으면 이 줄을 지운다 |
| 관련 문서 ID | 찾은 ID를 쉼표로. 없으면 "없음" |
| 작업 내용 | 파일·기능 단위 bullet. "무엇을 했는지"를 리뷰어가 코드를 열기 전에 알 수 있게. 경로는 백틱으로 (`backend/inspection/views.py`) |
| 변경 이유 | 왜 필요했는지. 명세서·화면·버그 등 근거. diff만으로 이유를 알 수 없으면 팀원에게 묻는다 |
| 테스트 방법 | 리뷰어가 그대로 따라 할 수 있는 번호 목록. 바뀐 부분에 맞춰 실행 명령(`python manage.py runserver`, `pytest 경로`, `curl` 등)과 기대 결과(상태 코드, 화면)를 쓴다. 이번 세션에서 직접 실행한 것은 "(실행 확인)", 안 한 것은 "(미실행)"을 붙인다 |
| 스크린샷 | `templates/`, `static/`, 화면 관련 파일이 바뀌었으면 "화면 캡처 첨부 필요: 어떤 화면" 으로 남긴다. 아니면 "화면 변경 없음" |
| 특이사항 | migration 추가, `.env`·환경변수 추가, `requirements.txt` 변경, 남은 작업(TODO), 리뷰어가 봐줬으면 하는 부분. 없으면 "없음" |

- 템플릿의 `<!-- -->` 안내 주석은 지운다.
- 스크린샷 섹션 뒤의 빈 줄 3개는 유지한다.

**④ 출력**
- PR 제목과 PR 본문을 **각각 별도의 코드블록**으로 보여준다 (팀원이 GitHub에 복사해 붙여넣기 쉽게).
- 팀원이 "PR까지 만들어줘"라고 하고 `gh` CLI가 로그인돼 있으면: 본문을 임시 파일에 저장한 뒤 `gh pr create --base main --title "제목" --body-file 파일`로 만든다. 그 외에는 PR을 직접 만들지 않는다.

**⑤ "PR 설명 업데이트해줘"**
- 리뷰 반영 커밋 후 같은 절차로 본문을 다시 쓰되, "작업 내용" 끝에 "리뷰 반영:" 항목을 추가한다.

### 5. 자주 받는 요청

- "main 최신 내용 받아줘": 커밋 안 된 변경이 없는지 확인 후 `git fetch origin && git merge origin/main`. 충돌이 나면 충돌 파일과 양쪽 내용을 설명하고, 어떻게 합칠지 제안한 뒤 확인받고 수정한다. rebase·force push는 쓰지 않는다.
- "브랜치 만들어줘": `git switch main && git pull origin main && git switch -c type/설명`.
- "정리해줘"(merge 후): `git switch main && git pull origin main && git branch -D 이전브랜치`.
