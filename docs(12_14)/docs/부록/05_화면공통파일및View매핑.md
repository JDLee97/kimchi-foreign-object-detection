# 부록 05. 화면 공통 파일 및 View 매핑 (Frontend Common Files and Views)

> 원천 문서: [[../05_화면설계서|05. 화면설계서]]

## 목차 (Table of Contents)

- [[#1. 공통 템플릿·JS·CSS 파일 (Common Frontend Files)|1. 공통 템플릿·JS·CSS 파일]]
- [[#2. 화면별 파일 및 Django View 매핑 (Screen-to-View Mapping)|2. 화면별 파일 및 Django View 매핑]]

---

## 1. 공통 템플릿·JS·CSS 파일 (Common Frontend Files)

| 파일 (File) | 역할 (Role) |
| --- | --- |
| `templates/base.html` | 공통 헤더(`H1`~`H4`), 역할별 탭 메뉴 |
| `static/js/api.js` | `apiFetch()`: access 헤더 첨부, `refresh`·`logout`에 `csrftoken` 쿠키 기반 `X-CSRFToken` 첨부, `401` 시 refresh 1회 재시도, 오류 JSON 정규화 |
| `static/js/auth.js` | `bootAuth(allowedRoles)`: 화면 진입 시 `API-04`로 access·user 확보 및 허용 역할 확인 |
| `static/css/styles.css` | 공통 레이아웃, 판정 상태 색상 |

- **화면 View 원칙**: Django 화면 View(`render()`)는 템플릿 반환과 `ensure_csrf_cookie` 발급만 수행하며, 데이터 권한은 API가 검증합니다.
- **URL 주의**: `S04` URL은 Django 관리자 사이트(`/admin/`)와 혼동 방지를 위해 `/manage/users/`를 사용합니다.

---

## 2. 화면별 파일 및 Django View 매핑 (Screen-to-View Mapping)

| 화면 ID | URL | HTML 템플릿 | JavaScript | CSS | Django Page View |
| --- | --- | --- | --- | --- | --- |
| `S01` | `/login/` | `templates/accounts/login.html` | `static/js/login.js` | `static/css/styles.css` | `accounts/web.py` `login_page` |
| `S02` | `/signup/` | `templates/accounts/signup.html` | `static/js/signup.js` | `static/css/styles.css` | `accounts/web.py` `signup_page` |
| `S03` | `/inspect/photo/` | `templates/inspections/photo.html` | `static/js/photo.js` | `static/css/styles.css` | `inspections/web.py` `photo_page` |
| `S04` | `/manage/users/` | `templates/accounts/users.html` | `static/js/users.js` | `static/css/styles.css` | `accounts/web.py` `users_page` |
| `S06` | `/inspect/today/` | `templates/inspections/today.html` | `static/js/today.js` | `static/css/styles.css` | `inspections/web.py` `today_page` |
| `S15` | `/ready/` | `templates/accounts/ready.html` | 공통 `auth.js`만 | `static/css/styles.css` | `accounts/web.py` `ready_page` |
