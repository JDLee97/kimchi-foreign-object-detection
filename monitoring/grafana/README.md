# Grafana 대시보드 여는 방법

팀 대시보드 `AI Pipeline Monitoring`(패널 7개)을 내 컴퓨터의 Grafana에서 여는 순서이다.
대시보드는 git pull만으로 자동으로 나오지 않으므로, **각자 한 번씩** 데이터소스 연결과 가져오기를 해야 한다.

## 1. 최신 코드 받기

저장소 루트(WSL 터미널)에서 실행한다. 커밋하지 않은 변경이 있으면 먼저 정리한다.

```bash
git switch main
git pull origin main
```

## 2. Docker 실행

Docker Desktop을 켠 뒤 실행한다.

```bash
docker compose up -d --build
docker compose ps
```

아래 7개가 모두 `Up`이면 된다.
`kimchi_django`, `kimchi_worker`, `kimchi_ai`, `kimchi_postgres`, `kimchi_redis`, `kimchi_prometheus`, `kimchi_grafana`

> 이 프로젝트를 처음 실행하는 컴퓨터라면 `.env` 만들기, DB 준비, 관리자 계정 만들기가 먼저 필요하다. 루트 `README.md`의 "6-1. Docker Compose 실행"을 따라 한다.

## 3. Prometheus 수집 확인

http://localhost:9090/targets 에서 5개(`prometheus`, `django`, `ai-server`, `worker`, `pipeline`)가 모두 **UP**인지 확인한다.

## 4. Grafana 로그인

http://localhost:3000 에 접속한다.

- 아이디: `admin`
- 비밀번호: `.env`의 `GRAFANA_ADMIN_PASSWORD` 값. 설정하지 않았다면 `compose.override.yaml`에 적힌 기본값
- 비밀번호 변수는 Grafana를 처음 실행할 때만 적용된다. 나중에 `.env`를 바꿔도 비밀번호는 바뀌지 않는다.

## 5. 데이터소스 연결 (처음 한 번)

1. **Connections → Data sources → Add data source → Prometheus**
2. Name: `prometheus`
3. Prometheus server URL: `http://prometheus:9090`
4. 맨 아래 **Save & test** → 성공 메시지 확인

> 주소에 `localhost:9090`을 넣으면 연결되지 않는다. Grafana도 컨테이너 안에서 실행되므로 서비스 이름 `prometheus`를 써야 한다.

## 6. 대시보드 가져오기 (처음 한 번)

1. **Dashboards → New → Import**
2. **Upload dashboard JSON file** → `monitoring/grafana/kimchi_dashboard.json` 선택
   - WSL을 쓰면 파일 선택 창의 주소칸에 `\\wsl.localhost\Ubuntu\home\<내 계정>\kimchi-foreign-object-detection\monitoring\grafana` 입력 (배포판 이름이나 폴더 위치가 다르면 맞게 수정)
3. 데이터소스로 `prometheus` 선택 → **Import**

다음부터는 **Dashboards → AI Pipeline Monitoring**을 누르면 바로 열린다.

## 7. 패널 7개 확인

| 패널 | 측정 지표 |
|---|---|
| 검사 접수·완료율 | M01, M02 |
| Redis 대기 작업 수 | M03 |
| 대기·전체 완료시간 | M04, M06 |
| AI 처리시간 | M05 |
| 작업 실패율 | M02 |
| Prometheus 메모리 사용량 | - |
| Prometheus 수집 상태 | - |

http://localhost:8000/inspect/photo/ 에 작업자 계정으로 로그인해 **AI 검사 실행**을 몇 번 누르면 그래프에 값이 나타난다. 작업자 계정은 회원가입 후 관리자 승인이 필요하다. 지표의 뜻은 루트 `metric.md`를 본다.

## 8. 문제가 생겼을 때

| 증상 | 확인할 것 |
|---|---|
| 모든 패널이 No data | 3번에서 5개가 UP인지, 5번 데이터소스 주소가 맞는지 |
| 시간 패널만 비어 있음 | 최근 1분 안에 끝난 검사가 없으면 정상. 검사를 실행하고 다시 확인 |
| 작업 실패율이 No data | 실패가 한 번도 없으면 정상 |
| 팀원과 숫자가 다름 | 정상. 숫자는 각자 컴퓨터에서 돌린 검사 기준 |
| 대시보드가 사라짐 | 볼륨이 지워진 것. 5번부터 다시 진행 |

> **주의:** `docker compose down -v`는 실행하지 않는다. Grafana 설정뿐 아니라 검사 DB까지 모두 지워진다. 끌 때는 `docker compose stop`을 쓴다.

## 9. 대시보드를 고쳤을 때

Grafana에서 저장해도 **내 컴퓨터에만** 반영된다. 팀에 공유하려면 JSON으로 내보내 `kimchi_dashboard.json`을 교체하고 PR을 올린다. 내보낼 때 다른 컴퓨터에서도 쓸 수 있게 하는 외부 공유용(Export for sharing externally) 옵션을 켠다.

## 10. Kubernetes용 대시보드

`kimchi_dashboard_k8s.json`은 패널 13개짜리 Kubernetes용 대시보드이다. M07, M08, M10, AI 서버 CPU·메모리 패널과 알림 기준선(빨간 점선)이 추가되어 있다. 6번과 같은 방법으로 가져온다. `제안`이라고 적힌 기준선은 팀 확정 전 값이다.
