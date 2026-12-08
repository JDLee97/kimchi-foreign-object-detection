"""
03c_move_green_onion.py — 03 실행 뒤 파(Class 6) 사진을 Train → Val·Test 로 직접 이동

03 의 자동 배정 결과는 그대로 두고, 아래 사진만 data/yolo 와 manifests 에서 split 을 바꾼다.
03 을 다시 돌리면 원래대로 돌아가므로 03 → 03c 순서로 실행.
"""
import shutil
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
YOLO = PROJECT_ROOT / "data" / "yolo"
MAN = PROJECT_ROOT / "manifests"

MOVES = {
    "250410_144834943618": "val",    # 파 (T01)
    "250410_145037640704": "val",    # 파 (T02)
    "250410_150949043386": "test",   # 파 (T08)
    "250410_151029696229": "test",   # 파 (T08)
}


def main():
    m = pd.read_csv(MAN / "split_manifest.csv", encoding="utf-8-sig")
    for stem, dst in MOVES.items():
        row = m.index[m["image_name"] == f"{stem}.jpg"]
        if len(row) != 1:
            raise SystemExit(f"manifest에 없음: {stem}")
        src = m.at[row[0], "split"]
        if src == dst:
            print(f"이미 {dst}: {stem}")
            continue
        if src != "train":
            raise SystemExit(f"{stem} 은 {src} 에 있음 (train 만 옮김)")
        for kind, ext in (("images", ".jpg"), ("labels", ".txt")):
            shutil.move(YOLO / kind / src / f"{stem}{ext}", YOLO / kind / dst / f"{stem}{ext}")
        m.at[row[0], "split"] = dst
        for col in ("yolo_image_path", "yolo_label_path"):
            m.at[row[0], col] = m.at[row[0], col].replace(f"/{src}/", f"/{dst}/")
        print(f"{stem}: {src} → {dst}")

    m.to_csv(MAN / "split_manifest.csv", index=False, encoding="utf-8-sig")
    for sp in ("train", "val", "test", "bridge_holdout"):
        m[m["split"] == sp].to_csv(MAN / f"{sp}.csv", index=False, encoding="utf-8-sig")
        n = len(list((YOLO / "images" / sp).glob("*.jpg"))) if sp != "bridge_holdout" else None
        print(f"{sp}: manifest {int((m['split'] == sp).sum())}장" + (f" · data/yolo {n}장" if n is not None else ""))
    for c in (YOLO / "labels").glob("*.cache"):
        c.unlink()


if __name__ == "__main__":
    main()
