"""
tests/test_split_builder.py — src/split_builder.py 테스트

project8 폴더에서 실행:
    pytest -q tests/test_split_builder.py
"""
import csv
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]          # project8/
sys.path.insert(0, str(ROOT))

from src import split_builder as sb  # noqa: E402
from src.split_builder import CLASS_NAMES, DEFAULT_POLICY, SPLITS, SplitError  # noqa: E402

MANIFESTS = ROOT / "manifests"
RATIOS = {"train": 0.733, "val": 0.10, "test": 0.067, "bridge_holdout": 0.10}   # split_v1 목표 비율 (test ≈ 60장)


# ---------------------------------------------------------------- 가짜 manifest
COLS = ["relative_path", "image_name", "label_name", "label_relative_path", "source_dataset",
        "original_split", "scene_type", "final_bbox_count", "issue", "note"]


def make_manifest(root: Path, times, labels=None, note=None):
    """times: 'YYMMDD_HHMMSSffffff' 목록. labels: {이름: [(cls, x, y, w, h), ...]}"""
    labels = labels or {}
    (root / "labels").mkdir(parents=True, exist_ok=True)
    (root / "images").mkdir(parents=True, exist_ok=True)
    rows = []
    for t in times:
        boxes = labels.get(t, [])
        (root / "images" / f"{t}.jpg").write_bytes(t.encode())      # 가짜 이미지 (MD5 가 서로 다르게)
        (root / "labels" / f"{t}.txt").write_text(
            "".join(f"{c} {x} {y} {w} {h}\n" for c, x, y, w, h in boxes), encoding="utf-8")
        rows.append({"relative_path": f"images/{t}.jpg", "image_name": f"{t}.jpg",
                     "label_name": f"{t}.txt", "label_relative_path": f"labels/{t}.txt",
                     "source_dataset": "이물검출_학습데이터1", "original_split": "train",
                     "scene_type": "kimchi_with_target", "final_bbox_count": len(boxes),
                     "issue": "", "note": (note or {}).get(t, "")})
    man = root / "manifest_final.csv"
    with open(man, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)
    return man


def load(tmp_path, times, **kw):
    man = make_manifest(tmp_path, times, **kw)
    return sb.load(man, tmp_path, sb._merge(DEFAULT_POLICY, {}), expected_total=len(times))


# ---------------------------------------------------------------- 상수
def test_split_names():
    assert SPLITS == ["train", "val", "test", "bridge_holdout"]


def test_default_ratios_test_about_60_of_900():
    t = sb._auto_targets(DEFAULT_POLICY["assignment"])
    assert t.round(3).tolist() == [0.733, 0.1, 0.067, 0.1]
    assert round(900 * t[2]) == 60


def test_auto_targets_reject_bad_ratios():
    with pytest.raises(SplitError):
        sb._auto_targets({"ratios": {"train": 0.5}})
    with pytest.raises(SplitError):
        sb._auto_targets({"ratios": {"val": 0.6, "test": 0.5}})


def _fake_groups(n=40):
    """묶음 n개 · 장수 5~14 · Class 5·6 이 일부 묶음에만 있음"""
    rows = []
    for i in range(n):
        rows.append({"group_id": f"T{i:02d}", "n_images": 5 + i % 10,
                     **{f"obj_{c}": (i % 3) + 1 for c in ["0", "1", "2", "3"]},
                     "obj_5": 4 if i % 4 == 0 else 0, "obj_6": 6 if i % 7 == 0 else 0,
                     "bg_images": 1 if i % 5 == 0 else 0, "d1": 3, "ambiguous": 0,
                     "train_only": i in (1, 2)})
    return pd.DataFrame(rows).set_index("group_id")


def test_auto_assign_is_deterministic_and_whole_groups():
    gt = _fake_groups()
    pol = sb._merge(DEFAULT_POLICY, {"assignment": {"restarts": 5, "iters": 800}})
    r1 = sb.step3_assign(gt, pol, [])
    r2 = sb.step3_assign(gt, pol, [])
    assert r1 == r2                                         # seed 고정 → 같은 결과
    assert set(r1) == set(gt.index)                         # 모든 묶음이 정확히 하나의 split
    assert set(r1.values()) == set(SPLITS)
    assert r1["T01"] == r1["T02"] == "train"              # train_only 묶음은 Train 고정


def test_auto_assign_close_to_ratios():
    gt = _fake_groups()
    pol = sb._merge(DEFAULT_POLICY, {"assignment": {"restarts": 5, "iters": 800}})
    role = sb.step3_assign(gt, pol, [])
    total = gt["n_images"].sum()
    for s, want in zip(SPLITS, RATIOS.values()):
        got = gt.loc[[g for g, r in role.items() if r == s], "n_images"].sum() / total
        assert abs(got - want) < 0.05, (s, got)


def test_class_names_are_real_names():
    assert sorted(CLASS_NAMES) == list(range(7))
    assert not any(v.startswith("class_") for v in CLASS_NAMES.values())
    assert DEFAULT_POLICY["export"]["class_names"] == CLASS_NAMES


# ---------------------------------------------------------------- 준비 단계
def test_capture_time_from_file_name():
    assert sb._capture_time("250410_144403911987.jpg") == pd.Timestamp("2025-04-10 14:44:03.911987")
    with pytest.raises(SplitError):
        sb._capture_time("no_time.jpg")


def test_load_reads_labels_and_flags(tmp_path):
    times = ["250410_090000000000", "250410_090010000000"]
    df = load(tmp_path, times, labels={times[0]: [(3, .5, .5, .1, .1), (6, .2, .2, .1, .1)], times[1]: []},
              note={times[1]: "REVIEW 필요"})
    assert df.loc[0, "_classes"] == ["3", "6"]
    assert list(df["is_background"]) == [False, True]
    assert list(df["label_ambiguous"]) == [False, True]


def test_load_checks_row_count(tmp_path):
    man = make_manifest(tmp_path, ["250410_090000000000"])
    with pytest.raises(SplitError):
        sb.load(man, tmp_path, sb._merge(DEFAULT_POLICY, {}), expected_total=900)


# ---------------------------------------------------------------- [1단계] 묶음
def test_new_group_after_5_minute_gap(tmp_path):
    times = ["250410_090000000000", "250410_090100000000",   # 1분 간격 → 같은 묶음
             "250410_091000000000", "250410_091030000000"]   # 9분 쉼 → 새 묶음
    df = load(tmp_path, times)
    df = sb.step1_make_groups(df, 300, sb._merge(DEFAULT_POLICY, {"scene_pair": {"enabled": False}}), [], [])
    assert list(df["time_group"]) == ["T00", "T00", "T01", "T01"]


# ---------------------------------------------------------------- [6-4] dataset.yaml
def test_write_dataset_yaml_relative_paths(tmp_path):
    y = sb.write_dataset_yaml(tmp_path, DEFAULT_POLICY)
    d = yaml.safe_load(y.read_text(encoding="utf-8"))
    assert "path" not in d
    assert d["train"] == "../data/yolo/images/train"
    assert d["val"] == "../data/yolo/images/val"
    assert d["test"] == "../data/yolo/images/test"
    assert d["names"] == CLASS_NAMES


def test_saved_dataset_yaml():
    d = yaml.safe_load((ROOT / "configs" / "dataset.yaml").read_text(encoding="utf-8"))
    assert "path" not in d
    assert d["train"].startswith("../data/yolo/images/")
    assert d["names"] == CLASS_NAMES


# ---------------------------------------------------------------- 저장된 Split 결과 (산출물 1)
@pytest.fixture(scope="module")
def saved():
    p = MANIFESTS / "split_manifest.csv"
    if not p.exists():
        pytest.skip("manifests/split_manifest.csv 없음 — scripts/03_build_split.py 먼저 실행")
    return pd.read_csv(p, encoding="utf-8-sig")


def test_saved_split_sizes(saved):
    """split_v1: 비율 자동 배정 → 장수가 목표 비율 ±5%p 안"""
    share = saved["split"].value_counts(normalize=True).to_dict()
    for s, want in RATIOS.items():
        assert abs(share.get(s, 0) - want) < 0.05, (s, share.get(s))


def test_saved_split_files_match(saved):
    for s in SPLITS:
        part = pd.read_csv(MANIFESTS / f"{s}.csv", encoding="utf-8-sig")
        assert set(part["image_name"]) == set(saved.loc[saved["split"] == s, "image_name"])


def test_saved_no_group_leakage(saved):
    assert (saved.groupby("group_id")["split"].nunique() == 1).all()
    assert (saved.groupby("time_group")["split"].nunique() == 1).all()


def test_saved_uses_latest_ledger(saved):
    """main 최신 장부(manifest_final.csv): scene_type none 2장"""
    assert (saved["scene_type"] == "none").sum() == 2
