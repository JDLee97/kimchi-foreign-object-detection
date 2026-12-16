"""사진 1장 Detection: Baseline Weight 로 이물 BBox + Class + Confidence 를 그린 사진 1장을 만든다.

입력: data/ 바로 아래 jpg 1장 (--image 로 직접 지정 가능)
모델: models/baseline/baseline_best.pt (06_train_baseline.py 결과, --weights 로 변경 가능)
출력: data/<원본이름>_pred.jpg

    python scripts/16_predict_one.py
    python scripts/16_predict_one.py --image data/xxx.jpg --weights models/final/final_best.pt --conf 0.25
"""
import argparse
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_WEIGHTS = PROJECT_ROOT / "models" / "baseline" / "baseline_best.pt"


def find_one_image():
    """data/ 바로 아래 jpg 1장 (결과 파일 *_pred.jpg 는 제외)"""
    images = sorted(
        p for p in DATA_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg") and not p.stem.endswith("_pred")
    )
    if len(images) != 1:
        sys.exit(f"data/ 바로 아래 jpg 가 1장이어야 합니다. 지금 {len(images)}장: {[p.name for p in images]}")
    return images[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", type=Path, default=None, help="입력 사진 (기본: data/ 의 jpg 1장)")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS, help="학습된 Weight 경로")
    parser.add_argument("--imgsz", type=int, default=640, help="학습 때와 같은 값 (baseline=640)")
    parser.add_argument("--conf", type=float, default=0.25, help="이 값 미만 confidence 는 그리지 않음")
    args = parser.parse_args()

    image = args.image or find_one_image()
    if not image.exists():
        sys.exit(f"사진이 없습니다: {image}")
    if not args.weights.exists():
        sys.exit(f"Weight 가 없습니다: {args.weights}")

    model = YOLO(str(args.weights))
    result = model.predict(str(image), imgsz=args.imgsz, conf=args.conf, verbose=False)[0]

    # result.plot(): BBox + "class confidence" 라벨을 그린 BGR 이미지
    out = DATA_DIR / f"{image.stem}_pred.jpg"
    cv2.imwrite(str(out), result.plot(line_width=2))

    names = result.names
    print(f"입력: {image}")
    print(f"모델: {args.weights}")
    print(f"검출 {len(result.boxes)}개 (conf >= {args.conf})")
    for cls_id, conf in zip(result.boxes.cls.tolist(), result.boxes.conf.tolist()):
        print(f"  {int(cls_id)} {names[int(cls_id)]}  {conf:.2f}")
    print(f"출력: {out}")


if __name__ == "__main__":
    main()
