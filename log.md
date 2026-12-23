# 로그 목록 (log.md)

AI 검사 1건의 시작/끝 시각과 구간별 작업시간을 남기는 로그 목록이다.
평균(메트릭)에 가려지는 **한 건만 튀는 검사**를 찾는 것이 목적이다.

- **로그를 추가·수정·삭제하면 이 파일도 함께 고친다.** (줄 번호, 표, 변경 이력)
- 형식: `event=이름 job_id=검사ID 이름=값 ...` (한 줄 = 사건 1개)
- 이름이 `_ms`로 끝나면 걸린 시간(ms), 시각은 한국시간(KST), `-`는 값 없음
- 같은 검사는 모든 로그에서 `job_id`가 같다.

## 1. 로그 위치

줄 번호 기준: 2026-12-23, 브랜치 `fix/API-08-queue-unavailable`

| 순서 | event | 파일:줄 | 함수 | 출력 컨테이너 | 뜻 | 추가한 날 |
|---|---|---|---|---|---|---|
| 1 | `request_accepted` | `backend/inspections/services.py:160` | `submit_inspection()` | django | 사진을 받아 Job 저장까지 끝남 | 2026-12-22 |
| 2 | `job_queued` | `backend/inspections/services.py:215` | `_dispatch()` | django | Redis 큐에 등록함 | 2026-12-22 |
| 2 | `queue_failed` | `backend/inspections/services.py:211` | `_dispatch()` | django | Redis 큐 등록 실패 (`QUEUE_UNAVAILABLE`, 여기서 끝) | 2026-12-23 |
| 3 | `inspection_started` | `backend/inspections/services.py:225` | `_run_and_save()` | worker | worker가 작업을 꺼내 시작함 | 2026-12-22 |
| 4 | `ai_predicted` | `ai-server/main.py:130` | `predict()` | ai-server | 추론 성공 | 2026-12-22 (기존 print 변경) |
| 4 | `ai_forced_error` | `ai-server/main.py:117` | `predict()` | ai-server | 실험용 강제 오류 | 2026-12-22 (기존 print 변경) |
| 5 | `inspection_finished` | `backend/inspections/services.py:241` | `_log_finished()` | worker | 검사 끝 (성공·실패 모두). **구간별 시간 요약** | 2026-12-22 |

로그를 위해 함께 고친 곳

| 파일:줄 | 내용 |
|---|---|
| `backend/inspections/services.py:37` | `log_event()`: 로그 한 줄을 만드는 공통 함수 |
| `backend/inspections/views.py:49` | 요청 시작 시각 기록 |
| `backend/inspections/tasks.py:42` | 메트릭용 큐 대기시간을 로그에도 전달 |
| `backend/config/settings.py:155` | `LOGGING`: INFO 로그를 콘솔에 출력 |

## 2. 남기는 값

| event | 값 | 뜻 |
|---|---|---|
| `request_accepted` | `request_start` | **추론 요청 시작 시각** (Django view가 요청을 처리하기 시작한 때) |
| | `receive_ms` | 업로드 데이터 읽기 + 입력 확인 |
| | `validate_ms` | 파일 검증, 해시, 중복 요청 확인, 모델 조회 |
| | `save_file_ms` | 원본 사진 저장 |
| | `create_job_ms` | Job을 DB에 저장 |
| | `accept_total_ms` | 접수 전체 |
| `job_queued` | `enqueue_ms` | Redis에 등록하는 데 걸린 시간 |
| `queue_failed` | `error_code` | 실패 코드 (`QUEUE_UNAVAILABLE`) |
| | `enqueue_ms` | 등록을 시도하다 실패할 때까지 걸린 시간 |
| `inspection_started` | `start` | worker 시작 시각 |
| | `queue_wait_ms` | Job 생성 ~ worker 시작 (`enqueue_ms`가 일부 겹침) |
| `ai_predicted` | `start` | ai-server 처리 시작 시각 |
| | `delay_ms` | 실험용 지연 (평소 0) |
| | `read_image_ms` | 사진 읽기·디코딩 |
| | `inference_ms` | YOLO 추론 |
| | `ai_total_ms` | ai-server 안에서 걸린 전체 시간 |
| | `req`, `dets` | request_id, 검출 개수 (기존 로그에 있던 값) |
| `inspection_finished` | `status`, `error_code` | SUCCESS / FAILED, 실패 코드 |
| | `job_created` | Job 생성 시각 |
| | `end` | **검사가 끝난 시각** |
| | `queue_wait_ms` | 큐 대기 |
| | `ai_http_ms` | AI 호출 ~ 응답 확인 (`inference_ms` 포함) |
| | `inference_ms` | YOLO 추론 |
| | `db_save_ms` | 결과 저장 |
| | `total_ms` | `job_created` ~ `end` (접수 시간은 빠짐) |

요청 시작부터 끝까지의 시간 = `inspection_finished`의 `end` - `request_accepted`의 `request_start`

## 3. 로그 보는 방법

저장소 루트(WSL 터미널)에서 실행한다.

```bash
# 실시간으로 보기
docker compose logs -f django worker ai-server | grep event=

# 검사 한 건만 이어 보기
docker compose logs django worker ai-server | grep "job_id=검사ID"

# 1초(1000ms) 넘게 걸린 검사만 찾기
docker compose logs --no-log-prefix worker | grep event=inspection_finished \
  | awk '{for(i=1;i<=NF;i++) if($i ~ /^total_ms=/){split($i,a,"="); if(a[2]>1000) print}}'
```

코드를 고친 뒤에는 `docker compose up -d --build`로 다시 빌드해야 반영된다.
컨테이너를 새로 만들면(다시 빌드, `down`) 이전 로그는 사라진다.

## 4. 남지 않는 것

- 버튼 클릭 ~ 서버 도착, 처리 완료 ~ 화면 표시 (브라우저 구간)
- 접수에서 거절된 요청 (파일 형식 오류 등)과 같은 요청 재전송
- 재검사(retry)는 `request_accepted` 없이 `job_queued`부터 남는다.

## 5. 변경 이력

| 날짜 | 내용 |
|---|---|
| 2026-12-22 | 요청 시작/끝 시각과 구간별 작업시간 로그 최초 추가 |
| 2026-12-23 | Redis 큐 등록 실패 로그 `queue_failed` 추가, 줄 번호 갱신 |
