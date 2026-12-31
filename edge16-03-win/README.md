# 카메라 프로그램 (Windows)

USB 카메라로 사진을 찍어 웹(Django)으로 보내는 프로그램입니다. 브라우저는 이 카메라를 직접 열 수 없어서, 카메라를 꽂은 PC에서 이 프로그램을 켜 두어야 합니다.

```text
웹에서 버튼 클릭 → 이 프로그램이 촬영 → Django가 접수 → AI 판정 → 웹에 결과 표시
```

이 설명서는 **자기 PC에서 웹과 카메라 프로그램을 모두 켜는 경우**를 기준으로 합니다.

| 파일 | 내용 |
| --- | --- |
| `win_camera_auto.py` | 카메라 프로그램 |
| `requirements.txt` | 필요한 Python 패키지 |
| `camera.key` | 인증 키. 처음 실행할 때 자동으로 생김. **git에 올리지 않음** |
| `photos/` | 찍은 사진. 자동으로 생김. git에 올리지 않음 |

## 1. 준비물

- Windows PC, Python 3.12
- 다흥 카메라 `ME2S-2440-16U3C`와 USB 3.0 케이블
- Daheng Imaging의 **Galaxy SDK (Windows용)**. 기본 위치(`C:\Program Files\Daheng Imaging`)에 설치하고, 설치할 때 Python 샘플(`Development\Samples`)을 함께 넣습니다.
- 실행 중인 웹. 처음이면 [프로젝트 README 6장](../README.md)을 먼저 따라 합니다. 이미 쓰고 있었다면 `git pull` 뒤에 프로젝트 루트(WSL)에서 아래를 실행해야 카메라 기능이 들어갑니다.

  ```bash
  docker compose up -d --build                               # 새 코드로 다시 빌드하고 켜기
  docker compose run --rm django python manage.py migrate    # DB에 새 테이블 추가
  ```

> 저장소를 WSL 안에 받았다면 이 폴더를 Windows 폴더로 복사해서 쓰세요. 카메라는 WSL이 아니라 Windows에서 실행합니다.
>
> ```bash
> cp -r edge16-03-win /mnt/c/Users/<Windows 사용자 이름>/
> ```

## 2. 설치 (처음 한 번)

PowerShell을 열고 이 폴더로 이동한 뒤 실행합니다.

```powershell
py -3.12 -m venv .venv                                         # 이 프로그램 전용 Python 환경 만들기
.\.venv\Scripts\python.exe -m pip install -r requirements.txt  # 필요한 패키지 설치
```

## 3. 인증 키 맞추기 (처음 한 번)

프로그램의 `camera.key`와 Django의 `CAMERA_KEY`가 같아야 사진을 보낼 수 있습니다.

1. 키를 만듭니다. 이미 `camera.key`가 있으면 그대로 두고 값만 보여 줍니다.

   ```powershell
   .\.venv\Scripts\python.exe -c "import win_camera_auto as w; print(w.read_key())"
   ```

2. 나온 값을 프로젝트 루트의 `.env`에 넣습니다. `CAMERA_KEY=` 줄이 없으면 새로 추가합니다.

   ```text
   CAMERA_KEY=나온 값
   ```

3. 프로젝트 루트(WSL)에서 Django를 다시 만들어 새 값을 읽게 합니다. `restart`로는 `.env`가 다시 읽히지 않습니다.

   ```bash
   docker compose up -d django
   ```

키는 팀원마다 새로 만들면 되고, 서로 같을 필요가 없습니다. 다른 PC에서 도는 웹에 카메라만 연결할 때는 그 웹의 `CAMERA_KEY`와 같은 값을 `camera.key`에 넣어야 합니다. 비밀번호와 같으니 단체 채팅이나 git에 올리지 마세요.

### AI 판정을 Jetson으로 할 때

기본 설정은 자기 PC의 AI 서버를 쓰므로 이 부분은 건너뛰어도 됩니다. 팀의 Jetson을 쓰려면 Jetson과 같은 네트워크에 있어야 합니다.

1. Jetson의 `AI_SERVICE_KEY`를 담당자에게 개인적으로 받아 `.env`의 `AI_SERVICE_KEY`에 넣습니다. 이 키는 `CAMERA_KEY`와 달리 Jetson과 같아야 합니다.
2. `compose.edge.yaml`에 적힌 주소로 연결되는지 확인합니다. `"status":"ok"`가 나오면 됩니다.

   ```bash
   curl http://<Jetson 주소>:8001/health
   ```

3. Jetson 설정을 더해 켭니다.

   ```bash
   docker compose -f compose.yaml -f compose.override.yaml -f compose.edge.yaml up -d django worker db redis
   ```

### 웹을 Kubernetes로 실행할 때

`.env` 대신 `kimchi-secret`에 넣고 Django를 다시 켭니다 (WSL).

```bash
kubectl -n ai-lab patch secret kimchi-secret -p '{"stringData":{"CAMERA_KEY":"나온 값"}}'
kubectl -n ai-lab rollout restart deploy/django
```

새 코드는 이미지를 다시 빌드해 Minikube에 넣어야 반영됩니다. `<태그>`는 전에 쓰지 않은 이름으로 정합니다.

```bash
docker build -t kimchi-backend:<태그> backend
minikube image load kimchi-backend:<태그>                    # 프로필을 쓰면 -p <프로필 이름> 추가
kubectl -n ai-lab set image deploy/django django=kimchi-backend:<태그>
kubectl -n ai-lab set image deploy/worker worker=kimchi-backend:<태그>
kubectl -n ai-lab exec deploy/django -- python manage.py migrate
```

- `k8s-monitoring`의 YAML은 이미지 태그가 `kimchi-backend:1.0`이라, 나중에 YAML을 다시 `apply`하면 위에서 바꾼 태그가 되돌아갑니다. 그때는 `set image`를 다시 실행합니다.
- YAML의 AI 주소는 클러스터 안의 `ai-server`입니다. Jetson을 쓰려면 `kimchi-secret`의 `AI_SERVICE_KEY`를 Jetson과 같게 바꾸고 주소를 바꿉니다.

  ```bash
  kubectl -n ai-lab set env deploy/worker AI_SERVER_URL=http://<Jetson 주소>:8001
  ```

## 4. 실행

GalaxyView를 닫고 실행합니다. 웹 주소는 자기 환경에 맞게 정합니다.

| 웹 실행 방법 | 주소 |
| --- | --- |
| Docker Compose | `http://127.0.0.1:8000` |
| Kubernetes 포트 연결 | `http://127.0.0.1:18000` (정하지 않으면 이 주소를 씀) |

```powershell
$env:KIMCHI_SERVER = "http://127.0.0.1:8000"       # 이 터미널에서 쓸 웹 주소
.\.venv\Scripts\python.exe .\win_camera_auto.py    # 카메라 프로그램 켜기
```

`카메라 준비 완료`와 `연결 완료 · 웹 버튼을 기다리는 중`이 나오면 성공입니다. 이 창은 켜 둡니다. 끝낼 때는 `Ctrl+C`를 누른 뒤 USB를 뽑습니다.

웹에는 작업자 계정으로 로그인합니다.

- **사진 검사** (`/inspect/photo/`): 파일을 고르지 않고 [AI 검사 실행]을 누르면 1장 찍어 검사합니다.
- **실시간 검사** (`/inspect/live/`): 목록에 카메라 이름이 나오면 [시작]을 누릅니다. 10초마다 1장 찍고, [종료]를 누르면 멈춥니다.

### 카메라 없이 시험하기

사진 검사만 됩니다. 실시간 검사는 카메라가 있어야 시작할 수 있습니다. `photos\test\sent.jpg`에 JPEG 사진을 한 장 넣고 실행합니다.

```powershell
.\.venv\Scripts\python.exe .\win_camera_auto.py --saved
```

## 5. 카메라나 설치 위치가 다를 때

`win_camera_auto.py` 위쪽의 고정값을 바꿉니다. 바꾼 뒤에는 프로그램을 다시 켭니다.

| 값 | 뜻 | 바꿔야 할 때 |
| --- | --- | --- |
| `EXPOSURE_US` | 노출 시간(µs). 클수록 밝음 | 사진이 너무 밝거나 어두울 때 |
| `GAIN_DB` | 밝기 증폭 | 보통 0 그대로 |
| `ROI` | 잘라 쓸 영역 (왼쪽 X, 위쪽 Y, 너비, 높이) | 카메라 높이나 위치가 바뀌었을 때 |
| `MODEL` | 카메라 모델명 | 다른 다흥 카메라를 쓸 때 |

- `ROI`는 센서 전체를 기준으로 한 좌표입니다. GalaxyView에서 카메라의 Width, Height, Offset을 줄였다면 `ROI`가 그 범위 안에 있어야 합니다.
- 다른 다흥 모델은 확인하지 않았습니다. 컬러 형식이 `BayerRG8`이 아니면 `shoot()`의 `PixelFormat`도 바꿔야 합니다.
- 다른 회사 카메라는 SDK가 달라서 촬영 코드(`open_camera`, `shoot`, `camera_state`)를 새로 써야 합니다. 웹 코드는 바꾸지 않아도 됩니다.

## 6. 문제가 생겼을 때

| 메시지 | 해결 방법 |
| --- | --- |
| `gxipy 위치를 확인하세요` | Galaxy SDK를 Python 샘플과 함께 설치했는지 확인 |
| `카메라를 0대 찾았습니다` | USB 케이블과 `MODEL` 값 확인 |
| `The device has been open` | GalaxyView나 먼저 켠 카메라 프로그램을 끄고 다시 실행 |
| `인증 키가 Django와 다릅니다 (403)` | 3장의 키를 다시 맞추고 `docker compose up -d django` 실행 |
| `Django에 카메라 API가 없거나 … (404)` | `git pull` 후 `docker compose up -d --build` 실행 |
| `Django에 연결할 수 없습니다` | 웹이 켜져 있는지, `KIMCHI_SERVER` 주소가 맞는지 확인 |
| `ROI가 촬영 범위 밖입니다` | 5장의 `ROI`와 GalaxyView의 Width, Height, Offset 확인 |
| 웹에 "검사 실패" 또는 결과가 안 나옴 | 카메라는 정상. AI 서버(또는 Jetson)가 켜져 있는지, `AI_SERVICE_KEY`가 같은지 확인 |
| 웹에 "카메라 프로그램이 꺼져 있습니다" | 이 프로그램이 켜져 있고 `KIMCHI_SERVER`가 지금 보는 웹 주소인지 확인 |
