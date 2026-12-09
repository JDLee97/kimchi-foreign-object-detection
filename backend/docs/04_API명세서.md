# 04. API 명세서 (API Specification)

## 1. 범위와 공통 기준 (Scope and Common Rules)

- P0 API를 API별 10개 항목으로 기재
- API ID는 04에서만 부여, 다른 문서는 참조만
- 변경 시 04를 먼저 수정한 뒤 README 5절 변경 이력에 기록

| 항목 (Item)    | 규칙 (Rule)                                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------- |
| 형식           | REST JSON, 사진 업로드만 multipart/form-data                                                      |
| 인증           | `Authorization: Bearer <access>`, access 15분(메모리), refresh 7일(HttpOnly·Secure·SameSite 쿠키) |
| CSRF           | refresh·logout은 쿠키를 쓰므로 CSRF 토큰 검사 (방법은 1.2절 아래)                                 |
| 서버 권한 확인 | 매 요청: 로그인 → 계정 ACTIVE → 역할 → 소유권                                                     |
| 시간           | 응답의 시각은 ISO 8601 UTC(`Z`), 화면에서 KST로 바꿔 표시                                         |

### 1.1 오류 응답 (Error Response)

```json
{"error_code": "INVALID_IMAGE", "message": "검사 이미지 오류", "request_id": "req-001", "job_id": null}
```

- `request_id`, `job_id`는 있을 때만 넣음

- 오류 설명 필드 이름: API는 `message`, DB 컬럼은 `error_message`
- Job 실패 정보를 응답에 담는 Serializer에 이름을 바꾸는 한 줄을 둠

```python
message = serializers.CharField(source="error_message", allow_null=True, read_only=True)
```

- DRF가 기본으로 내보내는 오류(`{"detail": ...}`)도 예외 처리기(exception handler) 한 곳에서 위 형식으로 바꿈
- 이유: 그래야 형식이 다시 둘로 갈라지지 않음

| HTTP | 뜻 (Meaning)               | 대표 error_code                                                         |
| ---- | -------------------------- | ----------------------------------------------------------------------- |
| 400  | 입력 오류                  | VALIDATION_ERROR, INVALID_IMAGE, FILE_TOO_LARGE                         |
| 401  | 로그인 필요·토큰 만료      | INVALID_CREDENTIALS, TOKEN_INVALID                                      |
| 403  | 역할·계정 상태 문제        | ACCOUNT_PENDING, ACCOUNT_INACTIVE, PERMISSION_DENIED                    |
| 404  | 없음 또는 다른 사용자의 것 | NOT_FOUND                                                               |
| 409  | 상태·중복 충돌             | USERNAME_TAKEN, REQUEST_CONFLICT, JOB_NOT_FAILED, SELF_CHANGE_FORBIDDEN |
| 503  | 서비스 불가                | NO_ACTIVE_MODEL, AI_UNAVAILABLE, AI_RESPONSE_INVALID                    |
| 504  | AI 응답 시간 초과          | AI_TIMEOUT                                                              |

**AI 검사 실패 응답 (API-08, API-12)**

- Job을 만든 뒤 AI 단계에서 실패하면: Job을 FAILED로 저장하고 아래 HTTP 코드로 응답
- 오류 본문에 `job_id`를 꼭 넣음 (재검사 버튼이 이 값을 사용)

| 실패 (Failure)                                                                                                                     | Job.error_code      | HTTP                | 응답의 job_id |
| ---------------------------------------------------------------------------------------------------------------------------------- | ------------------- | ------------------- | ------------- |
| 활성 모델 없음 (Job 만들기 전)                                                                                                     | — (Job 없음)        | 503 NO_ACTIVE_MODEL | null          |
| FastAPI 연결 실패, FastAPI가 503 응답                                                                                              | AI_UNAVAILABLE      | 503                 | 있음          |
| FastAPI 응답 시간 초과                                                                                                             | AI_TIMEOUT          | 504                 | 있음          |
| FastAPI 응답이 검증을 통과하지 못함 (없는 class_id, 범위 밖 bbox, 모델 버전 불일치), FastAPI가 200·503이 아닌 응답(400·401·409 등) | AI_RESPONSE_INVALID | 503                 | 있음          |

```json
{"error_code": "AI_UNAVAILABLE", "message": "AI 검사 서버에 연결할 수 없습니다", "request_id": "req-001", "job_id": "550e8400-…"}
```

- 결과 저장 실패(`SAVE_FAILED`): 우리 서버 쪽 오류라 응답 코드를 따로 정하지 않음 → Django 기본대로 500, Job은 FAILED·`SAVE_FAILED`
- 이 500은 위 형식의 JSON이 아니고 `job_id`도 없음 → 화면은 같은 request_id로 한 번 다시 보내 기존 Job(FAILED)을 200으로 받음 (05 화면설계서 4절)
- `INTERRUPTED`(처리 중 끊김): 접수 응답에는 나오지 않고, 나중에 조회할 때 Job의 `error_code`로만 보임 (03_01 4.1절)
- 같은 503이라도 `job_id`가 null: "검사를 시작하지 못함"(Job 없음)
- 같은 503이라도 `job_id`가 있음: "검사를 시작했지만 AI 단계에서 실패"(Job FAILED)
- 화면은 `job_id`로 둘을 구분 (05 화면설계서 4절)
- 나중에 API-09로 같은 Job을 조회하면 200 + `status: FAILED`
- 5xx는 접수·재검사 요청에 대한 응답에만 사용

### 1.2 API별 권한 클래스 (Permission Classes per API)

- 화면을 숨기는 것과 별개로, 서버는 아래 권한 클래스로 요청을 막음
- 역할은 `app_user.role`에 있음 → Django의 `IsAdminUser`(is_staff를 보는 클래스)는 쓰지 않고 역할을 보는 클래스를 직접 만듦
- 클래스 이름과 파일 위치: 아래 표

| 권한 클래스 (Permission Class) | 목적 (Purpose)                                                                                                                     | 위치 (Location)                     |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------- |
| `AllowAny`                     | 누구나 허용 (DRF 기본 제공)                                                                                                        | -                                   |
| `IsAuthenticated`              | 유효한 access 토큰 필요 (DRF 기본 제공)                                                                                            | -                                   |
| `IsActiveAccount`              | `account_status = ACTIVE`인지 매 요청 다시 확인, 로그인 후 비활성화된 계정이 아직 만료되지 않은 access 토큰으로 접근하는 것을 막음 | accounts/permissions.py             |
| `IsOperator`                   | `role = OPERATOR`                                                                                                                  | accounts/permissions.py             |
| `IsAdminRole`                  | `role = ADMIN`                                                                                                                     | accounts/permissions.py             |
| 소유자 확인                    | 권한 클래스가 아니라 조회 범위로 막음: `InspectionJob.objects.filter(user=request.user)`, 없으면 404                               | inspections/views.py `get_queryset` |

| API            | 권한 클래스 (Permission Class)                                              | 소유자 확인 (Owner Check) | 적용 파일 (Applied In) |
| -------------- | --------------------------------------------------------------------------- | ------------------------- | ---------------------- |
| API-01, 02, 03 | AllowAny                                                                    | -                         | accounts/views.py      |
| API-04, 05     | AllowAny + refresh 쿠키 검증 + CSRF                                         | -                         | accounts/views.py      |
| API-06, 07     | IsAuthenticated, IsActiveAccount, IsAdminRole                               | -                         | accounts/views.py      |
| API-08, 10, 11 | IsAuthenticated, IsActiveAccount, IsOperator                                | 본인 것만 생성·조회       | inspections/views.py   |
| API-09, 12, 15 | IsAuthenticated, IsActiveAccount, IsOperator                                | 예 (다른 사용자의 것 404) | inspections/views.py   |
| API-13, 14     | Django 권한 없음, FastAPI는 `127.0.0.1`에만 열고 내부 서비스 키 헤더를 확인 | -                         | ai-server/main.py      |

**비활성 계정을 막는 위치**

- settings: `SIMPLE_JWT = {"CHECK_USER_IS_ACTIVE": False, ...}`
- 이유: Simple JWT는 기본값(True)일 때 토큰을 읽는 단계에서 is_active=false 계정을 401로 막음 → `IsActiveAccount`까지 오지 않아 403 ACCOUNT_INACTIVE를 줄 수 없음
- 끈 뒤에는 `IsActiveAccount`가 모든 API에서 계정 상태를 확인함 → 아래 기본 권한 설정이 빠뜨림을 막는 안전망
- 버전이 올라 API가 늘어나면 401 방식으로 바꿀 예정 (README Q16)

**CSRF 검사 방법**

- DRF는 JWT로 인증하는 View에서 CSRF를 검사하지 않음 (세션 인증일 때만 검사)
- 그래서 API-04·05 View에 CSRF 검사를 직접 켬 (예: `method_decorator(csrf_protect, name="dispatch")`)
- CSRF 토큰 쿠키(`csrftoken`): 화면 View(`render()`)에 `ensure_csrf_cookie`를 붙여 화면 응답 시 발급
- JS: 이 쿠키 값을 `X-CSRFToken` 헤더로 보냄 (05 화면설계서 1.2절 `api.js`)

- 여러 API에 같이 쓰는 클래스(`IsAuthenticated`, `IsActiveAccount`): settings의 `DEFAULT_PERMISSION_CLASSES`에도 넣어 둠
- 쓰임: 새 API를 만들 때 권한을 빠뜨려도 기본으로 막히게 하는 안전망
- 그래도 각 View에는 위 표의 권한 클래스를 따로 기재 (07 공통개발규약 4절)
- 이유: 기본값에만 기대면 코드를 읽는 사람이 그 API의 권한을 한눈에 알 수 없음

## 2. API 목록 (API List)

| API ID | Method | 경로 (Path)                  | 권한 (Permission) | 기능 ID (Feature ID) | 화면 (Screen) |
| ------ | ------ | ---------------------------- | ----------------- | -------------------- | ------------- |
| API-01 | POST   | /api/auth/register/          | 공개              | FR-C-01              | S02           |
| API-02 | GET    | /api/auth/username-check/    | 공개              | FR-C-01              | S02           |
| API-03 | POST   | /api/auth/login/             | 공개              | FR-C-02              | S01           |
| API-04 | POST   | /api/auth/refresh/           | 쿠키              | FR-C-02, 03          | 전체          |
| API-05 | POST   | /api/auth/logout/            | 쿠키              | FR-C-02              | 공통 헤더     |
| API-06 | GET    | /api/users/                  | ADMIN             | FR-A-01              | S04           |
| API-07 | PATCH  | /api/users/{id}/             | ADMIN             | FR-A-01, 02          | S04           |
| API-08 | POST   | /api/inspections/            | OPERATOR          | FR-O-01, 02          | S03           |
| API-09 | GET    | /api/inspections/{id}/       | 소유자            | FR-O-02, 03, 05      | S03           |
| API-10 | GET    | /api/inspections/current/    | OPERATOR          | FR-O-02              | S03           |
| API-11 | GET    | /api/inspections/today/      | OPERATOR          | FR-O-06              | S06           |
| API-12 | POST   | /api/inspections/{id}/retry/ | 소유자            | FR-O-05              | S03           |
| API-13 | POST   | /predict                     | 내부(Django)      | FR-O-02, 04          | -             |
| API-14 | GET    | /health                      | 내부              | FR-O-02              | -             |
| API-15 | GET    | /api/inspections/{id}/image/ | 소유자            | FR-O-03              | S03           |

## 3. API별 명세 (API Details)


### API-01 회원가입 (Sign Up)

| 항목 (Item)           | 내용 (Detail)                                                                                         |
| --------------------- | ----------------------------------------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | S02, [가입하기] 클릭                                                                                  |
| Method / Endpoint     | POST /api/auth/register/                                                                              |
| 권한                  | 공개                                                                                                  |
| Request               | `{"username","password","password_confirm","name","phone","email"}`                                   |
| 서버 처리 / 모델      | 형식 검증 → 아이디 중복 재검사 → 비밀번호 해시 → app_user INSERT(PENDING, role NULL, is_active false) |
| Response              | 201 `{"id": 12, "username": "worker01", "account_status": "PENDING"}`                                 |
| 상태코드              | 201, 400, 409 USERNAME_TAKEN                                                                          |
| 테스트 / 기대 결과    | 정상 가입 → 201·PENDING / 같은 아이디 → 409 / 요청 본문에 role을 넣어도 무시                          |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                      |

### API-02 아이디 중복 확인 (Username Availability Check)

| 항목 (Item)           | 내용 (Detail)                                                                                                        |
| --------------------- | -------------------------------------------------------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | S02, [중복 확인] 클릭                                                                                                |
| Method / Endpoint     | GET /api/auth/username-check/?username=worker01                                                                      |
| 권한                  | 공개                                                                                                                 |
| Request               | 쿼리 `username`                                                                                                      |
| 서버 처리 / 모델      | 형식 검증 → app_user 존재 확인                                                                                       |
| Response              | 200 `{"username": "worker01", "available": true}`                                                                    |
| 상태코드              | 200, 400                                                                                                             |
| 테스트 / 기대 결과    | 있는 아이디 → available false / 중복 확인 뒤 가입 직전에 다른 사람이 같은 아이디로 먼저 가입하면 API-01이 409로 막음 |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                     |

- 이 API: "참고용 미리 보기"
- 최종 판단: API-01의 서버 재검증과 DB UNIQUE
- 단점: 아이디 존재 여부가 공개됨 → 운영에서는 요청 수 제한(throttle)을 둠

### API-03 로그인 (Login)

| 항목 (Item)           | 내용 (Detail)                                                                                                                                                                        |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 연결 화면 / 실행 시점 | S01, [로그인] 클릭                                                                                                                                                                   |
| Method / Endpoint     | POST /api/auth/login/                                                                                                                                                                |
| 권한                  | 공개                                                                                                                                                                                 |
| Request               | `{"username", "password"}`                                                                                                                                                           |
| 서버 처리 / 모델      | 아이디로 사용자 조회 → `check_password`로 비밀번호 확인 → account_status·role 확인 → Simple JWT 발급 → refresh를 쿠키로 설정                                                         |
| Response              | 200 `{"access": "…", "expires_in": 900, "user": {"id": 12, "username": "worker01", "name": "김작업", "role": "OPERATOR"}}` + `Set-Cookie: refresh=…; HttpOnly; Secure; SameSite=Lax` |
| 상태코드              | 200, 400, 401 INVALID_CREDENTIALS, 403 ACCOUNT_PENDING·ACCOUNT_INACTIVE                                                                                                              |
| 테스트 / 기대 결과    | 승인 계정 → 200 / 틀린 비밀번호 → 401 / 미승인 → 403(V03)                                                                                                                            |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                                                                                     |

- 응답의 `user`는 화면 헤더와 역할별 이동에 사용
- 비밀번호 확인에 Django `authenticate()`와 Simple JWT 기본 로그인 View(`TokenObtainPairView`)를 쓰지 않음
- 이유: 둘 다 is_active=false 계정을 "비밀번호 불일치"와 동일하게 처리 → 승인 대기·비활성(403)과 비밀번호 틀림(401)을 구분할 수 없음
- 아이디가 없을 때도 비밀번호가 틀렸을 때와 같은 401 INVALID_CREDENTIALS
- 승인 대기 안내: 비밀번호가 맞을 때만 표시
- 이유: 틀린 비밀번호에 "승인 대기"라고 답하면 남이 계정 상태를 알아낼 수 있음

### API-04 토큰 갱신 (Token Refresh)

| 항목 (Item)           | 내용 (Detail)                                                                                                    |
| --------------------- | ---------------------------------------------------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | 모든 로그인 화면이 열릴 때, 다른 API가 401을 받았을 때 한 번                                                     |
| Method / Endpoint     | POST /api/auth/refresh/                                                                                          |
| 권한                  | refresh 쿠키 + CSRF                                                                                              |
| Request               | 본문 없음 (쿠키 자동 전송, `X-CSRFToken` 헤더)                                                                   |
| 서버 처리 / 모델      | 쿠키에서 refresh 읽기 → 검증 → 블랙리스트 확인 → 계정 ACTIVE 재확인 → 새 access 발급, refresh 회전(이전 것 폐기) |
| Response              | 200 API-03과 같은 형식                                                                                           |
| 상태코드              | 200, 401 TOKEN_INVALID, 403 ACCOUNT_INACTIVE                                                                     |
| 테스트 / 기대 결과    | 로그아웃한 refresh 재사용 → 401 / 비활성화된 계정 → 403                                                          |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                 |

### API-05 로그아웃 (Logout)

| 항목 (Item)           | 내용 (Detail)                       |
| --------------------- | ----------------------------------- |
| 연결 화면 / 실행 시점 | 공통 헤더 [로그아웃]                |
| Method / Endpoint     | POST /api/auth/logout/              |
| 권한                  | refresh 쿠키 + CSRF                 |
| Request               | 본문 없음                           |
| 서버 처리 / 모델      | refresh 블랙리스트 등록 → 쿠키 삭제 |
| Response              | 204                                 |
| 상태코드              | 204 (이미 폐기된 경우에도 204)      |
| 테스트 / 기대 결과    | 로그아웃 후 API-04 → 401            |
| 담당 / 버전           | (팀 기입) / v0.1                    |

### API-06 회원 목록 (User List)

| 항목 (Item)           | 내용 (Detail)                                                                                                                                                                        |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 연결 화면 / 실행 시점 | S04 진입, [조회] 클릭                                                                                                                                                                |
| Method / Endpoint     | GET /api/users/?status=PENDING                                                                                                                                                       |
| 권한                  | ADMIN                                                                                                                                                                                |
| Request               | 쿼리 `status` = PENDING·ACTIVE·INACTIVE·ALL (기본 PENDING)                                                                                                                           |
| 서버 처리 / 모델      | app_user 조회, created_at 최신순                                                                                                                                                     |
| Response              | 200 `{"count": 1, "results": [{"id": 12, "username": "worker01", "name": "김작업", "phone": null, "email": "a@b.c", "created_at": "…", "account_status": "PENDING", "role": null}]}` |
| 상태코드              | 200, 400, 401, 403                                                                                                                                                                   |
| 테스트 / 기대 결과    | OPERATOR 토큰 → 403 / 비밀번호 필드가 응답에 없음                                                                                                                                    |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                                                                                     |

### API-07 승인·역할·비활성화 (User Status and Role Update)

| 항목 (Item)           | 내용 (Detail)                                                                                                                                                                 |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | S04 확인 영역 [저장]                                                                                                                                                          |
| Method / Endpoint     | PATCH /api/users/{id}/                                                                                                                                                        |
| 권한                  | ADMIN                                                                                                                                                                         |
| Request               | 승인 `{"account_status": "ACTIVE", "role": "OPERATOR"}` / 역할 변경 `{"role": "ADMIN"}` / 비활성화 `{"account_status": "INACTIVE"}` / 재활성화 `{"account_status": "ACTIVE"}` |
| 서버 처리 / 모델      | 상태 전이 검사 → app_user UPDATE(is_active 동기화, 승인 시 approved_by·at, 비활성화 시 deactivated_at 기록·재활성화 시 NULL)                                                  |
| Response              | 200 API-06의 한 행과 같은 형식                                                                                                                                                |
| 상태코드              | 200, 400(역할 없이 승인, 허용되지 않은 전이), 401, 403, 404, 409 SELF_CHANGE_FORBIDDEN                                                                                        |
| 테스트 / 기대 결과    | 승인 후 그 계정 로그인 성공 / 비활성화 후 그 계정의 다음 API 요청 → 403                                                                                                       |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                                                                              |

- 허용 전이: PENDING → ACTIVE, ACTIVE → INACTIVE, INACTIVE → ACTIVE
- 역할 변경: ACTIVE 계정만 (S04 [역할 변경] 버튼)
- 재활성화: 비활성화 전의 역할을 유지, 요청에 role이 있으면 함께 바꿈
- 관리자는 자기 계정을 비활성화하거나 자기 역할을 바꿀 수 없음
- 이유: 마지막 관리자가 사라지는 사고 방지

### API-08 사진 검사 접수 (Photo Inspection Request)

| 항목 (Item)           | 내용 (Detail)                                                                                                                                                                                      |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | S03 [AI 검사 실행]                                                                                                                                                                                 |
| Method / Endpoint     | POST /api/inspections/                                                                                                                                                                             |
| 권한                  | OPERATOR                                                                                                                                                                                           |
| Request               | multipart: `image`(파일), `request_id`(문자열, 최대 64자)                                                                                                                                          |
| 서버 처리 / 모델      | 파일 검증 → SHA-256 → (user, request_id) 조회 → 신규면 활성 ai_model 고정, 파일 저장, Job INSERT(PROCESSING)·commit → API-13 호출(트랜잭션 밖) → 응답 검증·판정 → Event·Detection·Job SUCCESS 저장 |
| Response              | 201 API-09와 같은 형식(status SUCCESS, result 포함), AI 단계 실패는 1.1절 "AI 검사 실패 응답"                                                                                                      |
| 상태코드              | 200 같은 요청 재전송(기존 Job, 상태 그대로), 201 신규 성공, 400, 401, 403, 409 REQUEST_CONFLICT, 503, 504 (1.1절)                                                                                  |
| 테스트 / 기대 결과    | 같은 request_id·같은 사진 두 번 → 둘째 200, Job 1건(V11) / 같은 request_id·다른 사진 → 409 / FastAPI 끈 상태 → 503 + job_id, Job FAILED(V16)                                                       |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                                                                                                   |

- 파일 규칙: JPEG·PNG, 10MB 이하, 가로·세로 32~8000px
- 형식 확인: 확장자가 아니라 파일 내용으로 (Pillow로 이미지를 열어 확인)
- 같은 (user, request_id)가 동시에 두 번 오면: 늦은 쪽의 Job INSERT가 UNIQUE 오류(IntegrityError)를 냄 → 저장했던 사진 파일을 지우고, 기존 Job을 다시 조회해 같은 사진이면 200, 다른 사진이면 409 (03_01 5절)
- 동기 처리라 응답까지 FastAPI 추론 시간만큼 걸림
- 브라우저는 서버의 FastAPI timeout보다 조금 더 오래 기다림 (05 화면설계서 4절)

### API-09 검사 상태·결과 조회 (Inspection Status and Result)

| 항목 (Item)           | 내용 (Detail)                                                               |
| --------------------- | --------------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | S03, 화면에 다시 들어올 때·[다시 조회] 클릭                                 |
| Method / Endpoint     | GET /api/inspections/{id}/                                                  |
| 권한                  | 소유자 (남의 Job은 404)                                                     |
| Request               | 경로 `id` = job_id                                                          |
| 서버 처리 / 모델      | 끊긴 Job 정리(03_01 4.1절) → Job 조회 → SUCCESS면 Event·Detection 함께 조회 |
| Response              | 아래 예시                                                                   |
| 상태코드              | 200 (FAILED도 200), 401, 403(작업자가 아닌 역할), 404                       |
| 테스트 / 기대 결과    | 타인 Job → 404(V12) / 처리 중 → result null                                 |
| 담당 / 버전           | (팀 기입) / v0.1                                                            |

```json
{
  "job_id": "550e8400-…", "request_id": "req-001", "status": "SUCCESS",
  "created_at": "2026-12-07T01:00:00Z", "finished_at": "2026-12-07T01:00:03Z",
  "retry_of_job_id": null, "error_code": null, "message": null,
  "result": {
    "event_id": "…", "ai_decision": "NG", "final_decision": "NG", "reasons": ["FOREIGN_OBJECT"],
    "model_version": "v1", "rule_version": "r1",
    "image_url": "/api/inspections/550e8400-…/image/", "image_width": 640, "image_height": 480,
    "detection_count": 1,
    "detections": [{"detection_index": 0, "class_id": 3, "class_label": "insect", "confidence": 0.8, "bbox": [10, 20, 40, 60]}]
  }
}
```

- 처리 중·FAILED이면 `result`는 null
- FAILED이면 `error_code`, `message`가 채워짐

### API-10 최근 본인 Job (Latest Own Job)

| 항목 (Item)           | 내용 (Detail)                                                          |
| --------------------- | ---------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | S03 진입·새로고침 시, 화면에 기억한 job_id가 없을 때                   |
| Method / Endpoint     | GET /api/inspections/current/                                          |
| 권한                  | OPERATOR                                                               |
| Request               | 없음                                                                   |
| 서버 처리 / 모델      | 끊긴 Job 정리 → 본인 Job 중 created_at 최신 1건 (당일 한정)            |
| Response              | 200 `{"job": {API-09와 같은 형식}}` 또는 `{"job": null}`               |
| 상태코드              | 200, 401, 403                                                          |
| 테스트 / 기대 결과    | 검사 중 새로고침 → 같은 Job 다시 표시(끝났으면 결과, 아직이면 처리 중) |
| 담당 / 버전           | (팀 기입) / v0.1                                                       |

### API-11 당일 검사 현황 (Today Summary)

| 항목 (Item)           | 내용 (Detail)                                                                                                                                    |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| 연결 화면 / 실행 시점 | S06 진입, [새로고침]                                                                                                                             |
| Method / Endpoint     | GET /api/inspections/today/                                                                                                                      |
| 권한                  | OPERATOR                                                                                                                                         |
| Request               | 없음 (서버가 KST 오늘을 계산)                                                                                                                    |
| 서버 처리 / 모델      | 끊긴 Job 정리 → 본인 Job을 KST [오늘 00:00, 내일 00:00)로 거르고 status·ai_decision별 COUNT                                                      |
| Response              | 200 `{"date": "2026-12-07", "timezone": "Asia/Seoul", "total": 10, "ok": 5, "ng": 2, "unknown": 1, "failed": 1, "in_progress": 1, "as_of": "…"}` |
| 상태코드              | 200, 401, 403                                                                                                                                    |
| 테스트 / 기대 결과    | total = ok+ng+unknown+failed+in_progress (V21). 23:59 KST와 00:00 KST 경계 (V22)                                                                 |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                                                 |

### API-12 재검사 (Retry)

| 항목 (Item)           | 내용 (Detail)                                                                                                                                                 |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | S03, FAILED일 때 [재검사]                                                                                                                                     |
| Method / Endpoint     | POST /api/inspections/{id}/retry/                                                                                                                             |
| 권한                  | 소유자                                                                                                                                                        |
| Request               | `{"request_id": "req-002"}` (새 값)                                                                                                                           |
| 서버 처리 / 모델      | 원래 Job이 FAILED인지 확인 → 새 Job INSERT(원래 Job의 input_ref·image_hash 복사, 현재 활성 모델, retry_of_job_id = 원래 Job)·commit → API-08과 같은 추론·저장 |
| Response              | 201 API-08과 같은 형식(`retry_of_job_id` 포함), AI 단계 실패는 1.1절                                                                                          |
| 상태코드              | 200(같은 request_id 재전송), 201, 401, 403, 404, 409 JOB_NOT_FAILED·REQUEST_CONFLICT, 503, 504                                                                |
| 테스트 / 기대 결과    | 새 Job 생성, retry_of_job_id 연결(V17) / SUCCESS Job에 요청 → 409 / 이미 다른 사진에 쓴 request_id → 409 REQUEST_CONFLICT                                     |
| 담당 / 버전           | (팀 기입) / v0.1                                                                                                                                              |

### API-13 추론 (Predict) — 내부 FastAPI

| 항목 (Item)           | 내용 (Detail)                                                            |
| --------------------- | ------------------------------------------------------------------------ |
| 연결 화면 / 실행 시점 | 화면 없음, Django 접수 API(API-08, 12)가 Job을 만든 직후                 |
| Method / Endpoint     | POST /predict                                                            |
| 권한                  | 내부 서비스 인증 (공유 키 헤더)                                          |
| Request               | multipart: `image`, `job_id`, `request_id`, `model_key`, `model_version` |
| 서버 처리 / 모델      | 모델 버전 확인 → 추론 → 검출 목록 반환 (판정은 하지 않음)                |
| Response              | 아래 예시                                                                |
| 상태코드              | 200, 400, 401(서비스 키 없음·틀림), 409(모델 버전 불일치), 503           |
| 테스트 / 기대 결과    | Mock과 실제 모델 응답 형식이 같음 / 버전 불일치면 Django가 저장하지 않음 |
| 담당 / 버전           | AI팀 / v0.1                                                              |

```json
{"schema_version": "1", "job_id": "…", "request_id": "req-001", "model_key": "kimchi", "model_version": "v1",
 "image_width": 640, "image_height": 480, "input_valid": true,
 "detections": [{"class_id": 3, "confidence": 0.8, "bbox": [10, 20, 40, 60]}],
 "inference_ms": 30}
```

**Django 호출 기준**

- 주소·키 설정: settings `AI_SERVER_URL`(예: `http://127.0.0.1:8001`), `AI_SERVICE_KEY`, 값은 환경 변수로 넣고 저장소에 올리지 않음
- 키를 담는 헤더: `X-Service-Key`, FastAPI는 값이 다르면 401
- timeout: 30초
- 자동 재시도: 하지 않음
- 이유: 동기 처리라 재시도하면 작업자가 그만큼 더 기다림
- 실패하면 Job FAILED, 응답은 1.1절 "AI 검사 실패 응답"
- 다시 하려면 작업자가 [재검사]를 누름

- AI 서버 준비 전: 같은 요청·응답 모양을 돌려주는 Mock FastAPI로 플랫폼 쪽을 먼저 시험
- 실제 모델로 바꿀 때 Django 코드는 고치지 않음

### API-14 AI 상태 확인 (AI Health Check) — 내부

| 항목 (Item)           | 내용 (Detail)                                                        |
| --------------------- | -------------------------------------------------------------------- |
| 연결 화면 / 실행 시점 | 화면 없음, 배포 확인·운영 점검                                       |
| Method / Endpoint     | GET /health                                                          |
| 권한                  | 내부                                                                 |
| Request               | 없음                                                                 |
| 서버 처리 / 모델      | 모델 적재 여부 확인                                                  |
| Response              | 200 `{"status": "ok", "model_key": "kimchi", "model_version": "v1"}` |
| 상태코드              | 200, 503                                                             |
| 테스트 / 기대 결과    | 모델 미적재 시 503                                                   |
| 담당 / 버전           | AI팀 / v0.1                                                          |

### API-15 원본 사진 조회 (Original Image)

| 항목 (Item)           | 내용 (Detail)                                          |
| --------------------- | ------------------------------------------------------ |
| 연결 화면 / 실행 시점 | S03 결과 표시                                          |
| Method / Endpoint     | GET /api/inspections/{id}/image/                       |
| 권한                  | 소유자                                                 |
| Request               | 경로 `id`                                              |
| 서버 처리 / 모델      | 소유권 확인 → input_ref 파일 응답                      |
| Response              | 200 image/jpeg 또는 image/png                          |
| 상태코드              | 200, 401, 403, 404                                     |
| 테스트 / 기대 결과    | 타인 사진 → 404 / media 경로를 직접 열어도 보이지 않음 |
| 담당 / 버전           | (팀 기입) / v0.1                                       |

- 원본 사진 폴더(`media/inspections/`): 웹 서버가 URL로 직접 제공하지 않도록 설정
- 이유: 바로 내주면 경로만 알면 누구나 남의 사진을 볼 수 있어서 이 API의 소유권 확인이 소용없어짐
- 개발용 `static()` media 설정에도 inspections 폴더는 넣지 않음

- access 토큰이 메모리에 있음 → `<img src>`는 헤더를 붙이지 못함
- 그래서 JS가 `fetch`로 받아 `URL.createObjectURL`로 표시 (05 화면설계서 4절)
