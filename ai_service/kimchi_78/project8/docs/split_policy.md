# Split 정책 및 버전 변경 기록

- 기준일: 2026-12-08
- Policy Version : `group_auto_v1` · Dataset Version : `split_v1` · 대상: 교과 7 FINAL 900장
- 실행 : `scripts/03_build_split.py` (정책 값은 이 파일의 `POLICY`, 기본값은 `src/split_builder.py`의 `DEFAULT_POLICY`)
- 결과 : [split_report.md](split_report.md) · 자동 기록 `reports/split_report.md`


## 1. 그룹 분할 정책 (split_v1)

| 항목 | 결정·적용 방식 |
|---|---|
| 기본 묶음 | 파일명 촬영 시각 순 정렬 후 **Δt > 60초**면 새 묶음 (time_group 106개) |
| 60초 근거 | 연속 촬영 간격 중앙값 38.6초 · 899개 간격 중 30~60초가 509개 → 60초 넘게 끊기면 다른 장면으로 봄. 300초(v4)는 18묶음뿐이라 Class 6이 한 묶음에 100% 몰려 평가 불가였음 |
| 묶음 병합 | 같은 파일(MD5) · 같은 위치·다른 이물 배치(BBox 배치 IoU ≥ 0.8, 작은 묶음의 20% 이상) → 같은 group_id |
| 배정 단위 | 확정된 묶음 전체 (묶음은 쪼개지 않음. 예외는 아래 Class 6 수동 구간) |
| 배정 방식 | **자동 배정** (seed 42). 장수 · Class별 BBox · 정상 김치 · 출처(데이터1) 비율을 동시에 맞추는 조합을 탐색 |
| 장수 규칙 | Train은 **많을수록 좋음**(73.3% 미만일 때만 벌점) · Val·Bridge는 최대 10% · Test는 약 60장(6.7%) |
| 평가 가능 조건 | Class별 BBox Val ≥ 5 · **Test ≥ 10** · Bridge ≥ 5 (미만이면 배정 벌점) |
| Train 고정 장면 | `object_only`(이물만) · `normal_kimchi`(정상 김치) 사진이 있는 묶음은 Train 고정 → 두 장면은 Val·Test 점수를 내지 않음 |
| 수동 구간 | Class 6(파·고추)는 04-10 14:44~15:28 연속 촬영에만 있어 자동 배정으로는 Val·Test에 고루 안 들어감. 붉은고추(T09) 25장: 03 `manual_ranges`로 앞 15장 Train · 다음 5장 Val(M0) · 끝 5장 Test(M1) (Test가 Train과 맞닿지 않게). 파: 03 실행 **뒤** `scripts/03c_move_green_onion.py`로 T01·T02 2장 Val · T08 2장 Test 직접 이동 (다른 묶음 배정은 안 바뀜) |
| 평가 제외 | Test·Bridge의 애매한 라벨(issue·note 키워드)은 `eval_exclude=True` |
| 별도 점검 | pHash 유사 사진은 `scripts/03b_check_phash.py`로 따로 확인 (`reports/phash_check.csv`) |
| 보존 | RAW·FINAL 보호, Bridge는 dataset.yaml에서 제외. 덮어쓰기 전 기존 결과는 `backup/split_<시각>/`으로 이동 |


## 2. split 역할별 수량 및 사용 목적

| split | 이미지 | 묶음 | 사용 목적 |
|---|---:|---:|---|
| Train | 692 | 63 | 모델 학습 |
| Val | 69 | 16 | 개발 중 성능 비교·개선 및 모델 선택 |
| Frozen Test | 62 | 15 | 모델 선택 이후 최종 평가 1회 |
| Bridge | 77 | 14 | 이후 교과 연결 평가를 위해 별도 보존 |
| 합계 | 900 | 108 | (병합 후 묶음 + 붉은고추 구간 M0·M1) · 실행 순서 03 → 03c |


## 3. 산출물(split_manifest.csv) 설명

- `split` · `group_id`(병합 후 배정 묶음) · `time_group`(60초 기본 묶음, 붉은고추 구간은 M0·M1) · `capture_time` · `delta_t` · `eval_exclude` · `yolo_image_path` · `yolo_label_path` · `dataset_version` · `policy_version` 이 앞쪽 열.
- v4의 `same_bundle_split` 열은 쓰지 않아 삭제.


## 4. 확인된 문제와 한계

| 항목 | 현재 상태·대응 |
|---|---|
| 수동 구간 경계 | 파·붉은고추 Val·Test 사진은 Train 사진과 같은 촬영 세션이라 비슷할 수 있음 (붉은고추 경계는 약 35초 간격). 누수 검사는 M0·M1을 독립 묶음으로 보고 통과시키므로 **사람이 정한 예외**로 기록 |
| 장면 평가 불가 | object_only 151장 · normal_kimchi 24장 전부 Train → 두 장면은 Val·Test 점수 없음 (오탐 확인 불가) |
| pHash 유사 쌍 | 거리 5 이하(거의 같음) 0쌍. 거리 8~10(비슷함) split 간 4쌍 → 사람 확인 필요 (`reports/phash_check.csv`) |
| Class 0 쏠림 | T93 한 묶음이 Class 0의 26% → Train에 배정 (Train 많을수록 좋음 원칙) |
| 크기 분포 | Test Class 0은 small 75%, Class 3은 large 64%로 전체와 다름 → Class·크기별 지표를 표본 수와 함께 보고 |


## 부록. 버전별 문제와 조치

v0.6~v3는 기존 변경 원자료, v4 탐색판~v4-B는 이번 첨부 자료 기준. 한계는 최종 v4-B에 통합.

### v0.6 → MVP

| 문제·원인 | 다음 버전의 조치 |
|---|---|
| 무작위 seed 0~1999에서 배정 조건 충족 실패 | 장수에 맞는 그룹 조합을 탐색하는 결정적 방식으로 전환 |
| 점수가 장수·출처 차이에 치우쳐 장면·Class 다양성을 반영하지 못함 | 장면 최빈값 × Class 다양성으로 층(stratum)을 만들고 분포 차이를 점수화 |
| 25장 블록 경계에서도 같은 이물이 이어짐 | 5분 간격의 18개 묶음을 기본 단위로 사용 |

### MVP → v2

| 문제·원인 | 다음 버전의 조치 |
|---|---|
| 층 점수만으로 Class·배경 편중을 제어하지 못함 | Class·배경 점수, Val/Test 최소 객체 수, Train 우선 조건과 완화 순서 추가 |
| 원본 validation 활용과 Val의 정상·단독 장면 구성을 요구 | val-first 조각 배정은 누수로 폐기. 그룹 단위 가산점·정상 장면 고정 도입. 단독 장면에는 T17 일부 분리 예외를 별도로 도입 |
| 객체 크기와 같은 위치의 반복 배치를 조사하지 않음 | 크기 분포 집계, 박스 배치 IoU 기반 후보 탐지·병합 추가 |
| 18개 묶음에서 조합 탐색이 오래 걸림 | 3분 간격의 29개 묶음을 시도하고, 장수 합이 맞는 조합만 탐색 |

### v2 → v3

| 문제·원인 | 다음 버전의 조치 |
|---|---|
| 3분 경계가 같은 이물 묶음을 나눔 | 5분 간격·18개 기본 묶음으로 복귀 |
| 공통 크기 구간에서 Class 5가 small에 집중 | Class별 3분위 크기 구간(class_quantile)으로 변경 |
| 그룹 번호와 비슷한 후보 점수에 따라 고정 대상·결과가 달라짐 | 자료상 장면명 기반 Val 지정·역할별 결과 고정 도입 |
| Class 편중과 미확인 유사 이미지 존재 | Class 가중치 1→3, 별도 pHash 점검과 평가 제외 표시 도입 |

### v3 → v4 탐색판

| 문제·원인 | 다음 버전의 조치 |
|---|---|
| T17 일부를 T17_V로 분리해 Train·Val에 같은 이물 세트 배정 | T17 150장 전체를 Train에 두고 조각 생성 제거 |
| same_bundle_split 행을 검증에서 제외 | 기본 묶음·최종 그룹의 단일 split 배정을 예외 없이 검사 |
| T02의 정상 김치 10장을 Val로 보내 Train 배경 표본이 줄어듦 | T02는 Train으로, T01 1장·T03 39장·T07 26장은 Val로 이동 |
| 묶음을 유지하면서 기존 Val 75장을 맞추기 어려움 | Val 66·Train 609로 수량 변경. 당시에는 조합 탐색·점수·완화 조건 유지 |

### v4 탐색판 → v4-B 최종

| 문제·원인 | 다음 버전의 조치 |
|---|---|
| 배정이 정해진 뒤에도 탐색·점수·완화 처리가 남음 | assignment 표대로 직접 배정. 없는 묶음·중복 지정·수량 불일치는 오류 처리 |
| 출력이 kimchi_v4 별도 경로에만 저장되어 후속 코드의 기본 경로와 다름 | 기존 manifests·reports·data·configs 경로 사용. 먼저 검사 후 기존 결과를 backup/split_<시각>/로 이동 |
| Class·장면별 평가 가능 여부와 크기 편중이 드러나지 않음 | coverage·size_distribution 출력 추가. 표본 부족은 평가 불가로 기록 |
| 별도 pHash 점검에 T17_V 전용 처리가 남음 | 첨부 기록상 v4 점검을 경계 검사와 다른 split의 유사 쌍 검사로 정리 |

### v4-B → split_v1 (2026-12-08)

- **문제** : 5분 묶음(18개)은 컨베이어 연속 촬영을 너무 크게 묶어 Class 6이 한 묶음에 100% 몰림 → 붉은고추가 전부 Train, 병해·갈변은 Bridge로 쏠림. 묶음 크기를 사람이 정하는 수동 배정이라 재현이 어려움.
- **조치** : 60초 묶음(106개) + 비율 자동 배정(seed 42). Test 약 60장 · Class별 Test ≥ 10. object_only·normal_kimchi는 Train 고정. 붉은고추 수동 구간(M0·M1) + 03c 파 이동. Train은 많을수록 좋다는 원칙으로 Train 하한만 벌점.
- **결과** : 692 / 69 / 62 / 77 (03 결과 696/67/60/77 + 03c 파 4장 이동) · 6개 Class 모두 Val·Test 평가 가능. 이전 split으로 학습한 baseline·실험 결과는 `backup/`으로 옮기고 다시 학습.
