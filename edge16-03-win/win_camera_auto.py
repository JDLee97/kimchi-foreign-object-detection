"""
웹의 촬영 요청을 받아 카메라로 찍은 사진을 Django로 보내는 프로그램 (Windows)

설치와 실행 방법은 같은 폴더의 README.md를 본다.
켜 두면 1초마다 Django에 요청이 있는지 확인하고, 사진 검사의 [AI 검사 실행]이나
실시간 검사의 [시작]을 누르면 사진을 보낸다. 이후 Worker가 AI 추론을 한다.

  python win_camera_auto.py --saved   카메라 없이, 저장된 사진 중 가장 최근 sent.jpg를 보냄
  python win_camera_auto.py           카메라로 새로 찍어 photos/검사번호/에 저장하고 보냄

Ctrl+C로 끝낸다. 카메라로 찍을 때는 GalaxyView를 닫아 둔다.
"""

import argparse
import importlib.util
import json
import os
import secrets
import sys
import time

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import UUID

import requests

from PIL import Image


# ==================================================
# 고정값: 카메라나 조명 위치가 바뀌면 여기만 수정한다
# ==================================================

EXPOSURE_US = 15000.0                   # 노출 시간(µs). 클수록 밝다
GAIN_DB = 0.0                           # 밝기 증폭. 0이 노이즈가 가장 적다
ROI = (1216, 1336, 2984, 1848)          # 왼쪽 X, 위쪽 Y, 너비, 높이 (픽셀)
MODEL = "ME2S-2440-16U3C"

HOME = Path(__file__).resolve().parent
PHOTOS = HOME / "photos"
SERVER = os.getenv("KIMCHI_SERVER", "http://127.0.0.1:18000").rstrip("/")
API = SERVER + "/api/camera/"


# ==================================================
# 1. 저장된 사진 고르기 (--saved)
# ==================================================

def latest_saved():
    """photos 폴더에서 가장 최근에 저장된 sent.jpg를 찾는다."""

    files = list(PHOTOS.rglob("sent.jpg"))

    if not files:
        raise RuntimeError(f"저장된 사진이 없습니다: {PHOTOS}")

    return max(files, key=lambda p: p.stat().st_mtime)


# ==================================================
# 2. 카메라 촬영
# ==================================================

def load_sdk_env():
    """SDK 환경 변수가 이 터미널에 없으면 Windows 등록값에서 가져온다."""

    if os.name != "nt":
        return

    import winreg

    path = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        for i in range(winreg.QueryInfoKey(key)[1]):
            name, value, _ = winreg.EnumValue(key, i)
            upper = name.upper()

            if upper.startswith(("GALAXY", "GENICAM")):
                os.environ.setdefault(
                    name, winreg.ExpandEnvironmentStrings(value)
                )
            elif upper == "PATH":
                os.environ["PATH"] += (
                    os.pathsep + winreg.ExpandEnvironmentStrings(value)
                )


def load_sdk():
    """다흥카메라 Python SDK(gxipy)를 불러온다."""

    if importlib.util.find_spec("gxipy") is None:
        found = set()

        for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            root = Path(os.getenv(key, "")) / "Daheng Imaging"

            if os.getenv(key) and root.is_dir():
                found.update(
                    p.parent.parent for p in root.rglob("gxipy/__init__.py")
                )

        if len(found) != 1:
            raise RuntimeError(
                f"gxipy 위치를 확인하세요. 후보 {sorted(map(str, found))}"
            )

        sys.path.insert(0, str(found.pop()))

    import gxipy as gx

    return gx


def choose(feature, value):
    """카메라 설정을 바꾸고 적용됐는지 확인한다."""

    if feature.get()[0] != value:
        feature.set(value)

    if feature.get()[0] != value:
        raise RuntimeError("카메라 설정이 적용되지 않았습니다")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def open_camera(gx):
    """카메라를 열고 노출과 Gain을 고정값으로 맞춘다."""

    manager = gx.DeviceManager()
    _, found = manager.update_device_list()
    serials = [
        d["sn"] for d in found
        if d.get("sn") and MODEL in d.get("model_name", "")
    ]

    if len(serials) != 1:
        raise RuntimeError(
            f"카메라를 {len(serials)}대 찾았습니다. USB 연결을 확인하세요."
        )

    cam = manager.open_device_by_sn(serials[0])

    try:
        choose(cam.ExposureMode, gx.GxExposureModeEntry.TIMED)

        # 자동 조절이 켜져 있으면 고정값이 바뀌므로 끈다
        for name in ("ExposureAuto", "GainAuto"):
            try:
                getattr(cam, name).set(gx.GxAutoEntry.OFF)
            except Exception as exc:
                print(name, "끄기 건너뜀:", exc, flush=True)

        cam.ExposureTime.set(EXPOSURE_US)
        cam.Gain.set(GAIN_DB)

        if abs(cam.ExposureTime.get() - EXPOSURE_US) > EXPOSURE_US * 0.01:
            raise RuntimeError("노출값이 적용되지 않았습니다")

    except Exception:
        cam.close_device()
        raise

    return manager, cam, serials[0]


def shoot(gx):
    """새 사진 한 장을 찍어 이미지와 촬영 정보를 돌려준다."""

    # manager는 카메라를 쓰는 동안 사라지지 않게 변수로 잡아 둔다
    manager, cam, sn = open_camera(gx)
    active = False

    try:
        off, on = gx.GxSwitchEntry.OFF, gx.GxSwitchEntry.ON
        sel = gx.GxTriggerSelectorEntry

        choose(cam.AcquisitionMode, gx.GxAcquisitionModeEntry.CONTINUOUS)

        # 다른 촬영 신호 방식이 있으면 꺼 둔다
        burst = getattr(sel, "FRAME_BURST_START", None)

        if (
            burst is not None
            and burst in cam.TriggerSelector.get_range().values()
        ):
            choose(cam.TriggerSelector, burst)
            choose(cam.TriggerMode, off)

        # 명령을 보낼 때만 한 장 찍도록 설정
        choose(cam.TriggerSelector, sel.FRAME_START)
        choose(cam.TriggerMode, off)
        choose(cam.PixelFormat, gx.GxPixelFormatEntry.BAYER_RG8)
        choose(cam.TriggerMode, on)
        choose(cam.TriggerSource, gx.GxTriggerSourceEntry.SOFTWARE)

        cam.stream_on()
        active = True
        stream = cam.data_stream[0]
        time.sleep(0.1)
        stream.flush_queue()

        stamp = now()
        cam.TriggerSoftware.send_command()
        raw = stream.get_image(timeout=5000)

        if (
            raw is None
            or raw.get_status() != gx.GxFrameStatusList.SUCCESS
        ):
            raise RuntimeError("사진이 없거나 프레임이 불완전합니다")

        received = now()
        rgb = raw.convert("RGB")
        pixels = None if rgb is None else rgb.get_numpy_array()

        if pixels is None:
            raise RuntimeError("RGB 변환 실패")

        return Image.fromarray(pixels.copy()), dict(
            source="usb",
            trigger_at=stamp,
            frame_at=received,
            frame_id=int(raw.get_frame_id()),
            sn=sn,
            offset=[int(cam.OffsetX.get()), int(cam.OffsetY.get())],
            exposure_us=float(cam.ExposureTime.get()),
            gain_db=float(cam.Gain.get())
        )

    finally:
        try:
            if active:
                cam.stream_off()
        finally:
            cam.close_device()


def capture(gx, jid):
    """촬영 → 원본 저장 → ROI 자르기 → 2MB 이하 sent.jpg 저장"""

    folder = PHOTOS / str(jid)
    folder.mkdir(parents=True, exist_ok=False)

    im, meta = shoot(gx)
    im.save(folder / "original.jpg", quality=96)
    meta.update(job_id=str(jid), original_size=im.size, sensor_roi=ROI)

    x, y, w, h = ROI
    left, top = x - meta["offset"][0], y - meta["offset"][1]

    if min(left, top) < 0 or left + w > im.width or top + h > im.height:
        raise ValueError("ROI가 촬영 범위 밖입니다. 원본은 저장했습니다.")

    im = im.crop((left, top, left + w, top + h))
    im.thumbnail((1920, 1920), Image.Resampling.LANCZOS)

    for quality in (92, 85, 75):
        buf = BytesIO()
        im.save(buf, "JPEG", quality=quality)

        if buf.tell() <= 2_000_000:
            break
    else:
        raise RuntimeError("전송용 사진 크기 초과")

    path = folder / "sent.jpg"
    path.write_bytes(buf.getvalue())
    meta.update(sent_size=im.size, bytes=buf.tell())
    (folder / "meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )

    return path


# ==================================================
# 3. Django 요청 확인과 전송
# ==================================================

def read_key():
    """Django와 나눠 가진 인증 키를 읽는다. 없으면 만든다."""

    path = HOME / "camera.key"

    if not path.is_file():
        path.write_text(secrets.token_hex(32), encoding="ascii")
        print("camera.key를 새로 만들었습니다. Django에도 같은 키를 넣어야 합니다.")

    return path.read_text(encoding="ascii").strip()


def explain(exc):
    """통신 오류를 해결 방법과 함께 보여 준다."""

    code = getattr(getattr(exc, "response", None), "status_code", None)

    if code == 403:
        return "인증 키가 Django와 다릅니다 (403). CAMERA_KEY를 확인하세요."
    if code == 404:
        return "Django에 카메라 API가 없거나 요청이 만료됐습니다 (404)."
    if isinstance(exc, requests.ConnectionError):
        return f"Django에 연결할 수 없습니다: {SERVER} (웹이 켜져 있는지, KIMCHI_SERVER 주소가 맞는지 확인하세요)"

    return str(exc)


def camera_state(gx):
    """USB에 카메라가 꽂혀 있는지 3초마다 확인해 웹에 알릴 값을 만든다. 카메라를 열지는 않는다."""

    manager = gx.DeviceManager()
    last = {"at": 0.0, "state": "none"}

    def check():
        if time.monotonic() - last["at"] >= 3:
            try:
                _, found = manager.update_device_list()
                ok = any(MODEL in d.get("model_name", "") for d in found)
            except Exception:
                ok = False

            last.update(at=time.monotonic(), state="ready" if ok else "none")

        return {"X-Camera-State": last["state"], "X-Camera-Model": MODEL}

    return check


def serve(get_photo, get_state):
    """요청을 기다리다가 get_photo(검사번호)가 돌려준 사진을 보낸다. get_state()는 카메라 연결 상태."""

    client = requests.Session()
    client.trust_env = False
    client.headers["X-Camera-Key"] = read_key()
    last = None

    while True:
        try:
            r = client.post(API + "claim/", headers=get_state(), timeout=4)
            r.raise_for_status()

            if last != "ok":
                print("연결 완료 · 웹 버튼을 기다리는 중", flush=True)
                last = "ok"

            if r.status_code == 204:
                time.sleep(1)
                continue

            jid = UUID(r.json()["job_id"])

            try:
                path = get_photo(jid)
                photo, source = path.read_bytes(), "usb"
                print("보낼 사진", path, len(photo), "bytes", flush=True)
            except Exception as exc:
                print("사진 준비 실패:", exc, flush=True)
                photo, source = b"", "error"

            r = client.post(
                f"{API}{jid}/", data=photo, timeout=10,
                headers={"X-Source": source, "Content-Type": "image/jpeg"}
            )
            r.raise_for_status()
            print(
                "Django 접수 완료 · 결과는 웹에서 확인"
                if source == "usb" else "Django에 실패를 알렸습니다",
                jid, flush=True
            )

        except (requests.RequestException, ValueError, KeyError) as exc:
            text = explain(exc)

            if text != last:            # 같은 오류는 한 번만 출력
                print("통신 확인:", text, flush=True)
                last = text

            time.sleep(3)


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--saved", action="store_true",
        help="카메라 없이 가장 최근에 저장된 sent.jpg를 보냄"
    )
    args = p.parse_args()

    if args.saved:
        print("저장된 사진 모드 · 지금 보낼 사진", latest_saved(), flush=True)
        serve(lambda jid: latest_saved(), lambda: {"X-Camera-State": "saved"})
        return

    load_sdk_env()
    gx = load_sdk()

    # 시작할 때 카메라를 한 번 열어 문제를 미리 알린다
    manager, cam, sn = open_camera(gx)
    cam.close_device()
    print("카메라 준비 완료", sn, "· 노출", EXPOSURE_US, "· ROI", ROI, flush=True)
    serve(lambda jid: capture(gx, jid), camera_state(gx))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("종료")
    except RuntimeError as exc:
        raise SystemExit(f"{exc}\n카메라 없이 실행하려면 --saved를 붙이세요.")
