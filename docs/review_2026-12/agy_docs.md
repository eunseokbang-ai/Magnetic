세 개 대상 문서(`TECHNICAL_MANUAL.md`, `README.md`, `docs/seminar/build_deck.js`)와 11월 2일 이후 커밋 목록, 세미나 요약 JSON을 모두 읽었습니다. 이제 백엔드(`backend/app`), 공용 라이브러리(`magcore`), 프런트엔드(`frontend/src`) 코드를 병렬로 대조 검증하고 있습니다. 결과가 모이는 대로 검토 보고서를 정리해 드리겠습니다.
백엔드·설정·배포 검증 결과가 도착했습니다. 나머지 두 검증(`magcore` 라이브러리, `frontend/src` UI) 결과가 모이는 대로 취합하겠습니다.
프런트엔드(`frontend/src`) 검증 결과도 도착했습니다. 마지막으로 `magcore/` 라이브러리 검증 결과가 도착하는 대로 전체 검토 결과를 정리해 드리겠습니다.
요청하신 세 문서를 코드베이스(`backend/app`, `magcore`, `frontend/src`) 및 11월 2일 이후 커밋 목록([commits_since_1102.txt](file:///C:/magnetic/docs/review_2026-12/commits_since_1102.txt))과 대조 검토한 결과입니다. (파일은 수정하지 않았으며 셸 실행 도구를 쓰지 않고 파일 읽기·검색으로만 확인했습니다.)

---

## 1. [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md) (12건)

### 1. `P0` · 7장 기본값 표와 9장 앞부분에 낡은 기본값·오타·문서 내 모순 3건이 잔존
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1739), [#L1746](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1746), [#L1762](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1762) (7장), [#L1808](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1808) (9장)
- **무엇이 문제인가**:
  1. `line_params.trend_window 등 | 150 m 최소길이, 15 m 선회완충` — `LineParams`에는 `trend_window` 필드가 없으며, 실제 기본값은 `min_line_length_m = 20.0`, `turn_buffer_m = 5.0`입니다([magcore/lines.py](file:///C:/magnetic/magcore/lines.py#L101-L105), [backend/app/models.py](file:///C:/magnetic/backend/app/models.py#L14-L15), [frontend/src/appDefaults.js](file:///C:/magnetic/frontend/src/appDefaults.js#L176-L177)). 3.5절 본문과도 어긋납니다.
  2. `그리딩 max_distance_m | 자동 | 셀별 국소 측선간격의 60%` — 실제 코드는 `_INTERIOR_FILL_FRACTION = 1.2`(국소 간격의 1.2배) + 내부 공백 상한 `_GAP_FILL_SPACINGS = 1.0`(2.4배 초과 공백 비움)입니다([magcore/gridding.py](file:///C:/magnetic/magcore/gridding.py#L55), [#L86](file:///C:/magnetic/magcore/gridding.py#L86)). 3.11(c)절 본문과 충돌합니다. (참고: [magcore/gridding.py](file:///C:/magnetic/magcore/gridding.py#L194) docstring과 [GriddingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx#L42) placeholder에도 옛 60% 표기가 남아 있습니다.)
  3. `자동 저장 주기: 2분, 편집 정지 8초 후`(7장 표·9장 앞부분) — 실제 코드는 직전 저장 시간의 30배(`SAVE_COST_FACTOR = 30.0`, 최소 15초~최대 2분) 동적 주기입니다([backend/app/autosave.py](file:///C:/magnetic/backend/app/autosave.py#L50-L62), [#L173-L185](file:///C:/magnetic/backend/app/autosave.py#L173-L185)). 9.6절과 모순됩니다.
- **어떻게 고치면 되는가**: 7장 표의 세 행을 코드 기준(`min_line_length_m = 20 m, turn_buffer_m = 5 m`, `셀별 국소 간격 × 1.2 + 내부 공백 2.4배 초과 비움`, `저장 시간 × 30배(15초~2분), 편집 정지 8초 후`)으로 정정하고, 9장 앞부분(`#L1808`)도 9.6절 내용으로 통일합니다.
- **확신도**: 코드로 확인

### 2. `P0` · `detrend` 문서 내부 모순 및 코드 동작과 다른 알고리즘 설명 2건
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1640-L1641) (5.6절), [#L220](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L220) (3.5절), [#L403-L404](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L403-L404) (3.7절)
- **무엇이 문제인가**:
  1. **5.6절 vs 4.0절 모순**: 4.0절([#L1017-L1018](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1017-L1018))은 `detrend` 변환이 강건 맞춤으로 바뀌었다고 서술하는데, 5.6절은 여전히 "표시용 변환의 '추세면 제거'는 단순 최소제곱이라 강한 이상 쪽으로 기운다"고 반대 설명을 유지합니다. 실제 `detrend` 변환은 `robust_trend_surface`(Tukey biweight IRLS)를 씁니다([backend/app/project_grids.py](file:///C:/magnetic/backend/app/project_grids.py#L782-L790), [magcore/trend.py](file:///C:/magnetic/magcore/trend.py#L56-L89)).
  2. **3.5절(`#L220`)**: `bridge_gaps`와 `merge_continued_lines` "두 경우 모두 진행 방향이 같아야 이어붙인다"고 적었으나, `merge_continued_lines`는 횡단 거리·겹침 비율·종단 공백만 검사하고 진행 방향 일치를 검사하지 않습니다([magcore/lines.py](file:///C:/magnetic/magcore/lines.py#L590-L687); 진행 방향 검사는 `_bridge_line_gaps` [#L567-L573](file:///C:/magnetic/magcore/lines.py#L567-L573)에만 있음).
  3. **3.7절(`#L403-L404`)**: 계단 보정 후 "전체 레벨은 원래 기록의 평균으로 되돌려 둔다"고 적었으나, [magcore/base_segments.py](file:///C:/magnetic/magcore/base_segments.py#L282-L304)는 첫 구간 레벨을 고정하고 이후 구간만 누적 이동하며 원래 평균으로 되돌리는 단계가 없습니다(`common_level_nt`만 보정 후 평균을 기록, [#L344](file:///C:/magnetic/magcore/base_segments.py#L344)).
- **어떻게 고치면 되는가**: 5.6절의 단순 최소제곱 비교 문장을 삭제하거나 `field="residual"` 후보 탐색 한정으로 고치고, 3.5절·3.7절은 실제 구현에 맞춰 설명을 수정(또는 코드 의도와 맞는지 확인 후 동기화)합니다.
- **확신도**: 코드로 확인

### 3. `P0` · 10장 메뉴 대응표·권장 순서·본문의 화면 번호가 실제 UI와 어긋나고 주요 패널 6종이 누락
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L2183-L2228) (10장), [#L2001](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L2001) (9.7절)
- **무엇이 문제인가**:
  - 10장 표는 `5. 필터 · 측선판별 · 보정`, `8. 지도 표시 값`으로, 9.7절은 `"3번 자료 처리"`로 표기하지만, 실제 UI 제목은 **`3~5. 필터 · 측선판별 · 보정`**([ProcessingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx#L31)), **`6, 8. 지도 표시 값`**([MapValueSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/MapValueSection.jsx#L11))입니다.
  - 본문에 설명된 **`5-0. 센서 고도 보정`**([SensorHeightPanel.jsx](file:///C:/magnetic/frontend/src/components/SensorHeightPanel.jsx#L75)), **`12. 참조 레이어`**([EditingPanels.jsx](file:///C:/magnetic/frontend/src/components/layout/EditingPanels.jsx#L221)), **`15. AI 해석 도우미`**([AnalysisPanels.jsx](file:///C:/magnetic/frontend/src/components/layout/AnalysisPanels.jsx#L312)), **`15. UAV 자력탐사 가이드라인 진단 도구`**([AnalysisPanels.jsx](file:///C:/magnetic/frontend/src/components/layout/AnalysisPanels.jsx#L232)), **`근지표 표적탐지`**([AnalysisPanels.jsx](file:///C:/magnetic/frontend/src/components/layout/AnalysisPanels.jsx#L280)), **`17. 거리/면적 측정`**([MapReadout.jsx](file:///C:/magnetic/frontend/src/components/layout/MapReadout.jsx#L18))이 10장 메뉴 표에서 빠져 있습니다. (참고: UI 자체에도 `5-0.`과 `15.` 번호 중복이 존재합니다.)
  - 10장 표의 행 순서가 왼쪽 단·오른쪽 단 구분 없이 뒤섞여 있고(`16 → 0 → 5-0 → 보고서 → 내보내기 → 9 → 10`), 권장 작업 순서(`#L2211-L2228`)에 11~12월 핵심 절차(청양 베이스 이용, 5-0 센서 고도 보정, 기준 격자 광역 배경 제거·RTP 기준 파생, 그림 포함 보고서)가 빠져 있습니다.
- **어떻게 고치면 되는가**: 10장 표를 화면 배치(왼쪽 단 / 오른쪽 편집 단 / 오른쪽 분석·도구 단) 순으로 재정렬하고 실제 UI 제목과 누락 패널 6종을 채우며, 권장 작업 순서도 최신 흐름으로 갱신합니다.
- **확신도**: 코드로 확인

### 4. `P1` · 머리말 개정일·모듈 수, 이동된 함수 경로 2곳, 부록 A 모듈 지도가 코드와 불일치
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L18-L26) (머리말), [#L646](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L646) (3.9.1절), [#L1443](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1443) (5.5절), [#L2232-L2252](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L2232-L2252) (부록 A)
- **무엇이 문제인가**:
  - 머리말에 `magcore/` 모듈 수가 `"60여 개"`(실제는 `__init__.py` 제외 **72개**, 총 19,420줄), `"문서 개정: 2026-09-29"`(본문에는 2026-12-02 내용까지 수록)로 남아 있습니다.
  - `store.py`가 8개 Mixin으로 분할되면서([backend/app/store.py](file:///C:/magnetic/backend/app/store.py#L165)), 3.9.1절의 `store.py::_heading_correction_should_apply`는 [backend/app/project_common.py](file:///C:/magnetic/backend/app/project_common.py#L308)로, 5.5절의 `store.py::set_candidate_note`는 [backend/app/project_interpretation.py](file:///C:/magnetic/backend/app/project_interpretation.py#L885)로 옮겨졌습니다.
  - 부록 A 모듈 지도에 실제 `magcore/` 모듈 5개(`line_overlap`, `sensor_height`, `local_raster`, `vector_layer`, `paths`)가 빠졌고, 반대로 `backend/app/autosave.py`인 `autosave`만 `magcore` 목록에 섞여 있습니다.
- **어떻게 고치면 되는가**: 머리말 개정일·모듈 수(72개)와 `store.py` 믹스인 구성을 갱신하고, 이동된 함수 경로 두 곳을 고치며, 부록 A를 `magcore/`(72개)와 `backend/app/`(서버·믹스인·IO·상태·채팅) 두 표로 분리합니다.
- **확신도**: 코드로 확인

### 5. `P1` · 잘못된 절 상호참조 3건과 `5.1.1`의 잘못된 소속 장
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L9) (읽는 법), [#L1063](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1063) (4.3절), [#L1248-L1266](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1248-L1266) (5.1.1절), [#L1699](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1699) (5.6절)
- **무엇이 문제인가**:
  - `#L9`: `"9장(메뉴와 알고리듬의 대응)"` → 실제 메뉴 대응표는 **10장**입니다(9장은 작업 상태의 보존).
  - `#L1063`: 4.3절에서 `"worming"(4.6절)` → worming(다중스케일 에지)은 **5.3절**입니다(4.6절은 해상도 한계 필터).
  - `#L1699`: 5.6절 "결과를 읽을 때"에서 `"아래 '광역 배경 제거'"` → 해당 문단은 이 줄 **위**(`#L1628`)에 있습니다.
  - `#L1248`: **`5.1.1 역산의 유도자화 가정과 잔류자화 확인`**이 `5.1 심도 추정` 아래에 놓여 있습니다. 정작 3차원 역산 본문은 400줄 뒤의 `5.6절`입니다.
- **어떻게 고치면 되는가**: 세 곳의 오참조(`9장→10장`, `4.6절→5.3절`, `아래→위`)를 수정하고, `5.1.1`을 **`5.6.1`(3D 자화율 역산 하위 절)**로 옮깁니다.
- **확신도**: 코드로 확인

### 6. `P1` · 9장이 제목("작업 상태의 보존")과 무관한 12개 기능의 연대기 창고가 됨
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1798-L2180) (9장 전체: 9.1~9.12)
- **무엇이 문제인가**: 9장 제목은 `작업 상태의 보존 — autosave.py`인데, 배경지도(9.1), 지질 단위별 통계(9.2), AI 도우미(9.4), 진행률·취소(9.5), 2센서 자료(9.7), 탐사 설계(9.8), 신뢰도 전파·재현성 지도(9.9), 내보내기(9.10), 그림 보고서(9.11), 코드 검토 수정 내역(9.12)까지 개발 순서대로 누적되었습니다. 그 결과 자동 저장 설명이 9장 머리·9.3·9.6 세 곳에 흩어져 서로 충돌하고, 처리·해석 기능(9.2, 9.7, 9.8, 9.9)을 3~5장에서 찾는 독자가 놓치게 됩니다.
- **어떻게 고치면 되는가**:
  - `9.7`(2센서 자료) → **3.1.1절(자료 적재)**로 이동
  - `9.8`(탐사 설계 도우미) → **2.1절(비행 전 탐사 설계)**로 이동
  - `9.9`(신뢰도 전파·재현성 지도) → 파생 신뢰도는 **4.9절**, 재현성 지도는 **3.9.4절**, 오일러 신뢰도는 **5.2절**로 분배
  - `9.2`(지질 단위별 통계) → **5.8절(해석 산출물)**로 이동
  - 9장 머리 + `9.3` + `9.6` → **하나의 "자동 저장·복구·세션" 절**로 합침
  - 나머지(9.1, 9.4, 9.5, 9.10, 9.11) → 장 제목을 **"9. 지도 표출 · 내보내기 · 운용"**으로 변경
  - `9.12`(11-14 검토 수정 내역) → **부록 E(주요 검토·변경 이력)**로 분리(현재 동작 사항은 해당 본문 절에 반영)
- **확신도**: 코드로 확인

### 7. `P1` · `5.5A 센서 고도 보정`의 부자연스러운 위치와 2장 전체 흐름도 누락
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1518-L1595) (5.5A절), [#L135-L136](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L135-L136) (2장 흐름도)
- **무엇이 문제인가**: `5.5A`가 `5. 해석 산출물`의 구조물 제거(5.5)와 역산(5.6) 사이에 임시 번호로 끼어 있지만, 실제로는 **비행 고도 정규화(3.13절)와 역산의 입력 고도를 바로잡는 전처리·편집 단계**입니다(UI에서도 5-1 비행 고도 정규화 바로 위). 2장 전체 흐름도의 `[측점 편집, 사용자 적용]`에도 센서 고도 보정과 블록 레벨 맞춤(3.9.5)이 빠져 있습니다.
- **어떻게 고치면 되는가**: `5.5A`를 **`3.13 센서 고도 보정`**으로 올려 비행 고도 정규화(`3.14`로 조정) 바로 앞에 두고, 2장 흐름도에 `블록 레벨 맞춤(3.9.5) → 센서 고도 보정(3.13)`을 추가합니다.
- **확신도**: 코드로 확인

### 8. `P1` · 코드에 구현된 중요 경고·안전장치·근사 5건이 매뉴얼에서 누락
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md) 3.7절, 3.11절, 3.13절, 4.1절, 4.6절, 5.2절
- **무엇이 문제인가**: 사용자와 후임 개발자가 반드시 알아야 할 코드 동작이 문서에 빠져 있습니다:
  1. **고도 정규화 원거리 외삽 경고**: `z_ref`에서 측선간격 2배 이상 떨어진 측점이 0.5%를 넘으면 경고([magcore/height_normalization.py](file:///C:/magnetic/magcore/height_normalization.py#L99-L100), [#L402-L409](file:///C:/magnetic/magcore/height_normalization.py#L402-L409)).
  2. **기준국 UT 자정 특수 단차 임계(3.0 nT)**: 일반 구간은 20 nT지만 정확히 `00:00:00 UT` 경계에서는 `3.0 nT`로 계단을 탐지([magcore/base_segments.py](file:///C:/magnetic/magcore/base_segments.py#L67), [#L209-L214](file:///C:/magnetic/magcore/base_segments.py#L209-L214)).
  3. **RTP 저위도 기준(30°)과 증폭 상한 캡(20배)**: `|inclination| < 30°` 경고 및 `_RTP_MAX_AMPLIFICATION = 20.0` 위상 유지 클램핑([magcore/transforms.py](file:///C:/magnetic/magcore/transforms.py#L289-L294), [backend/app/project_grids.py](file:///C:/magnetic/backend/app/project_grids.py#L446-L455)).
  4. **미분 변환 사후(post) 필터 재적용·셀 크기 가이드라인 경고·최대 셀 상한**: `limit_to_line_spacing_resolution`은 미분 전뿐 아니라 미분 출력에도 재적용되고 AS/THDR 음수를 0으로 자르며([backend/app/project_grids.py](file:///C:/magnetic/backend/app/project_grids.py#L806-L830)), `line_spacing / cell_size`가 3 미만 또는 8 초과면 경고([#L466-L481](file:///C:/magnetic/backend/app/project_grids.py#L466-L481)), 최대 3,000,000셀 초과 시 거부([magcore/gridding.py](file:///C:/magnetic/magcore/gridding.py#L25)).
  5. **오일러 디컨볼루션의 드레이프 근사 한계**: 관측 z에 드론 고도를 쓰더라도 `dT/dz`는 평면 가정 FFT로 계산하는 1차 근사([magcore/euler_deconvolution.py](file:///C:/magnetic/magcore/euler_deconvolution.py#L17-L32)).
- **어떻게 고치면 되는가**: 위 5건을 각각 3.13, 3.7, 4.1, 3.11/4.6, 5.2절 끝에 2~3줄 주의사항으로 추가합니다.
- **확신도**: 코드로 확인

### 9. `P1` · 8장 "알려진 한계"의 5·6·7번이 최근 기능을 반영하지 못해 오해를 줌
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1779-L1782) (8장 5, 6, 7번)
- **무엇이 문제인가**:
  - 7번은 `"프로젝트 상태는 서버 메모리에만 유지된다(재시작 시 소실)"`라고 단정해, 9장·9.6절의 동적 자동 저장 및 `?project=<id>` 재시작 자동 복구와 상충하는 인상을 줍니다.
  - 5번(비겹침 블록 레벨링 불가)과 6번(역산 유도자화 가정)에 각각 11월에 추가된 **3.9.5절(겹침 블록 레벨 맞춤)**과 **잔류자화 자동 경고**로의 안내가 없습니다.
- **어떻게 고치면 되는가**: 7번에 "자동 저장(최근 5개)과 주소 기반 복구로 비정상 종료를 보호하지만 장기 보관은 저장 번들을 쓴다"고 갱신하고, 5·6번에 해당 절 상호참조를 붙입니다.
- **확신도**: 코드로 확인

### 10. `P2` · 3.7절(약 260줄)·5.5절(약 220줄)의 과도한 길이와 PDF 목차(`h3` 미수집)의 탐색성 문제
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L330-L598) (3.7절), [#L1295-L1516](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1295-L1516) (5.5절), [docs/build_manual.py](file:///C:/magnetic/docs/build_manual.py#L259-L269)
- **무엇이 문제인가**: [build_manual.py](file:///C:/magnetic/docs/build_manual.py#L263-L267)는 `##`(`h1`)과 `###`(`h2`)만 PDF 목차에 넣고 `####`(`h3`)은 제외합니다. 이 때문에 `3.7.0 청양 관측소`, `3.7.1 INTERMAGNET 합성`, `3.9.1~3.9.5 레벨링 세부`, `3.13.1 고도 정규화 경고`가 PDF 목차에서 통째로 빠집니다. 또 5.5절은 220줄 안에 후보 탐색·깊이 해석·자화 방향 판정·판정 이력·모델 차감이 굵은 글씨 문단만으로 이어져 훑어보기 어렵고, `3.7.0`이라는 0번 소절 번호도 부자연스럽습니다.
- **어떻게 고치면 되는가**: `3.7`을 `3.7.1 현장 기준국 QC·계단 / 3.7.2 청양 관측소 단독 이용 / 3.7.3 INTERMAGNET 합성`으로, `5.5`를 `5.5.1 후보 탐색과 깊이 읽기 / 5.5.2 자화 방향 판정과 판정 이력 / 5.5.3 구조물 모델 차감`으로 나누고, 필요 시 `build_manual.py` 목차 깊이 또는 소절 승격을 검토합니다.
- **확신도**: 코드로 확인

### 11. `P2` · 코드에는 있으나 매뉴얼에서 빠진 UI·내부 동작 세부사항
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md) 3.5절, 3.8절, 3.11절, 5.6절, 10장
- **무엇이 문제인가**:
  - **UI 기능 누락**: 용도 프리셋 전환(광물자원탐사 10 m vs 근지표 표적탐지 1 m, [LeftSidebar.jsx](file:///C:/magnetic/frontend/src/components/layout/LeftSidebar.jsx#L31-L62)), 색상 스트레치 3종·힐쉐이드·등고선 토글·표시 경계 편집([GriddingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx#L50-L225)), 비행 경로 편집기([FlightPathEditor.jsx](file:///C:/magnetic/frontend/src/components/FlightPathEditor.jsx)) 및 이착륙 램프 표시 토글([LineEditor.jsx](file:///C:/magnetic/frontend/src/components/LineEditor.jsx#L120-L124)), 처리 단계 국내 좌표계 선택([ProcessingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx#L209-L231)), 범례 최대·최솟값 `📍이동` 점프([Legend.jsx](file:///C:/magnetic/frontend/src/components/Legend.jsx#L130-L156)).
  - **코드 인수인계 세부사항**: IGRF 계산의 `10 × 10 × 5` 3D 격자 삼선형 보간([magcore/igrf.py](file:///C:/magnetic/magcore/igrf.py#L31-L35)), IRLS 반복 기본값 차이(`magcore/inversion.py:438`은 `5`, `backend/app/models.py:798`은 `6`).
- **어떻게 고치면 되는가**: UI 표시·편집 기능은 재구성할 9장(지도 표출·운용)에 짧은 절로 추가하고, IGRF 격자 보간과 역산 IRLS 기본값은 3.8절·5.6절에 각 한 줄씩 명시합니다.
- **확신도**: 코드로 확인

### 12. `P2` · 같은 실측 사례(해남 드리프트 −1.000)의 3중 중복과 코드 주석-문서 간 엇갈림 메모
- **위치**: [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L591-L598) (3.7.1절), [#L750-L756](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L750-L756) (3.9.4절), [#L1785-L1788](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1785-L1788) (8장 9번)
- **무엇이 문제인가**: "해남 블록에서 비행 내 추세와 횡단 위치의 순위상관 −1.000 → 드리프트와 광역 경사 혼동 → 직전 비행 측선 2~3개 재비행/타이라인 필요"라는 동일한 설명이 세 절에 반복됩니다. (참고: 9.12절 [#L2180](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L2180) "폴리곤의 내부 구멍을 읽고 그린다"는 실제 구현([magcore/vector_layer.py](file:///C:/magnetic/magcore/vector_layer.py#L79-L85))과 맞지만, 같은 파일 [#L22](file:///C:/magnetic/magcore/vector_layer.py#L22) docstring에 옛 문구 `inner rings (holes) are dropped`가 남아 있어 후임 개발자가 혼동할 수 있습니다.)
- **어떻게 고치면 되는가**: 해남 드리프트 사례 본체는 3.9.4절 한 곳에 두고 3.7.1절과 8장 9번은 한 줄 요약과 `(3.9.4절)` 참조로 줄입니다.
- **확신도**: 코드로 확인

---

## 2. [README.md](file:///C:/magnetic/README.md) (8건)

### 1. `P0` · 11월~12월 추가된 핵심 기능들이 `기능` 목록에서 통째로 누락
- **위치**: [README.md](file:///C:/magnetic/README.md#L79-L137) ("기능 (화면 단계 순서)")
- **무엇이 문제인가**: 11월 2일 이후 추가된 주요 사용자 기능이 README에 거의 반영되지 않았습니다([commits_since_1102.txt](file:///C:/magnetic/docs/review_2026-12/commits_since_1102.txt)):
  - **0. 탐사 설계 도우미**(권장 측선 간격·탐지 가능성·비행 계획 KML, [SurveyDesignPanel.jsx](file:///C:/magnetic/frontend/src/components/SurveyDesignPanel.jsx))
  - **2. 청양 베이스 자료 이용**(폴더 일괄 적재·비행일 자동 내려받기·F/XYZ 대조·CSV 저장, [BaseStationSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/BaseStationSection.jsx#L77-L185))
  - **3~5. Log_Drone 2센서(J1/J2) 선택·센서 쌍 진단**([ProcessingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx#L48-L61)), **이동 구간 자동 제외**([#L199](file:///C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx#L199)) 및 **지도 클릭 구간 선택**([RunSelectionCard.jsx](file:///C:/magnetic/frontend/src/components/RunSelectionCard.jsx))
  - **5-0. 센서 고도 보정**([SensorHeightPanel.jsx](file:///C:/magnetic/frontend/src/components/SensorHeightPanel.jsx#L75)), **5-0. 블록·센서 간 레벨 맞춤**([BlockLevelingPanel.jsx](file:///C:/magnetic/frontend/src/components/BlockLevelingPanel.jsx#L87))
  - **9–10. 자료 내부 공백 비우기(2.4배)**([magcore/gridding.py](file:///C:/magnetic/magcore/gridding.py#L86)), **기준 격자 광역 배경 제거 & RTP 기준 파생**([DerivedGridSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/DerivedGridSection.jsx#L57-L91)), **파생·오일러 신뢰도 전파 및 재현성 지도**([magcore/uncertainty.py](file:///C:/magnetic/magcore/uncertainty.py)), **고도 정규화 미적용 경고**
  - **12. 벡터 참조 레이어(KML/KMZ/GeoJSON/CSV)** 및 **대용량 GeoTIFF 직접 경로 타일 연동**([magcore/local_raster.py](file:///C:/magnetic/magcore/local_raster.py), [magcore/vector_layer.py](file:///C:/magnetic/magcore/vector_layer.py))
  - **13. 3D 역산 범위 제약(0~1 SI)·광역 배경 제거·여유 띠(3칸)·잔류자화 자동 경고**([magcore/inversion.py](file:///C:/magnetic/magcore/inversion.py#L267-L361), [backend/app/project_inversion.py](file:///C:/magnetic/backend/app/project_inversion.py#L77))
  - **15–17. 그림 포함 보고서(Word/HTML/PDF)**([LeftSidebar.jsx](file:///C:/magnetic/frontend/src/components/layout/LeftSidebar.jsx#L160-L173)), **내보내기 좌표계 선택·Geosoft XYZ·GeoPackage**([ExportOptions.jsx](file:///C:/magnetic/frontend/src/components/ExportOptions.jsx#L52)), **긴 작업 진행률·취소**([JobProgress.jsx](file:///C:/magnetic/frontend/src/components/JobProgress.jsx)), **URL(`?project=`) 재열기**([useProjectSession.js](file:///C:/magnetic/frontend/src/hooks/useProjectSession.js#L97-L105)), **낡은 결과 안내 띠**([MapArea.jsx](file:///C:/magnetic/frontend/src/components/layout/MapArea.jsx#L49-L65))
- **어떻게 고치면 되는가**: 각 단계 불릿에 위 기능을 간결히 반영하고, 특히 보고서(`Markdown` → `Markdown · 그림 포함 Word/HTML/PDF`)와 내보내기(`Geosoft XYZ · GeoPackage · 좌표계 선택`)를 최신화합니다.
- **확신도**: 코드로 확인

### 2. `P0` · 실제 코드와 틀린 숫자·동작 5곳
- **위치**: [README.md](file:///C:/magnetic/README.md#L14), [#L24](file:///C:/magnetic/README.md#L24), [#L114](file:///C:/magnetic/README.md#L114), [#L119](file:///C:/magnetic/README.md#L119), [#L133](file:///C:/magnetic/README.md#L133), [#L136](file:///C:/magnetic/README.md#L136)
- **무엇이 문제인가**:
  1. `#L14`: `magcore/` `"처리 모듈 68개"` → 실제 **`__init__.py` 제외 72개**(`__init__.py` 포함 73개).
  2. `#L114`: `"컬러맵 8종"` → 실제 **9종**([frontend/src/colormap.js](file:///C:/magnetic/frontend/src/colormap.js#L60-L70)).
  3. `#L136`: `"자동 저장·복구(2분 간격)"` → 실제는 **저장 시간의 30배(최소 15초~최대 2분)** 동적 주기([backend/app/autosave.py](file:///C:/magnetic/backend/app/autosave.py#L50-L62), [#L173-L185](file:///C:/magnetic/backend/app/autosave.py#L173-L185)).
  4. `#L119, #L133`: `"OSM / Esri 위성 / Google 위성"`과 `"오프라인 지도(배경지도·지질도 타일 미리 받기)"`를 묶어 적었으나, 11-10 이후 **OSM은 타일 캐시에서 제거**되었고 Google도 캐시 불가하여, 오프라인 미리 받기는 **Esri 위성 1종(+ KIGAM 지질도 WMS)**만 지원합니다([magcore/tile_cache.py](file:///C:/magnetic/magcore/tile_cache.py#L20-L30), [#L45-L96](file:///C:/magnetic/magcore/tile_cache.py#L45-L96)).
  5. `#L24`: `App.jsx` `"320줄"` → 실제 **321줄**([frontend/src/App.jsx](file:///C:/magnetic/frontend/src/App.jsx#L1-L321)).
- **어떻게 고치면 되는가**: `72개`, `9종`, `15초~2분 동적 주기`, `Esri 위성·KIGAM 지질도 타일 미리 받기(OSM·Google은 온라인 전용)`, `약 320줄`로 수정합니다.
- **확신도**: 코드로 확인

### 3. `P1` · `구성` 표와 `화면 코드의 구성`이 실제 저장소 구조와 어긋남
- **위치**: [README.md](file:///C:/magnetic/README.md#L12-L18), [#L33](file:///C:/magnetic/README.md#L33), [#L79](file:///C:/magnetic/README.md#L79)
- **무엇이 문제인가**:
  - `구성` 표에 **`minemag/`**(지뢰탐지 전용 백엔드·프런트엔드 및 `run_minemag.bat`)이 빠져 있는데, `#L14`와 `#L79`에서는 `"지뢰탐지 전용 프로그램이 함께 쓴다"`, `"두 백엔드·두 프런트엔드 시험"`이라고 언급해 새 기여자가 두 번째 앱 위치를 찾지 못합니다.
  - `#L33`: `src/components/workflow/`를 `"왼쪽 단의 처리 단계 1~11을 절마다 한 파일로"`라고 적었으나, 실제로는 **7단계가 오른쪽 단**(`EditingPanels.jsx`)에 있고, **3~5**와 **6, 8**이 합쳐지고 **2-1**이 별도 파일이라 총 **8개 섹션 파일(+ `shared.jsx`)**입니다.
  - 프런트 분할 구조는 표로 상세히 적으면서, `backend/app/store.py`가 **8개 Mixin(`project_*.py`)**으로 분할된 구조([backend/app/store.py](file:///C:/magnetic/backend/app/store.py#L165))는 언급이 없습니다.
- **어떻게 고치면 되는가**: `구성` 표에 `minemag/` 행을 추가하고, `backend/` 행에 `store.py` + 8개 믹스인 구성을 1줄 명시하며, `src/components/workflow/` 설명을 `"왼쪽 단의 처리 단계(1, 2, 2-1, 3~5, 6·8, 9, 10, 11) 8개 섹션 파일"`로 고칩니다.
- **확신도**: 코드로 확인

### 4. `P1` · `기능 (화면 단계 순서)`의 번호 체계가 실제 UI와 어긋나고 순서가 뒤섞임
- **위치**: [README.md](file:///C:/magnetic/README.md#L79-L137)
- **무엇이 문제인가**:
  - 실제 UI는 `3~5. 필터 · 측선판별 · 보정`, `6, 8. 지도 표시 값`인데 README는 `5.`, `8–10.`으로 표기해 3·4·6번이 비어 보입니다.
  - `7. 수동 편집` 아래에 `5-1 비행 고도 정규화`가 끼어 번호가 거꾸로(`7 → 5-1 → 7-1`) 흐르고, `13–14` 안에서도 `14-7`이 `14-1`보다 먼저 나옵니다.
- **어떻게 고치면 되는가**: 실제 UI 번호(`0`, `1–2`, `2-1`, `3~5`, `5-0/5-1`, `7/7-1/7-2`, `6·8–10`, `11–12`, `13–14`, `15–17`)에 맞추거나, 번호 대신 작업 흐름별 기능군 제목을 쓰고 괄호로 화면 번호를 적습니다.
- **확신도**: 코드로 확인

### 5. `P1` · `run.bat` 브랜치 강제 전환 주의사항, AI 도우미 환경변수, 프런트 테스트 범위 누락
- **위치**: [README.md](file:///C:/magnetic/README.md#L42), [#L72-L73](file:///C:/magnetic/README.md#L72-L73), [#L133](file:///C:/magnetic/README.md#L133)
- **무엇이 문제인가**:
  - `run.bat`은 내부적으로 `_launch.bat`을 호출해 **`claude/magnetic-processing-improve` 브랜치로 `git switch` 및 `git pull`**을 수행합니다([run.bat](file:///C:/magnetic/run.bat#L1-L4)). 다른 브랜치에서 작업 중인 개발자가 무심코 실행하면 브랜치가 바뀌므로 주의가 필요합니다.
  - AI 해석 도우미를 쓰려면 환경변수 **`ANTHROPIC_API_KEY`**(선택 `MAGNETIC_CHAT_MODEL`)가 필요하다는 안내가 README에 없습니다([backend/app/chat.py](file:///C:/magnetic/backend/app/chat.py#L31), [#L182](file:///C:/magnetic/backend/app/chat.py#L182)).
  - 프런트엔드 테스트 대상이 `"요청·스트림 처리, 참조 레이어 목록, 대화 메시지 목록"` 3종으로 적혀 있으나, 실제는 `appStructure.test.js`와 **`observatoryFolder`, `runSelection`, `folderAccess`** 테스트까지 총 **7개 파일 57개 테스트**입니다.
- **어떻게 고치면 되는가**: `run.bat`의 대상 브랜치 전환 동작, `ANTHROPIC_API_KEY` 설정법, 프런트엔드 테스트 7개 파일 범위를 `실행`·`시험` 절에 짧게 보강합니다.
- **확신도**: 코드로 확인

### 6. `P2` · 기본 표출 기능(등고선·힐쉐이드·색상 스트레치·표시 경계)과 용도 프리셋 누락
- **위치**: [README.md](file:///C:/magnetic/README.md#L113-L118)
- **무엇이 문제인가**: 사용자가 일상적으로 쓰는 **등고선, 힐쉐이드, 색상 스트레치(선형/균등화/정규), 표시 경계 자동 생성·편집**([GriddingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx#L50-L225))과 앱 상단의 **용도 전환(광물자원탐사 / 근지표 표적탐지)**([LeftSidebar.jsx](file:///C:/magnetic/frontend/src/components/layout/LeftSidebar.jsx#L44-L59))이 기능 목록에 빠져 있습니다.
- **어떻게 고치면 되는가**: `8–10` 항목에 등고선·힐쉐이드·스트레치·표시 경계를, `기능` 첫머리에 용도 전환 프리셋을 1줄 추가합니다.
- **확신도**: 코드로 확인

### 7. `P2` · `docs/` 매뉴얼 PDF 재생성 명령과 `docs/seminar/` 안내 누락
- **위치**: [README.md](file:///C:/magnetic/README.md#L16), [#L49-L57](file:///C:/magnetic/README.md#L49-L57)
- **무엇이 문제인가**: [packaging/installer.iss](file:///C:/magnetic/packaging/installer.iss)가 설치본에 `docs/Magnetic_Processing_Technical_Manual.pdf`를 포함하지만, README에는 `python docs/build_manual.py`로 PDF를 다시 만드는 명령과 `docs/seminar/` 세미나 발표자료 존재가 빠져 있습니다.
- **어떻게 고치면 되는가**: `구성`의 `docs/` 행에 세미나 자료를 포함시키고, 설치본 빌드 명령 바로 앞에 `python docs/build_manual.py` 한 줄을 덧붙입니다.
- **확신도**: 코드로 확인

### 8. `P2` · 개발용 개별 실행(백엔드/프런트 핫리로딩) 안내 부재
- **위치**: [README.md](file:///C:/magnetic/README.md#L40-L57)
- **무엇이 문제인가**: `run.bat`(풀 빌드 + 단독 실행)과 설치본 빌드만 안내되어 있어, 코드를 이어받아 UI나 API를 수정할 개발자가 백엔드와 Vite dev 서버를 따로 띄우는 방법을 파악하기 어렵습니다.
- **어떻게 고치면 되는가**: `실행` 절에 백엔드 단독 실행(`backend/launcher.py` 또는 `uvicorn`)과 `frontend` `npm run dev` 명령 2줄을 추가합니다.
- **확신도**: 코드로 확인

---

## 3. [docs/seminar/build_deck.js](file:///C:/magnetic/docs/seminar/build_deck.js) (11건)

### 1. `P0` · 존재하지 않는 기능("하향 연속") 표기 및 실제 UI와 완전히 다른 "16단계 작업 흐름"
- **위치**: 슬라이드 20 (`"파생 격자와 변환"`, [build_deck.js](file:///C:/magnetic/docs/seminar/build_deck.js#L340)), 슬라이드 14 (`"16단계 작업 흐름을 한 화면에"`, [build_deck.js](file:///C:/magnetic/docs/seminar/build_deck.js#L255-L268))
- **무엇이 문제인가**:
  - 슬라이드 20은 `"상향·하향 연속"`을 제공한다고 적었으나, 실제 코드에는 하향연속이 없으며 [magcore/transforms.py](file:///C:/magnetic/magcore/transforms.py#L511-L514) docstring에 *"unlike downward continuation which amplifies noise and is not offered here"*라고 명시되어 있고 `height_m <= 0`이면 `ValueError`를 발생시킵니다. 지구물리 연구자 청중 앞에서 질의응답 시 바로 오류가 드러나는 항목입니다.
  - 슬라이드 14의 16단계 목록(`3 처리 · 4 격자 · 5 역산·오일러 · 6 표적 탐지 · 8 프로파일 · 9 반복 비행 비교 · 10 QC 인증 · 13 등고선·힐쉐이드 · 14 유망도 · 15 보고서`)이 실제 UI(`3~5 처리 · 6, 8 지도표시값 · 9 그리딩 · 10 파생그리드 · 13 3D역산 · 14 오일러 · 14-1 QC인증서 · 14-6 유망도 · 16 오프라인지도 · 17 거리/면적`)와 전혀 맞지 않아 옆 스크린샷(`ui_grid.png`)과 모순됩니다.
- **어떻게 고치면 되는가**: 슬라이드 20에서 `"상향·하향 연속"` → `"상향연속"`으로 정정하고, 슬라이드 14는 번호 나열 대신 실제 화면 구조에 맞춘 4~5개 작업 묶음으로 바꿉니다.
- **확신도**: 코드로 확인

### 2. `P0` · 11월 2일 이후 추가된 핵심 기능들이 발표자료에 전면 누락 + 관측소명 오기
- **위치**: 슬라이드 13, 17, 18, 19, 20, 21, 22, 32 ([commits_since_1102.txt](file:///C:/magnetic/docs/review_2026-12/commits_since_1102.txt) 대조)
- **무엇이 문제인가**: 11월 2일 이후 추가된 연구자 대상 핵심 기능들이 빠져 있거나 옛 사양으로 소개됩니다:
  - **슬라이드 17(일변화)**: 4관측소 IDW 합성만 소개하지만, 실제 국내 탐사에서는 **청양(CYG) 단독(폴더 일괄·비행일 자동 내려받기 + 스칼라 F 교란 시 XYZ 자동 대체)**(`4c91671`, `5ea11dd`)이 더 우수하다는 실측 결론이 나왔습니다([TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L494-L518)). 또한 폴백 문구(`#L300`)의 `"메모로(MMB)"`는 **메만베쓰(Memambetsu)**의 오기입니다([andong_summary.json](file:///C:/magnetic/docs/seminar/fig/andong_summary.json#L33)).
  - **슬라이드 21(해석)**: 3D 역산의 **범위 제약 풀이(0~1 SI, 가사도 잔차 436→3.9 nT / 안동 708→39 nT)**(`8e35d20`), **광역 배경 제거**(`56f1863`), **자료 없는 칸 마스킹(여유 띠 3칸)**(`164c5f2`), **유도자화 가정 위반(잔류자화) 자동 경고**(`a824d19`)가 누락되었습니다.
  - **슬라이드 18·19·20**: **이동 구간 자동 제외**(`82d10cd`), **이착륙 지면 표고 기반 센서 고도 크리깅 보정**(`6168798`), **블록·센서 간 레벨 맞춤**(`369d9ec`), **파생·오일러 신뢰도 전파 및 재현성 지도**(`92ff9f7`), **기준 격자 광역 배경 제거·RTP 기준 파생**(`8203619`), **고도 정규화 미적용 경고**(`56ef717`)가 빠졌습니다.
  - **납품·설계**: **탐사 설계 도우미(권장 측선 간격·비행 계획 KML)**(`8c6fb6d`), **Log_Drone 2센서(J1/J2) 공용 지원**(`cc47f47`), **내보내기 좌표계 선택·Geosoft XYZ·GeoPackage**(`11ea0fe`), **그림 포함 Word/HTML/PDF 보고서**(`b13cce5`)가 누락되었고, 슬라이드 13·22·23은 `.md`만 언급하며 슬라이드 32는 이미 구현된 `"자동 보고서 고도화"`를 다음 단계로 적고 있습니다.
- **어떻게 고치면 되는가**: 슬라이드 17을 "국내 청양 단독(자동 내려받기·F/XYZ 대조) + 국외·결측 시 INTERMAGNET 합성"으로 고치고 `"메모로"`→`"메만베쓰"` 정정. 슬라이드 18·21·22·32에 위 핵심 성과(특히 3D 역산 제약·잔류자화 경고, 신뢰도 전파, 센서 고도 보정, 탐사 설계, Word/HTML/PDF·Geosoft XYZ)를 반영합니다.
- **확신도**: 코드로 확인

### 3. `P0` · "그래서 기존 상용 프로그램(Oasis montaj 등)과 뭐가 다른가?"에 대한 직접적 답이 없음
- **위치**: 슬라이드 7 (`"유인 항공 자력탐사 vs 드론 자력탐사"`), 슬라이드 10 (`"기존 처리 흐름의 빈틈"`), 슬라이드 11 (`"DroneMag Studio의 설계 목표"`)
- **무엇이 문제인가**: 슬라이드 7은 플랫폼(유인 항공 vs 드론) 비교이고, 슬라이드 10은 일반적 문제 제기만 있어, Oasis montaj 등을 아는 지구물리 연구자가 발표를 듣고 가장 먼저 물을 **"상용 소프트웨어 대신 이걸 써야 할 이유"**가 한 장에 정리되어 있지 않습니다.
- **어떻게 고치면 되는가**: 슬라이드 10~11 자리(또는 3장 마무리)에 **"기존 상용 도구 대비 DroneMag Studio의 차별점"** 비교표 1장을 신설합니다. 핵심 5가지: ① 드론 특화 보정 내장(이동 구간 자동 제외·스웨이·센서 고도 크리깅·3층 등가층 고도 정규화), ② 국내 탐사 원클릭 연계(청양 관측소 자동 내려받기·KIGAM 지질도 WMS/WFS 암상 통계·국내 TM), ③ "조용한 보정" 대신 "근거와 경고 제시"(헤딩 자기판정·파생/오일러 신뢰도 전파·잔류자화 경고·측선 분해능 진단), ④ 비행 전 설계(KML)부터 3D 역산·그림 포함 보고서(Word/HTML/PDF)까지 단일 흐름, ⑤ 상용 툴과 공존(Geosoft XYZ·GeoPackage 내보내기, 무료·로컬 단독 실행).
- **확신도**: 코드로 확인

### 4. `P0` · 안동 적용 사례의 처리 수치가 11월 2일 버그·미적용 상태의 낡은 수치
- **위치**: 슬라이드 16, 18, 26, 27 ([build_deck.js](file:///C:/magnetic/docs/seminar/build_deck.js#L282-L318), [#L408-L438](file:///C:/magnetic/docs/seminar/build_deck.js#L408-L438)), [andong_summary.json](file:///C:/magnetic/docs/seminar/fig/andong_summary.json), [andong_process_summary.json](file:///C:/magnetic/docs/seminar/fig/andong_process_summary.json)
- **무엇이 문제인가**:
  - [andong_process_summary.json](file:///C:/magnetic/docs/seminar/fig/andong_process_summary.json)은 11월 중순 수정 전 산출물입니다. `line_resolution`이 `"name 'active' is not defined"`로 실패했고(`#L109`), 관측소 1분 자료인데 `base_qc`가 92점을 디스파이크하고 2분을 잘랐으며(`#L38-L43`), 이동 구간이 측선에 섞여 있습니다.
  - 11-11 이동 구간 자동 제외 이후 최신 안동 실측([TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L254-L259))은 측선 **41 → 37개**, 잡음 기준 초과 측선 **7 → 1개**, 전체 4차 차분 RMS **0.433 → 0.036 nT**, 레벨링 후 거칠기 **3.91 → 2.61 nT**로 크게 개선되었습니다. 낡은 `0.43 nT`(참고 기준 0.1 nT의 4배)를 그대로 보이면 자료 품질에 대한 불필요한 오해를 삽니다.
  - 슬라이드 27 표의 그리딩이 `"셀 5 m, 최소곡률, 평면 추세"`로 되어 있고 슬라이드 19도 최소곡률을 첫머리에 두어 기본값(`linear`, [backend/app/models.py](file:///C:/magnetic/backend/app/models.py#L383))과 혼동됩니다.
- **어떻게 고치면 되는가**: 최신 코드로 안동 요약 JSON·그림을 재생성해 슬라이드 16·18·26·27 수치를 업데이트하고(이동 구간 제외 전후 0.433 → 0.036 nT 비교 자체를 강점으로 활용 가능), 그리딩 기본값(`linear`)과 사례 설정을 구분해 적습니다.
- **확신도**: 코드로 확인

### 5. `P1` · 규모·지표 숫자(모듈 수·줄 수·테스트 수·커밋 수·날짜)가 낡고 출처 불명 수치 1건 존재
- **위치**: 슬라이드 1(표지), 슬라이드 13 (`#L240, #L246`), 슬라이드 18 (`#L311`), 슬라이드 23 (`#L374-L377`), 슬라이드 32 (`#L475`)
- **무엇이 문제인가**:
  - `magcore`: 슬라이드 13·23의 `62개 모듈, 약 15,500줄` → 실제 **`72개 모듈(__init__.py 제외), 19,420줄`**.
  - 테스트·커밋: `706개(백엔드 90개 파일)`, `155+ 커밋 (2026-07 ~ 11)` → 11-02 이후 36개 커밋이 추가되었고 프런트엔드 테스트 57개(7개 파일)와 e2e/안동 회귀 시험이 편입되어 실제 수치가 크게 늘었습니다.
  - 슬라이드 18 `"해남 자료: 고도 산포 47.6 nT → 잔차 4.9 nT, 83초"` — "고도 산포"에 단위 `nT`가 붙어 물리량이 불분명하며 매뉴얼 3.13절(합성 시험 `7.07 → 0.43 nT`)에도 없는 수치입니다.
  - 표지 날짜 `2026년 11월`도 발표 시점에 맞게 갱신이 필요합니다.
- **어떻게 고치면 되는가**: `72개 모듈(약 19,400줄)` 및 최신 pytest·npm test·git 커밋 수로 갱신하고, 슬라이드 18의 고도 정규화 수치는 물리량 정의와 출처를 명확히 고칩니다(예: 매뉴얼 합성 시험 `기준 고도 참값 오차 7.1 → 0.4 nT`).
- **확신도**: 모듈 수·줄 수·커밋 추가·프런트 테스트 수는 코드로 확인 / 백엔드 최신 총 테스트 수는 추정(셸 실행 금지)

### 6. `P1` · 오프라인 배경지도 지원 범위 오류(OSM 제거 미반영)
- **위치**: 슬라이드 22 (`"지도, 참조 레이어, 현장 운용"`, [build_deck.js](file:///C:/magnetic/docs/seminar/build_deck.js#L362))
- **무엇이 문제인가**: `"배경지도: OSM·Esri·Google 위성, 오프라인 타일 미리 받기"`라고 묶어 써서 셋 다 오프라인 받기가 되는 것처럼 보입니다. 실제로는 11-10 이후 OSM은 타일 정책·403 차단으로 캐시에서 제거되었고 Google도 캐시 불가하여, 오프라인 미리 받기는 **Esri 위성 영상과 KIGAM 지질도 WMS**만 지원합니다([magcore/tile_cache.py](file:///C:/magnetic/magcore/tile_cache.py#L20-L30), [#L45-L96](file:///C:/magnetic/magcore/tile_cache.py#L45-L96)).
- **어떻게 고치면 되는가**: `"온라인 배경지도: OSM·Esri·Google 위성 / 오프라인 캐시: Esri 위성·KIGAM 지질도 WMS"`로 분리 표기합니다.
- **확신도**: 코드로 확인

### 7. `P1` · 논리 흐름 단절 (1) — 3장 끝의 MineMag(슬라이드 24)가 안동 사례 직전에 끼어듦
- **위치**: 슬라이드 23 → **슬라이드 24 (`"파생 제품 — MineMag"`)** → 슬라이드 25 (`"4. 안동 적용 사례"`)
- **무엇이 문제인가**: 광물·지질 자력탐사 프로그램의 구조와 검증(슬라이드 12~23) 직후 갑자기 지뢰·불발탄·사족보행로봇 얘기로 전환되었다가, 다음 장에서 다시 안동 광물 자력탐사 사례로 돌아와 흐름이 끊깁니다.
- **어떻게 고치면 되는가**: 슬라이드 24를 **4장 안동 적용 사례 뒤, 맺음(슬라이드 32) 바로 앞**으로 옮겨 "공용 엔진(`magcore`)의 확장 적용 사례"로 배치합니다.
- **확신도**: 코드로 확인

### 8. `P1` · 논리 흐름 단절 (2) — 3장과 4장에서 동일한 안동 그림 3장이 중복되고 4장에 3D 역산·진단 사례가 빠짐
- **위치**: 슬라이드 16 & 26 (`andong_lines.png`), 슬라이드 19 & 28 (`andong_anomaly.png`), 슬라이드 20 & 29 (`andong_derivatives.png`), 슬라이드 29·31
- **무엇이 문제인가**:
  - 3장에서 이미 보여 준 안동 그림 3장을 4장에서 똑같이 재사용합니다. 특히 슬라이드 29(`"파생 격자"`)는 슬라이드 20과 동일한 그림 한 장만 있고 캡션도 해석 요점도 없어 빈 슬라이드처럼 보입니다.
  - 3장(슬라이드 21)에서 3D 역산을 강조해 놓고 정작 안동 사례에서는 오일러(슬라이드 31)만 보여 주고 끝납니다. 안동 실자료에서 확인된 **측선 분해능 한계(100 m 간격, 이웃 미예측 42%)**([TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1185-L1188)), **잔류자화 경고(6곳 중 1곳 104° 판정)**([#L1260-L1265](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L1260-L1265)), **3D 역산 결과**가 빠진 것이 아쉽습니다.
- **어떻게 고치면 되는가**: 3장 예시 그림은 해남·가사도나 UI·개념도로 교체하거나, 4장의 슬라이드 28~29를 해석 주석이 들어간 1장으로 합치고 남는 1장에 **안동 3D 역산 단면 + 잔류자화/측선 분해능 진단 결과**를 넣습니다.
- **확신도**: 코드로 확인

### 9. `P1` · 글이 과도하게 많아 발표장에서 읽히지 않는 슬라이드 3장
- **위치**: 슬라이드 10 (`"기존 처리 흐름의 빈틈"`), 슬라이드 11 (`"DroneMag Studio의 설계 목표"`), 슬라이드 14 (`"16단계 작업 흐름을 한 화면에"`)
- **무엇이 문제인가**:
  - 슬라이드 10은 카드 6개에 2~3줄짜리 산문이 빼곡합니다.
  - 슬라이드 11은 좌측 불릿 10줄(제목 5 + 하위 5)과 우측 그림 2장이 한 장에 몰려 있습니다.
  - 슬라이드 14는 좁은 우측 열(4인치)에 18개 단계 이름을 7줄로 압축해 가독성이 떨어집니다.
- **어떻게 고치면 되는가**: 슬라이드 10은 3축 핵심 비교표로 압축하고, 슬라이드 11은 핵심 목표 4줄 + 대표 화면 1장으로 정리하며, 슬라이드 14는 우측 텍스트 목록 대신 스크린샷 위에 4개 영역 콜아웃을 얹습니다.
- **확신도**: 코드로 확인

### 10. `P2` · 그림·비교 차트로 바꾸면 설득력이 크게 올라가는 텍스트 전용 슬라이드 2장
- **위치**: 슬라이드 15 (`"자료 적재와 품질검사 (QC)"`), 슬라이드 18 (`"드론 전용 보정 — 헤딩, 흔들림, 고도"`)
- **무엇이 문제인가**: 두 장 모두 그림 없이 카드·글만으로 채워져 있습니다. 특히 슬라이드 18은 드론 전용 프로그램의 핵심 가치를 보여 주는 장인데 보정 전후 시각 대비가 없어 효과가 체감되지 않습니다.
- **어떻게 고치면 되는가**: 슬라이드 15에는 4차/8차 차분 잡음 QC 또는 줄무늬 스펙트럼 진단 그림 1장을 넣고 카드를 3~4개로 줄입니다. 슬라이드 18은 좌측에 보정 전후(고도 정규화 또는 이동 구간 제외·레벨링) 비교 그림, 우측에 3개 보정 요약으로 바꿉니다.
- **확신도**: 코드로 확인

### 11. `P2` · 잡음 QC "기준(0.1 nT)" 절대값 오해 소지 및 오일러 해 수의 조건 표기 누락
- **위치**: 슬라이드 15 (`#L274`), 슬라이드 31 (`#L458-L468`)
- **무엇이 문제인가**:
  - 슬라이드 15가 4차·8차 차분 기준을 `"기준(0.1 nT)"`처럼 절대 고정 기준인 듯 적었으나, 실제로는 샘플링 주파수에 비례하는 **참고값(10 Hz 기준 0.1 nT)**입니다([TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L317-L319)).
  - 슬라이드 31은 5 m 격자 기준 오일러 해 `2,428개`를 보여 주는데([andong_summary.json](file:///C:/magnetic/docs/seminar/fig/andong_summary.json#L209)), 매뉴얼 9.9절([TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md#L2084))은 10 m 격자 기준 `2,214개`로 적혀 있어 격자 셀 크기 표기가 없으면 청중이 매뉴얼과 대조할 때 혼동합니다.
- **어떻게 고치면 되는가**: 슬라이드 15에 `"참고 기준(10 Hz에서 0.1 nT)"`으로 표기하고, 슬라이드 31 캡션에 `셀 5 m` 조건과 파생 신뢰도 연계 가능성을 덧붙입니다.
- **확신도**: 코드로 확인

---

## 가장 먼저 고칠 3건 (문서별)

### [TECHNICAL_MANUAL.md](file:///C:/magnetic/docs/TECHNICAL_MANUAL.md)
1. **7장 기본값 표·9장 앞부분의 낡은 값 3종 일괄 정정**(`line_params` 20 m/5 m, 그리딩 자동 반경 1.2배 + 내부 공백 2.4배, 자동 저장 15초~2분 동적 주기) — 사용자가 가장 먼저 참고하는 요약표가 코드·본문과 어긋나 있습니다.
2. **코드와 어긋난 알고리즘 설명 및 내부 모순 3건 정리**(5.6절 `detrend` 단순 최소제곱 문구 제거, 3.5절 `merge_continued_lines` 진행 방향 검사 여부, 3.7절 `base_segments` 평균 복원 여부).
3. **10장 메뉴 대응표·권장 작업 순서 최신화 + 9장·5.1.1·5.5A 재배치** — 실제 UI 번호·누락 패널 6종을 맞추고, 9장에 몰린 12개 절과 `5.1.1`/`5.5A`를 제자리로 옮기면 매뉴얼 전체의 길 찾기가 단번에 정리됩니다.

### [README.md](file:///C:/magnetic/README.md)
1. **11월~12월 추가 기능 일괄 반영**(청양 베이스 이용, 탐사 설계 도우미, 센서 고도 보정, 블록 레벨 맞춤, 이동 구간 제외·클릭 선택, 3D 역산 제약·여유 띠·잔류자화 경고, 그림 포함 Word/HTML/PDF 보고서, 내보내기 좌표계·Geosoft XYZ·GeoPackage, 벡터·대용량 GeoTIFF 직접 타일, 진행률·취소, URL 재열기).
2. **틀린 숫자·동작 5곳 정정**(모듈 `68→72개`, 컬러맵 `8→9종`, 자동 저장 `2분→15초~2분 동적 주기`, 오프라인 타일 캐시 `Esri·KIGAM 한정 / OSM 제외`, `App.jsx` `약 320줄`).
3. **`구성`·`실행`의 개발자 필수 정보 보완**(`minemag/` 행 추가, `backend/` 8개 믹스인·`workflow/` 8개 파일 정정, `run.bat` 브랜치 강제 전환 주의, `ANTHROPIC_API_KEY` 안내).

### [docs/seminar/build_deck.js](file:///C:/magnetic/docs/seminar/build_deck.js)
1. **명백한 사실 오류 3건 즉시 수정**(슬라이드 20 `"하향 연속"` 삭제, 슬라이드 14 실제 UI와 다른 16단계 목록 개편, 슬라이드 17 `"메모로"`→`"메만베쓰"` 및 슬라이드 22 OSM 오프라인 캐시 제외 반영).
2. **안동 사례 수치·그림 재생성 + 11~12월 핵심 성과 반영**(이동 구간 제외 후 안동 잡음 `0.433→0.036 nT`, 청양 단독 베이스 + F/XYZ 대조, 3D 역산 범위 제약·잔류자화 경고, 신뢰도 전파, 센서 고도 보정, 탐사 설계 도우미, 그림 포함 Word/HTML/PDF·Geosoft XYZ, `magcore` 72개 모듈·최신 테스트 수).
3. **"기존 상용 프로그램(Oasis montaj 등)과 무엇이 다른가" 비교 슬라이드 신설 + 흐름 정리**(MineMag을 안동 사례 뒤로 이동, 3·4장 안동 그림 중복 제거 후 4장에 안동 3D 역산·잔류자화/분해능 진단 추가).
