# Split 기록 — split_v1

- 정책: group_auto_v1 · gap 60s · 비율 자동 배정 (묶음 쪼개기 없음)
- 산출물 1: manifests/split_manifest.csv, train.csv, val.csv, test.csv, bridge_holdout.csv
- split_manifest.csv SHA256: `5866473b81281bc6dcb607b296dc05bed7386a00921a414f79815e7d5e24ad43`

## 묶음과 배정

```
group_id  n_images dates         scene_mode class_union  n_objects  empty_ratio  d1  ambiguous          split
     T00         3 04-10 kimchi_with_target         5 6         16        0.000   2          0          train
     T01         1 04-10 kimchi_with_target           6          5        0.000   1          0          train
     T02         1 04-10 kimchi_with_target         5 6          5        0.000   1          0          train
     T03         1 04-10 kimchi_with_target           6          5        0.000   0          0 bridge_holdout
     T04         1 04-10 kimchi_with_target           6          5        0.000   1          0 bridge_holdout
     T05         2 04-10 kimchi_with_target           6          9        0.000   1          0 bridge_holdout
     T06         1 04-10 kimchi_with_target           6          5        0.000   1          0          train
     T07        12 04-10 kimchi_with_target         5 6         61        0.000  11          0          train
     T08         2 04-10 kimchi_with_target           6         10        0.000   2          0          train
     T09        16 04-10 kimchi_with_target           6         80        0.000  12          0          train
      M0         5 04-10 kimchi_with_target           6         25        0.000   4          0            val
      M1         5 04-10 kimchi_with_target           6         25        0.000   4          0           test
     T10         1 04-10      normal_kimchi                      0        1.000   1          0          train
     T11        10 04-10      normal_kimchi                      0        1.000   7          0          train
     T12         1 04-10      normal_kimchi                      0        1.000   1          0          train
     T13        13 04-10      normal_kimchi                      0        1.000  11          0          train
     T14         2 04-10 kimchi_with_target         0 1          8        0.000   1          0            val
     T15         2 04-10 kimchi_with_target       0 2 5          7        0.000   2          0            val
     T16         3 04-10 kimchi_with_target       1 2 5         11        0.000   2          0           test
     T17         5 04-10 kimchi_with_target     0 1 2 5         21        0.000   5          0          train
     T18         3 04-10 kimchi_with_target           1          9        0.000   2          0          train
     T19         5 04-10 kimchi_with_target       1 3 5         16        0.000   4          0           test
     T20         3 04-10 kimchi_with_target         0 2          9        0.000   3          0          train
     T21         2 04-10 kimchi_with_target         0 2          5        0.000   1          0           test
     T22         8 04-10 kimchi_with_target         2 5         48        0.000   8          1            val
     T23         7 04-10 kimchi_with_target         2 5         37        0.000   4          0 bridge_holdout
     T24         3 04-10 kimchi_with_target           2         16        0.000   2          0          train
     T25         1 04-10 kimchi_with_target           2          7        0.000   1          0          train
     T26         3 04-10 kimchi_with_target           2         16        0.000   1          0           test
     T27         3 04-10 kimchi_with_target           2         15        0.000   2          0          train
     T28         5 04-10 kimchi_with_target     0 1 2 5         21        0.000   5          0          train
     T29         5 04-10 kimchi_with_target       1 2 5         27        0.000   4          0          train
     T30         3 04-10 kimchi_with_target     1 2 3 5         16        0.000   1          0           test
     T31         1 04-10 kimchi_with_target       1 2 3          5        0.000   1          0          train
     T32         1 04-10 kimchi_with_target       1 2 3          5        0.000   0          0           test
     T33         2 04-10 kimchi_with_target       1 2 5         11        0.000   0          0          train
     T34         3 04-10 kimchi_with_target     0 1 2 5         17        0.000   3          0          train
     T35         5 04-10 kimchi_with_target       0 2 5         28        0.000   3          0            val
     T36         1 04-11 kimchi_with_target         1 5          6        0.000   0          1          train
     T37         1 04-11 kimchi_with_target           1          5        0.000   0          0          train
     T38         1 04-11 kimchi_with_target         1 5          6        0.000   1          1          train
     T39         1 04-11 kimchi_with_target         1 5          6        0.000   1          0          train
     T40         1 04-11 kimchi_with_target           1          5        0.000   1          0 bridge_holdout
     T41        17 04-11 kimchi_with_target         1 5         93        0.000  12          1          train
     T42         1 04-11 kimchi_with_target           1          5        0.000   1          0          train
     T43         1 04-11 kimchi_with_target           1          5        0.000   0          0          train
     T44        24 04-11 kimchi_with_target   0 1 2 3 5        116        0.000  21          0 bridge_holdout
     T45         1 04-11 kimchi_with_target           1          5        0.000   1          0          train
     T46        17 04-11 kimchi_with_target         1 5         90        0.000  15          0          train
     T47        16 04-11 kimchi_with_target   0 1 2 3 5         82        0.000  15          1           test
     T48        10 04-11 kimchi_with_target     0 1 2 3         48        0.000   6          0 bridge_holdout
     T49         7 04-11 kimchi_with_target     0 1 2 5         41        0.000   5          0          train
     T50         5 04-11 kimchi_with_target         1 5         31        0.000   2          0          train
     T51        16 04-11 kimchi_with_target         1 5        106        0.000  14          0          train
     T52         2 04-11 kimchi_with_target         1 5         16        0.000   2          0            val
     T53         1 04-11 kimchi_with_target           1          8        0.000   1          0          train
     T54         1 04-11 kimchi_with_target           1          8        0.000   1          0 bridge_holdout
     T55         1 04-11 kimchi_with_target           1          5        0.000   1          0          train
     T56         8 04-11 kimchi_with_target   0 1 2 3 5         53        0.000   8          0          train
     T57         2 04-11 kimchi_with_target       0 1 2         14        0.000   1          0          train
     T58        10 04-11 kimchi_with_target   0 1 2 3 5         65        0.000   8          0            val
     T59         5 04-11 kimchi_with_target   0 1 2 3 5         32        0.000   4          0 bridge_holdout
     T60         3 04-11 kimchi_with_target         1 5         19        0.000   3          0          train
     T61         3 04-11 kimchi_with_target         1 5         18        0.000   2          1          train
     T62         8 04-11 kimchi_with_target         1 5         47        0.000   7          0          train
     T63        11 04-11 kimchi_with_target         1 5         63        0.000   9          0          train
     T64         2 04-11 kimchi_with_target         1 5          9        0.000   2          0          train
     T65         1 04-11 kimchi_with_target       1 2 5          6        0.000   1          0          train
     T66         1 04-11 kimchi_with_target       1 2 5          5        0.000   1          0           test
     T67         2 04-11 kimchi_with_target   0 1 2 3 5         14        0.000   2          0            val
     T68        13 04-11 kimchi_with_target   0 1 2 3 5         69        0.000  11          0            val
     T69         1 04-11 kimchi_with_target       0 1 2          4        0.000   1          0          train
     T70         5 04-11 kimchi_with_target     0 1 2 3         24        0.000   4          0          train
     T71         2 04-11 kimchi_with_target           5         10        0.000   2          0            val
     T72        20 04-11 kimchi_with_target         1 5        108        0.000  17          0          train
     T73         4 04-11 kimchi_with_target       1 2 5         21        0.000   4          0          train
     T74         5 04-11 kimchi_with_target     0 1 2 5         28        0.000   2          0            val
     T75         1 04-11 kimchi_with_target       1 2 5          5        0.000   1          0           test
     T76         1 04-11 kimchi_with_target       1 2 5          5        0.000   1          0          train
     T77         1 04-11 kimchi_with_target       2 3 5          5        0.000   1          0            val
     T78         2 04-11 kimchi_with_target       1 2 5          9        0.000   2          0 bridge_holdout
     T79         1 04-11 kimchi_with_target         1 5          6        0.000   1          0          train
     T80         1 04-11 kimchi_with_target       1 3 5          6        0.000   0          0           test
     T81         5 04-11 kimchi_with_target     1 2 3 5         27        0.000   3          0           test
     T82         7 04-11 kimchi_with_target     1 2 3 5         37        0.000   5          0 bridge_holdout
     T83         2 04-24 kimchi_with_target         2 5         12        0.000   1          0          train
     T84        44 04-24 kimchi_with_target   0 1 2 3 5        288        0.000  35          0          train
     T85         4 04-24 kimchi_with_target         2 3         17        0.000   3          0 bridge_holdout
     T86        25 04-24 kimchi_with_target         1 5        141        0.000  21          0          train
     T87        15 04-24 kimchi_with_target     0 1 2 5         85        0.000  10          0          train
     T88         5 04-24 kimchi_with_target     0 1 3 5         23        0.000   4          0            val
     T89         5 04-24 kimchi_with_target       1 2 5         27        0.000   5          0          train
     T90        35 04-24 kimchi_with_target   0 1 2 3 5        200        0.000  28         17          train
     T91         2 04-24 kimchi_with_target       0 1 5         11        0.000   1          0 bridge_holdout
     T92        13 04-24 kimchi_with_target   0 1 2 3 5         73        0.000  11          4          train
     T93        50 04-24 kimchi_with_target   0 1 2 3 5        288        0.000  43          0          train
     T94         3 04-24 kimchi_with_target         2 5         19        0.000   1          0          train
     T95        23 04-24 kimchi_with_target       1 2 5        139        0.000  18          0          train
     T96         9 04-24 kimchi_with_target     0 1 2 5         48        0.000   1          0           test
     T97         5 04-24 kimchi_with_target     0 1 2 5         22        0.000   0          0            val
     T98        10 04-24 kimchi_with_target     1 2 3 5         52        0.000   0          0 bridge_holdout
     T99        50 04-24 kimchi_with_target   0 1 2 3 5        240        0.000   0          1          train
    T100        45 04-24 kimchi_with_target   0 1 2 3 5        239        0.000   0          0          train
    T101         5 04-24 kimchi_with_target       0 1 2         27        0.000   0          0           test
    T102         5 05-13        object_only           1         14        0.000   0          0          train
    T103         8 05-13        object_only       1 2 3         29        0.000   0          0          train
    T104       132 05-13        object_only     0 1 2 3        387        0.008   0          0          train
    T105         5 05-13        object_only       0 1 2         19        0.000   0          0          train
```

## split별 분포

```
         split  images  groups  d1_pct  empty_pct  ambiguous                   dates  scene:kimchi_with_target  scene:object_only  scene:normal_kimchi  class:0  class:1  class:2  class:3  class:5  class:6
         train     696      66    52.6        3.7         26 04-10,04-11,04-24,05-13                       521                151                   24      629     1217      686      299      339      179
           val      67      14    74.6        0.0          1       04-10,04-11,04-24                        67                  0                    0       42      141       92       19       49       25
          test      60      14    56.7        0.0          1       04-10,04-11,04-24                        60                  0                    0       20      134       65       22       28       25
bridge_holdout      77      14    64.9        0.0          0       04-10,04-11,04-24                        77                  0                    0       18      173       94       38       49       19
```

## 평가할 수 있는가 (Val·Test에 있는지)

```
                   항목  train  val  test  bridge_holdout 평가 가장 많은 묶음
              Class 0    629   42    20              18 가능  T93 26%
              Class 1   1217  141   134             173 가능  T104 8%
              Class 2    686   92    65              94 가능  T84 24%
              Class 3    299   19    22              38 가능  T99 46%
              Class 5    339   49    28              49 가능  T72 23%
              Class 6    179   25    25              19 가능  T09 32%
장면 kimchi_with_target    521   67    60              77 가능   T93 7%
     장면 normal_kimchi     24    0     0               0 불가  T13 54%
       장면 object_only    151    0     0               0 불가 T104 87%
```

## Class × bbox 크기

```
         split class  objects  small  small_pct  medium  medium_pct  large  large_pct
           all     0      709    236       33.3     236        33.3    237       33.4
bridge_holdout     0       18      2       11.1      13        72.2      3       16.7
          test     0       20     15       75.0       5        25.0      0        0.0
         train     0      629    208       33.1     207        32.9    214       34.0
           val     0       42     11       26.2      11        26.2     20       47.6
           all     1     1665    555       33.3     555        33.3    555       33.3
bridge_holdout     1      173     87       50.3      36        20.8     50       28.9
          test     1      134     18       13.4      60        44.8     56       41.8
         train     1     1217    397       32.6     416        34.2    404       33.2
           val     1      141     53       37.6      43        30.5     45       31.9
           all     2      937    312       33.3     312        33.3    313       33.4
bridge_holdout     2       94     22       23.4      41        43.6     31       33.0
          test     2       65     22       33.8      29        44.6     14       21.5
         train     2      686    235       34.3     218        31.8    233       34.0
           val     2       92     33       35.9      24        26.1     35       38.0
           all     3      378    126       33.3     126        33.3    126       33.3
bridge_holdout     3       38      8       21.1      18        47.4     12       31.6
          test     3       22      4       18.2       4        18.2     14       63.6
         train     3      299    108       36.1     100        33.4     91       30.4
           val     3       19      6       31.6       4        21.1      9       47.4
           all     5      465    155       33.3     155        33.3    155       33.3
bridge_holdout     5       49     13       26.5      12        24.5     24       49.0
          test     5       28      6       21.4      10        35.7     12       42.9
         train     5      339    124       36.6     117        34.5     98       28.9
           val     5       49     12       24.5      16        32.7     21       42.9
           all     6      248     83       33.5      82        33.1     83       33.5
bridge_holdout     6       19      9       47.4       1         5.3      9       47.4
          test     6       25     11       44.0      11        44.0      3       12.0
         train     6      179     56       31.3      61        34.1     62       34.6
           val     6       25      7       28.0       9        36.0      9       36.0
```

## 검증

- ✅ 모든 이미지가 하나의 split에만 속함
- ✅ 같은 group_id가 여러 split에 걸치지 않음
- ✅ 같은 time_group이 여러 split에 걸치지 않음 (예외 없음)
- ✅ Train·Val과 Test에 같은 이미지 없음
- ✅ Bridge가 다른 split과 겹치지 않음
- ✅ Class 0: Train 박스가 가장 많음
- ✅ Class 1: Train 박스가 가장 많음
- ✅ Class 2: Train 박스가 가장 많음
- ✅ Class 3: Train 박스가 가장 많음
- ✅ Class 5: Train 박스가 가장 많음
- ✅ Class 6: Train 박스가 가장 많음
- ✅ manifests/train.csv 저장 (696장)
- ✅ manifests/val.csv 저장 (67장)
- ✅ manifests/test.csv 저장 (60장)
- ✅ manifests/bridge_holdout.csv 저장 (77장)
- ✅ split_manifest.csv = 네 파일의 합 (겹침 없음)
- ✅ train 폴더 복사 (696장)
- ✅ val 폴더 복사 (67장)
- ✅ test 폴더 복사 (60장)
- ✅ bridge_holdout 폴더 복사 (77장)

## 확인 필요

- Test·Bridge의 애매한 라벨 → eval_exclude=True: 250411_110403647899.jpg
- [4-5] bridge_holdout Class 0 크기 분포가 전체와 39%p 다름 (small 11.1% / medium 72.2% / large 16.7%)
- [4-5] test Class 0 크기 분포가 전체와 42%p 다름 (small 75.0% / medium 25.0% / large 0.0%)
- [4-5] test Class 3 크기 분포가 전체와 30%p 다름 (small 18.2% / medium 18.2% / large 63.6%)

## 실행 로그

- [1-2] Δt > 60s 기준 time_group 106개
- [1-2b] 250410_152232188708 ~ 250410_152458884244 5장 → M0 (val 고정)
- [1-2b] 250410_152531781799 ~ 250410_152802371370 5장 → M1 (test 고정)
- [1-3] group_id 108개
- [1-4] 묶음 크기: 최소 1 · 중앙값 3 · 최대 132장
- [3단계] 자동 배정 · 목표 train 73% / val 10% / test 7% / bridge_holdout 10% · seed 42 · 점수 0.4568
- [3단계] train 696장 (77.3%) · 묶음 66개
- [3단계] val 67장 (7.4%) · 묶음 14개
- [3단계] test 60장 (6.7%) · 묶음 14개
- [3단계] bridge_holdout 77장 (8.6%) · 묶음 14개
- [5단계] manifests/ 저장
