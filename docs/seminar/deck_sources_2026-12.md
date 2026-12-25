# 세미나 발표자료의 수치 출처 (2026-12-25)

`DroneMag_Studio_세미나.pptx` (57장)의 슬라이드마다, 화면에 나오는 수치가 어디서 왔는지 적은 목록이다.

## 수치가 들어오는 길

| 약칭 | 무엇 | 만드는 것 |
|---|---|---|
| **A** | `fig/andong_summary.json` | `make_figures_andong.py` (안동 18개 비행 파일을 프로그램으로 처리) |
| **AP** | `fig/andong_process_summary.json` | 같은 스크립트. 프로그램의 `/process` 응답 전체 |
| **G** | `fig/gasado_summary.json` | `make_figures_gasado.py` (가사도 41개 비행 파일 + 청양 파일) |
| **MS** | `fig/methods_summary.json` | `make_figures_methods.py` (고도 정규화 합성 시험) |
| **COUNTS** | `build_deck.js`의 `COUNTS` 상수 | 아래 "집계 명령" |
| **MANUAL** | `build_deck.js`의 `MANUAL` 상수와 본문에 직접 쓴 값 | `docs/TECHNICAL_MANUAL.md` |

- `build_deck.js`는 A·AP·G·MS를 읽어 슬라이드에 넣는다. 그림 스크립트를 다시 돌리면 수치와 그림이 함께 바뀐다.
- A·AP·G·MS는 **커밋 `4c91671`의 사본**(`git archive HEAD backend magcore pyproject.toml`)으로 2026-12-25에 만들었다. 작업 트리에는 다른 작업의 미커밋 변경이 있어서 쓰지 않았다. 각 JSON의 `code_version`, `run_at`에 적혀 있다.
- 매뉴얼의 줄 번호는 2026-12-25 18시의 것이다. 매뉴얼이 편집 중이라 줄 번호와 절 번호가 달라질 수 있어 절 제목을 함께 적었다.

## 집계 명령 (2026-12-25, `C:\magnetic`에서)

| 값 | 명령 | 결과 |
|---|---|---|
| 커밋 수 192 | `git rev-list --count HEAD` | 192 (HEAD = `4c91671`, 첫 커밋 2026-07-30) |
| magcore 모듈 72개 | `git ls-files 'magcore/*.py'` 에서 `__init__.py` 제외 | 72개 (포함하면 73개) |
| magcore 약 19,400줄 | 위 파일들의 줄 수 합 | 19,420줄 (`__init__.py` 포함 19,428줄) |
| 백엔드 시험 파일 115개 | `git ls-files 'backend/tests/test_*.py'` | 115개 |
| 백엔드 941건·프런트엔드 57건·MineMag 58건 통과 | 커밋 `4c91671`에서 돌린 결과를 **전달받아 옮긴 값**. 이번에 전체 시험을 다시 돌리지 않았다 | — |
| (참고) 수집된 시험 | `python -m pytest --collect-only -q` (작업 트리) | 백엔드 947건(다른 작업의 미커밋 시험 포함), MineMag 58건 |

## 슬라이드별 출처

| 장 | 수치 | 출처 |
|---|---|---|
| 1 | 2026년 12월 | 발표 시점 |
| 2 | 2026-10-28~29, 2026-11-03~12, 41회 비행 | AP `diurnal.drone_time_range`, G `flight_dates`·`n_files` |
| 4 | 약 50,000 nT, 복각 약 53° | AP `diurnal.base_reference_value`(50,665 nT), AP `inclination_deg`(53.0°) |
| 6 | exp(−2πh/λ), 25 m·400 m·16배 | 포텐셜장의 상향 연속 관계식, 그림 `concept_sampling.png`(`make_figures_concept.py`)의 설정 |
| 7 | 2.10h · 1.00h · 0.69h, 접힘 허용 5 % | MANUAL 2.1절 "비행 전 탐사 설계" (172줄) |
| 7 | h 약 38 m → 80 · 38 · 26 m, 실제 100 m | A `survey_design.source_distance_m`·`spacing_by_product`, AP `line_resolution.line_spacing_m` |
| 7 | 타이라인은 측선 간격의 10배 | MANUAL 2.1절 (181줄) |
| 7 | 측선 100개·타이라인 8개·265 km·48회 | A `flight_plan` (프로그램의 `/survey-design/plan` 응답) |
| 8 | 고도·간격·면적의 범위 | 일반적인 범위(2026-11-02 판 그대로). 드론 간격만 안동(100 m)을 포함하도록 10~100 m로 고침 |
| 14 | 외부 연결 네 가지 | `magcore/intermagnet.py:393`(BGS GIN), `magcore/tile_cache.py:49,65`(Esri, KIGAM WMS), `magcore/geology_stats.py:39`(KIGAM WFS), `magcore/osm_structures.py:32`(Overpass), `backend/app/chat.py`(Claude API) |
| 14 | 오프라인은 Esri·KIGAM | `backend/app/models.py`의 `TileBboxRequest.source`(esri, kigam_*), MANUAL 9.1절 |
| 15 | 안동 11구간 2.1 km, 가사도 47구간 8.2 km | A `transit`, G `transit` |
| 15 | 가사도 2.53 → 1.80 nT | MANUAL 3.7.2절 표 (652~659줄), G `base_table_check_this_run` |
| 15 | GPS 고도 편향 +9.6 m | G `sensor_height.model.mean_m` |
| 17 | 72개 모듈, 약 19,400줄, 941·57·58건 | COUNTS |
| 19 | 18개, 266,672점, 37개 | A `n_files`, A `drone.n_points`, AP `n_lines` |
| 19 | 지연·시계 오프셋은 사용자 입력 | `magcore/gps_lag.py:21` `apply_gps_mag_lag(df, lag_seconds)` |
| 20 | 중앙값의 3배, 0.1 nT는 10 Hz 참고값 | `magcore/noise_qc.py` (`rms_4th > 3.0 * median`, 참고값 0.1·√(fs/10)) |
| 20 | 0.036 nT, 1개(37개 중), 0.72 % | A `noise_qc`, AP `striping.stripe_ratio_pct` |
| 21 | 1.9 % (5,156점), 37개, 54,063점(20 %) | AP `despike`, `n_lines`, `n_excluded_auto`/`n_points` |
| 21 | 19번 측선, 폭 17 nT | A `profile` |
| 22 | 41 → 37, 0.433 → 0.036 nT, 7 → 1개, 4.8 → 2.8 nT | A `compare_transit_exclusion_off`(이동 구간 제외만 끄고 다시 처리) 대 AP·A `noise_qc` |
| 22 | 1.1배, 5° | MANUAL 3.5절 (331줄), 기본값 표 (2061줄) |
| 22 | 11구간 2.11 km | A `transit` |
| 22 | 가사도 47구간 8.2 km, 90 → 74개 | G `transit`, G `compare_transit_exclusion_off.n_lines`, G `process.n_lines` |
| 23 | 기준국 선택 순서 | MANUAL 3.7절 |
| 24 | 95번째 백분위 1 nT 규칙 | MANUAL 3.7.2절 (577줄) |
| 24 | 11-11 5.5 nT, 나머지 0.12~0.17 nT | G `cheongyang_f_vs_xyz` (`GaSaDo/base_CYG/*.min`에서 직접 계산). 매뉴얼 표(567~569줄)와 같다 |
| 25 | 222 km | G `cheongyang.distance_from_survey_km` |
| 25 | 2.53 · 1.80 · 1.80 · 1.93 · 1.92 · 2.10 nT | MANUAL 3.7.2절 표 (652~659줄). 그림 `gasado_base_compare.png`도 이 표를 그린 것 |
| 25 | 재처리 2.53, 1.80 nT | G `base_table_check_this_run` |
| 26 | CYG 148 · KNY 609 · KAK 1,047 · MMB 1,561 km | A `intermagnet.stations` |
| 26 | rms 0.43 nT, 최대 1.2 nT | A `cheongyang_only.base_difference_during_survey_nt` |
| 27 | 6.0 → −0.1 nT, 11.9 → 1.80 nT | G `heading` (원본 파일 대 `GaSaDo/compensated` 파일) |
| 27 | 안동 3.2 nT, 5.3 nT | AP `heading_correction` |
| 28 | 75개 중 74개, +9.6 m, −10 ~ +27 m, 28분 | G `sensor_height` (`n_checks`, `n_checks_used`, `model`, `check_error_m`) |
| 28 | 12.2 → 3.0 m, 6.7 m | G `sensor_height.validation` |
| 28 | 55.4 → 45.8 m, 5.1 m | G `sensor_height.height_above_terrain_m`, `sigma_on_lines_m.median`. 매뉴얼 3.13절의 값과 같다 |
| 29 | 7.07 → 0.43 nT (6 %) | MS. `backend/tests/test_height_normalization.py`가 재는 값, MANUAL 3.14절 표 (1214줄) |
| 29 | 해남 96.5만 점 → 약 7만 블록, 32코어 1~2분 | MANUAL 3.14절 (1197줄) |
| 30 | 추세창 9측선, 11.5 → 2.8 nT, 17.0 nT | AP `statistical_leveling` |
| 31 | 선형 기본, 보간 방법 목록 | `backend/app/models.py` `GridMethod`, `DEFAULT_GRID_METHOD = "linear"` |
| 31 | 측선 간격의 1/4~1/5 | 프로그램의 안내문 (A `grid_notes.cell_size_guideline_warning`) |
| 31 | 셀 5 m, 선형, 측선 방향 평활, 추세 제거 없음 | A `grid_request`, `grid_settings` |
| 32 | 1.2배, 2.4배 | `magcore/gridding.py:55`·`86`, MANUAL 3.11절 (1047줄) |
| 32 | 100 m 틈, 200 m 틈, 가운데 80 m | G `gap_rule` (프로그램의 `grid_points`를 불러 실험) |
| 32 | 0.58, 0.17 | MANUAL 3.11절 (1060~1061줄) |
| 33 | 변환 목록, 하향 연속 없음 | `backend/app/models.py` `TransformName` |
| 34 | 4.7 % → 5.2 % · 5.1 % · 5.7 % | A `confidence.*.low_fraction` (셀 5 m, 격자 전체) |
| 34 | 2,210개 중 146개 | A `euler.n_solutions`, `n_low_confidence` |
| 34 | "오차 막대가 아니다" | MANUAL 4.9절 (1553줄) |
| 36 | 436 → 3.9 nT, 708 → 39 nT | MANUAL 5.6절 표 (1883~1884줄) |
| 36 | −95 nT, 3칸, 26 % | G `inversion.regional_removal.level_nt`, `data_support.padding_cells`·`padding_model_share` |
| 36 | 가사도 6곳 중 2곳 | G `inversion.remanence_check` |
| 36 | 안동 6곳 중 1곳(104°) | MANUAL 5.6절 (2006줄) |
| 37 | 5.0 nT, 가정 잡음 5 nT, 칸 73 m | G `inversion.rms_misfit_nt`, `assumed_noise_nt`, `cell_size_m` |
| 39 | PDF 8쪽, 0.8 MB | A `report` |
| 39 | 통과 3, 미달 1, 평가 안 함 2 | A `qc_certificate` |
| 40 | XYZ 여섯 줄 | A `geosoft_xyz_head` (프로그램이 내보낸 파일의 첫 줄들) |
| 40 | 형식과 좌표계 | MANUAL 9.7절 (2357줄~) |
| 41 | 941, 115, 72(약 19,400줄), 192, 57, 58 | COUNTS |
| 43 | 266,672 · 37 · 18 · 100 m | A `drone.n_points`, AP `n_lines`, A `n_files`, AP `line_spacing_m` |
| 44 | 1.9 %, 100 %, 11.5 → 2.8, 0.036 nT | AP `despike`, `diurnal.coverage_pct`, `statistical_leveling`, A `noise_qc` |
| 44 | 표의 값(복각 53.0°, 편각 −8.8°, 3.2/5.3 nT, 17.0/6.5 nT, 575 × 703) | AP, A `transit`, A `grids.grid.shape` |
| 45 | −1,231 ~ +1,602 nT | A `grids.grid` (격자의 최소·최대) |
| 47 | 셀 5 m, 선형 보간 | A `grid_settings` |
| 48 | 100 m, 42 %, 38 m, 19 m, 34묶음 | AP `line_resolution`. MANUAL 4.7절과 같다 |
| 49 | 2,210개, 62 m, 146개, 구조지수 1·창 100 m·셀 5 m | A `euler` |
| 49 | 측점 고도 171 m 범위 | A `euler.altitude_warning` (프로그램의 경고문) |
| 50 | 11월 3~12일, 41회 | G `flight_dates`, `n_files` |
| 51 | 580,450 · 41 · 74 · 50 m | G `upload.n_points`, `n_files`, `process.n_lines`, `process.line_spacing_m` |
| 51 | 222 km, 47개 8.2 km | G `cheongyang`, `transit` |
| 52 | −369 ~ +449 nT, rms 3.8 nT | G `product_vs_this_run` (납품 격자 `GaSaDo/product/anomaly_10m.tif` 대 이번 재처리 격자) |
| 53 | 33 %, 34 m | G `process.line_resolution` |
| 54 | 2.53 → 1.80 nT | MANUAL 3.7.2절 표, G `base_table_check_this_run` |
| 54 | 6.0 → −0.1 nT, 1.80 → 0.92 nT | G `heading`, G `process.roughness_before_nt`·`roughness_after_nt` |
| 54 | 9.6 m, 74개, 55.4 → 45.8 m | G `sensor_height` |
| 54 | 11,116칸, 5.0 nT, 21초, 6곳 중 2곳 | G `inversion` |
| 55 | 0.5 m, 200 Hz, 0.125 m | 2026-11-02 판 그대로 (MineMag, 이번에 다시 확인하지 않음) |
| 56 | 941건 | COUNTS |

## 뺀 수치와 그 이유

- **"해남 고도 산포 47.6 nT → 잔차 4.9 nT, 83초"**: 47.6 nT는 자료의 표준편차, 4.9 nT는 등가층이 자료를 맞춘 오차였다. 보정의 정확도가 아니고 매뉴얼에도 없는 값이어서 뺐다. 대신 참값을 아는 합성 시험(7.07 → 0.43 nT)과 매뉴얼의 해남 규모·시간을 썼다.
- **"16단계"와 패널 번호**: 화면 번호가 바뀌는 중이어서 번호를 쓰지 않고 다섯 묶음으로 바꿨다.
- **"706개 시험이 모든 기본값을 고정"**: 시험이 다루는 경우의 수치만 고정한다고 고쳐 썼다.

## 확인하지 못한 것

- 시험 통과 건수(941·57·58)는 전달받은 값이다. 이번에 전체 시험을 돌리지 않았다.
- 가사도 납품 격자(`GaSaDo/product/*.tif`)를 만든 설정은 기록에서 찾지 못했다. 같은 범위·같은 칸이지만 이번 재처리 격자와 rms 3.8 nT, 최대 75 nT 다르다. 52·53장의 지도는 납품 격자이고 수치는 재처리 값이라고 슬라이드에 적었다.
- 가사도의 "헤딩 보상"은 `GaSaDo/compensated` 파일의 사전 보정 열(MagComp)이다. 보상을 어느 도구로 했는지는 확인하지 않았다.
- 34장의 신뢰도 수치는 셀 5 m·격자 전체 기준이다. 매뉴얼 4.9절의 안동 수치(셀 10 m, 0.5 미만 0.0 % → RTP 0.65 %)와 조건이 달라 값이 다르다. 어느 범위를 기준으로 세는지가 다른 것으로 보이나 확인하지 않았다.
- 8장 표의 범위와 55장 MineMag 수치는 2026-11-02 판의 것을 그대로 두었다.

## 2026-12-25 저녁 갱신 (위 표보다 이 절이 우선)

같은 날 프로그램을 두 군데 고친 뒤, 영향을 받는 값을 현재 코드(커밋 `2366666`)로 다시 만들었다.

- **안동 그림 · `andong_summary.json`** 은 `make_figures_andong.py --fresh` 로 현재 코드에서 다시 만들었다. 가사도 · 방법 그림(G · MS)은 커밋 `4c91671` 기준 그대로다(이번 수정의 영향을 받는 값이 들어 있지 않다).
- **오일러(34 · 49장):** 표시 경계 밖의 해를 결과에서 뺀다. 2,210개 → **2,004개**(경계 밖 206개 제외), 심도 중앙값 62 m → **67 m**, 신뢰도 0.5 미만 146개 → **70개**.
- **신뢰도(34장):** 신뢰도 레이어를 표시 경계로 자른다. 0.5 미만 칸 4.7 % → **3.2 %**, RTP 5.2 % → 3.2 %, 1차 수직미분 5.1 % → 3.2 %, 해석신호 5.7 % → 3.6 %.
- **품질 인증서(39장):** 파일 간 수준 차를 같은 곳을 겹쳐 난 파일끼리만 견준다. 안동 18편은 겹친 곳이 없어 '평가 안 함'이 되어 통과 3 · 미달 1 · 평가 안 함 2 → **통과 3 · 미달 0 · 평가 안 함 3**.
- **COUNTS(17 · 41 · 56장):** 커밋 198개, magcore 72개 모듈 19,491줄, 백엔드 시험 파일 116개. 시험 통과는 백엔드 **949건**, 프런트엔드 **98건**, MineMag **58건** — 이번에는 전체를 직접 돌린 값이다.
- **화면 그림:** `ui_grid.png`(가사도 자기이상), `ui_restored.png`(가사도 측선 편집), `ui_layers.png`(가사도, KIGAM 1:5만 지질도 겹침)을 2026-12-25 화면으로 바꿨다. 이전 `ui_layers.png`에 보이던 시추 레이어 이름은 이제 없다.
