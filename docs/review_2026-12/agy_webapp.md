`docs/review_2026-12/brief_webapp.md` 기준에 따라 DroneMag Studio 웹앱(`frontend/src`, `backend/app`, `magcore`)을 사용자 관점에서 검토한 결과입니다. 총 24건이며, 모든 항목은 코드를 직접 읽어 확인했습니다(추정이 섞인 부분은 별도 표기).

---

### 1. 조용히 틀리게 만드는 화면

1. **P0 · 범례 단위·소수점·포인트 제목이 파생그리드·역산 단면·자력 이상에서 틀리게 표시됨**
   - 위치: [MapReadout.jsx:91-94](file:///C:/magnetic/frontend/src/components/layout/MapReadout.jsx#L91-L94), [Legend.jsx:62,75,172,187](file:///C:/magnetic/frontend/src/components/Legend.jsx#L62-L75), [MapView.jsx:310](file:///C:/magnetic/frontend/src/components/MapView.jsx#L310)
   - 무슨 일이 일어나는가: 사용자가 `1VD`(`nT/m`), `2VD/dXX`(`nT/m²`), `틸트각/세타맵`(`°`), 또는 `3차원 역산 수평 단면`(`SI`)을 지도에 띄운 뒤 범례를 보면 `MapReadout.jsx:93`이 `unit="nT"`를 고정 전달해 모든 단위가 `(nT)`로 나온다. 역산 단면에서는 제목이 `역산 자화율 (SI) ... (nT)`로 모순되고, `Legend.jsx:75,187`이 눈금을 소수 1자리(`toFixed(1)`), 통계를 2자리(`toFixed(2)`)로 잘라 `0.001~0.05 SI` 범위가 전부 `0.0`/`0.00`으로 뭉개진다. 또한 기본 표시 값인 `자력 이상(anomaly)` 상태에서 측점에 마우스를 올려도 `Legend.jsx:172`가 제목을 항상 `선택 포인트 (TMI)`로 출력하고, `MapView.jsx:310` 등고선 툴팁도 단위와 무관하게 항상 `nT`를 붙인다.
   - 고치는 방법: [MapView.jsx:847](file:///C:/magnetic/frontend/src/components/MapView.jsx#L847)의 `OVERLAY_VALUE_INFO`(이름·단위·소수 자릿수)를 공용 모듈로 빼서 `MapReadout`→`Legend`와 `ContourLayer`가 같은 단위·자릿수를 쓰게 하고, `Legend.jsx:172`는 `valueField`에 따라 `(자력 이상)` / `(TMI)`로 분기한다.
   - 확신도: 높음 (코드 직접 확인).

2. **P0 · "베이스 자료 없이 진행"을 켠 뒤 베이스·INTERMAGNET을 올려도 일변화 보정이 계속 생략됨**
   - 위치: [BaseStationSection.jsx:34-37,57-70](file:///C:/magnetic/frontend/src/components/workflow/BaseStationSection.jsx#L34-L70), [useSurveyUploads.js:65-75,209-219,244-254](file:///C:/magnetic/frontend/src/hooks/useSurveyUploads.js#L65-L75), [store.py:766-773](file:///C:/magnetic/backend/app/store.py#L766-L773)
   - 무슨 일이 일어나는가: 연구자가 처음에 `베이스 자료 없이 진행`을 체크했다가, 나중에 현장 베이스 파일(`.csv/.txt`)을 업로드하거나 INTERMAGNET 단일/주변 관측소 자료를 "이 자료를 베이스 자료로 사용"으로 적용한다. 청양 폴더 경로(`afterObservatoryFolder`)만 `diurnal_params.mode`를 `"base_station"`으로 되돌리고, 일반 파일 업로드와 INTERMAGNET 적용 경로는 `mode`를 바꾸지 않는다. 백엔드(`store.py:766`)는 베이스 자료가 올라와 있어도 `mode == "assume_constant"`를 우선하므로, 사용자는 방금 올린 베이스로 일변화 보정이 되었다고 믿지만 실제로는 보정이 전혀 빠지지 않는다.
   - 고치는 방법: `handleUploadBase`, `handleApplyIntermagnet`, `handleApplyNearestIntermagnet` 성공 시 `diurnal_params.mode === "assume_constant"`이면 자동으로 `"base_station"`으로 전환한다.
   - 확신도: 높음 (코드 직접 확인).

3. **P0 · 역산 수평 단면을 보고 있을 때 신뢰도 계산·내보내기·경계 수정이 전부 422 실패함**
   - 위치: [useInversion.js:97](file:///C:/magnetic/frontend/src/hooks/useInversion.js#L97), [useGridDisplay.js:121,173-179,369-456](file:///C:/magnetic/frontend/src/hooks/useGridDisplay.js#L121-L179), [models.py:276-280](file:///C:/magnetic/backend/app/models.py#L276-L280), [api.js:542](file:///C:/magnetic/frontend/src/api.js#L542)
   - 무슨 일이 일어나는가: 사용자가 13번에서 역산 수평 단면의 `지도에 표시`를 누르면 `activeTransform`이 `"inversion_slice"`로 바뀐다. 이어서 왼쪽 패널의 `신뢰도 레이어 계산 (지금 보는 파생 그리드: inversion_slice)`이나 `현재 결과(INVERSION_SLICE)를 GeoTIFF/XYZ/Surfer GRD/GeoPackage로 저장`을 누르거나 표시 경계를 수정하면 `transform: "inversion_slice"`를 `/transform/*` API로 보낸다. 서버의 `TransformName`에는 `"inversion_slice"`가 없어 422 오류로 실패한다. (백엔드 `/inversion/slice/geotiff`와 `api.js:542` `exportInversionSliceGeotiff`가 이미 있는데 화면 어디에서도 쓰이지 않는다.)
   - 고치는 방법: `activeTransform === "inversion_slice"`일 때 GeoTIFF 저장은 `exportInversionSliceGeotiff`로 분기하고, 미지원 내보내기·신뢰도 버튼은 비활성화(사유 표시)하며, `refreshCurrentOverlay()`에서는 `handleShowInversionSlice()`를 호출한다.
   - 확신도: 높음 (코드 직접 확인).

4. **P0 · 수동 측선 편집 체크박스가 실제 제외·복원 상태와 어긋남**
   - 위치: [LineEditor.jsx:99-111,165](file:///C:/magnetic/frontend/src/components/LineEditor.jsx#L99-L165), [project_common.py:242-292](file:///C:/magnetic/backend/app/project_common.py#L242-L292)
   - 무슨 일이 일어나는가: `LineEditor`가 제외된 측선 여부를 서버 상태가 아닌 컴포넌트 내부 `useState(new Set())`(`uncheckedLines`)로만 기억한다. 사용자가 `수동 편집 모두 되돌리기`를 누르거나, 지도 클릭(`RunSelectionCard`)·폴리곤 그리기·비행 경로 편집기로 측선을 제외/복원하거나, 저장된 프로젝트를 불러오거나 재처리를 실행해도 `uncheckedLines`가 바뀌지 않는다. 그 결과 이미 복원된 측선이 체크 해제 상태로 보이거나, 이미 제외된 측선이 사용 중인 것처럼 체크되어 있다.
   - 고치는 방법: 백엔드 `_line_summaries`에 각 측선의 활성 포인트 수(또는 전체 제외 여부)를 담아 보내고, `LineEditor`는 로컬 `Set` 대신 그 값으로 체크 상태를 표시한다.
   - 확신도: 높음 (코드 직접 확인).

5. **P0 · 프로젝트 불러오기·자동복구 시 DEM/캘리브레이션 상태가 사라지고 이전 프로젝트 해석 레이어가 남음**
   - 위치: [App.jsx:90-119](file:///C:/magnetic/frontend/src/App.jsx#L90-L119), [project_persistence.py:451-471](file:///C:/magnetic/backend/app/project_persistence.py#L451-L471), [LeftSidebar.jsx:106](file:///C:/magnetic/frontend/src/components/layout/LeftSidebar.jsx#L106)
   - 무슨 일이 일어나는가: 프로젝트 저장 설명에는 DEM까지 담아 저장한다고 되어 있고 실제 zip에도 저장되지만, `session_summary()`(`project_persistence.py:451`)는 `dem_name`과 `heading_calibration_summary`를 반환하지 않고 `applyLoadedProject()`(`App.jsx:90`)도 `demStatus`를 복원하지 않는다. DEM이 든 프로젝트를 열면 13번 패널에 DEM이 없는 것처럼 `추정 비행고도 AGL` 입력창이 뜨지만, 실제 역산 시에는 숨겨진 저장 DEM이 사용되어 입력한 AGL이 조용히 무시된다. 또한 작업 중 다른 프로젝트를 열 때 이전 프로젝트의 오일러·표적탐지·리니어먼트·심도·접촉면·유망도·지질통계·이상후보·구조물탐지·신뢰도 레이어·측정값이 초기화되지 않아 새 지도 위에 이전 프로젝트 결과가 그대로 겹쳐 나온다.
   - 고치는 방법: `session_summary()`에 `dem_status`, `heading_calibration_summary`, `n_manual_smoothed`를 추가해 `applyLoadedProject()`에서 복원하고, 동시에 이전 프로젝트의 모든 해석 결과·측정·편집 상태를 초기화한다.
   - 확신도: 높음 (코드 직접 확인).

6. **P0 · 측선 겹침(앞/뒤) 전환 배지를 눌러도 화면 변화·재처리 안내가 전혀 없음**
   - 위치: [LineEditor.jsx:186-209](file:///C:/magnetic/frontend/src/components/LineEditor.jsx#L186-L209), [EditingPanels.jsx:104-116](file:///C:/magnetic/frontend/src/components/layout/EditingPanels.jsx#L104-L116)
   - 무슨 일이 일어나는가: 중단 후 재개된 측선에 표시되는 `겹침 앞/뒤 XXm` 배지 툴팁은 "클릭하면 반대쪽 자료로 바꿉니다"라고 안내한다. 그러나 클릭해도 `EditingPanels.jsx:106`은 `processParams.line_params.overlap_overrides`만 바꿀 뿐 재처리를 실행하지 않고, 배지 텍스트(`processSummary.line_overlaps.decisions` 기준)도 그대로이며 "자료 처리 실행을 다시 눌러야 적용됩니다"라는 알림도 없다. 사용자는 클릭이 고장 난 줄 알거나 바뀐 줄 알고 그대로 그리딩한다.
   - 고치는 방법: 배지에 `overlap_overrides`의 대기 상태(`뒤로 변경 예정 — 재처리 필요`)를 바로 반영하고, 클릭 시 재처리 안내(또는 즉시 재처리 실행)를 제공한다.
   - 확신도: 높음 (코드 직접 확인).

7. **P1 · 화면 기본값·표시 문구가 백엔드 `models.py` 및 실제 계산과 다른 3곳**
   - 위치: [GriddingSection.jsx:31,43](file:///C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx#L31-L43), [DerivedGridSection.jsx:90](file:///C:/magnetic/frontend/src/components/workflow/DerivedGridSection.jsx#L90), [appDefaults.js:97](file:///C:/magnetic/frontend/src/appDefaults.js#L97), [models.py:298,981](file:///C:/magnetic/backend/app/models.py#L298), [project_grids.py:296](file:///C:/magnetic/backend/app/project_grids.py#L296)
   - 무슨 일이 일어나는가: (a) 실제 그리드 보간 기본값은 프론트([useGridDisplay.js:17](file:///C:/magnetic/frontend/src/hooks/useGridDisplay.js#L17))와 백엔드(`models.py:298`) 모두 `linear`인데, `GriddingSection.jsx:31` 선택지에는 `원본 셀 (가장 빠름, 기본값)`이라 적혀 있고 `DerivedGridSection.jsx:90` 툴팁도 `"기본 보간법인 '원본 셀'"`이라 설명해 사용자가 미분 인공물이 심한 `nearest`로 바꾸도록 오도한다. (b) `GriddingSection.jsx:43` 보간 반경 자동값 placeholder는 `0.6 * line_spacing_m`으로 계산해 보여주지만 실제 백엔드(`project_grids.py:296`)는 `1.2 * line_spacing_m`(및 국소 간격 적응형)을 사용한다. (c) `appDefaults.js:97`의 `DEFAULT_ANOMALY_CANDIDATE_PARAMS.cell_size_m`은 `5.0` m인데 `models.py:981` `AnomalyCandidateRequest.cell_size_m` 기본값은 `2.0` m다.
   - 고치는 방법: `(기본값)` 표기를 `선형(Linear)`로 옮기고 `DerivedGridSection.jsx:90` 툴팁을 수정하며, `GriddingSection.jsx:43` 계수를 `1.2`로 고치고 `AnomalyCandidateRequest.cell_size_m` 기본값을 한 값으로 맞춘다.
   - 확신도: 높음 (코드 직접 확인).

8. **P1 · 직접 그리거나 불러온 표시 경계가 재처리 시 경고 없이 덮어써지며 끌 옵션도 없음**
   - 위치: [models.py:265](file:///C:/magnetic/backend/app/models.py#L265), [store.py:1009-1015](file:///C:/magnetic/backend/app/store.py#L1009-L1015), [ProcessingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx), [GriddingSection.jsx](file:///C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx)
   - 무슨 일이 일어나는가: 백엔드 `ProcessParams.auto_display_boundary`는 기본값이 `True`이며 주석에도 "재처리 시 수동 경계를 덮어쓰니 유지하려면 끄라"고 되어 있다. 그러나 화면 어디에도 이 옵션을 끄는 체크박스가 없고 `appDefaults.js`에도 필드가 없다. 연구자가 수동으로 경계를 그리거나 JSON 파일로 불러온 뒤 필터나 보정 옵션 하나를 바꿔 재처리하면 경계가 예고 없이 자동 경계로 교체된다.
   - 고치는 방법: `GriddingSection`에 `재처리 시 표시 경계 자동 생성` 체크박스를 두고, 사용자가 직접 경계를 그리거나 불러오면 자동으로 끄거나 유지 여부를 묻는다.
   - 확신도: 높음 (코드 직접 확인).

9. **P1 · 저장된 프로젝트를 열면 이미 적용된 수동 스무딩이 "없음"으로 뜨고 되돌릴 수 없음**
   - 위치: [useProcessingEdits.js:44,280](file:///C:/magnetic/frontend/src/hooks/useProcessingEdits.js#L44), [LineEditor.jsx:350-384](file:///C:/magnetic/frontend/src/components/LineEditor.jsx#L350-L384)
   - 무슨 일이 일어나는가: 수동 스무딩을 적용한 프로젝트를 저장했다가 다시 열거나 페이지를 새로고침(`?project=...`)하면 백엔드는 `manual_smooth_point_ids`를 복원해 스무딩된 자력값을 유지한다. 하지만 프론트엔드의 `smoothHistory`가 빈 배열(`[]`)이라 `LineEditor`에는 `적용된 스무딩 없음`으로 표시되고 `↩ 실행취소`와 `전체 되돌리기` 버튼이 모두 비활성화되어 기존 스무딩을 풀 방법이 없어진다.
   - 고치는 방법: `process_summary()`에 `n_manual_smoothed`(스무딩된 포인트 수)를 포함시키고, 그 값이 0보다 크면 `LineEditor`에 `스무딩 적용 중 (N점)`을 표시하며 `전체 되돌리기` 버튼을 활성화한다.
   - 확신도: 높음 (코드 직접 확인).

10. **P1 · 3차원 역산용으로 그린 지질 블록 폴리곤이 지도에 그려지지 않음**
    - 위치: [InversionPanel.jsx:161-190](file:///C:/magnetic/frontend/src/components/InversionPanel.jsx#L161-L190), [MapArea.jsx:104](file:///C:/magnetic/frontend/src/components/layout/MapArea.jsx#L104), [MapView.jsx:762](file:///C:/magnetic/frontend/src/components/MapView.jsx#L762)
    - 무슨 일이 일어나는가: 연구자가 13번에서 `+ 지질 블록 그리기`로 지질도 위에 암상 경계 폴리곤을 그리면, 완성하는 즉시 지도에서 폴리곤이 사라지고 목록에만 `#1 지질블록 1`이 추가된다. `MapArea.jsx:104`가 `MapView`의 `geologyUnits`에 14-7번 KIGAM 지질통계 GeoJSON(`geologyStatsResult?.geojson`)만 전달하고, 역산용 사용자 블록(`geologyUnits`)을 그리는 레이어가 없기 때문이다. 여러 블록을 그릴 때 영역이 빠졌는지 겹쳤는지 눈으로 확인할 수 없다.
    - 고치는 방법: `MapView.jsx`에 역산용 사용자 `geologyUnits` 배열의 `path`·`name`·`susceptibility_si`를 폴리곤과 라벨로 표시하는 레이어를 추가한다.
    - 확신도: 높음 (코드 직접 확인).

11. **P1 · 지점값 확인(Inspect) 모드가 다른 지도 도구와 배타적이지 않아 클릭이 이중 동작함**
    - 위치: [App.jsx:57-64](file:///C:/magnetic/frontend/src/App.jsx#L57-L64), [useGridDisplay.js:291-294,306-312](file:///C:/magnetic/frontend/src/hooks/useGridDisplay.js#L291-L312), [MapView.jsx:873-878](file:///C:/magnetic/frontend/src/components/MapView.jsx#L873-L878)
    - 무슨 일이 일어나는가: `exitAllDrawModes()`(`App.jsx:57`)에 `setInspectMode(false)`가 빠져 있고, `toggleInspectMode`와 범례의 `📍이동`(`handleJumpToExtremum`)도 `exitAllDrawModes()`를 호출하지 않는다. 그래서 영역 그리기나 거리 측정을 켠 상태에서 `지점값 확인`·`📍이동`을 누르거나 반대로 켜면, 지도를 클릭할 때마다 도형 꼭짓점이 찍히면서 동시에 지점값 핀까지 함께 꽂힌다.
    - 고치는 방법: `exitAllDrawModes()`에 `setInspectMode(false)`를 추가하고, `toggleInspectMode`·`handleJumpToExtremum`에서 `inspectMode`를 켤 때 `exitAllDrawModes()`를 먼저 호출한다.
    - 확신도: 높음 (코드 직접 확인).

12. **P1 · 센서 고도·고도 정규화·블록 맞춤·재비행 보정 적용 후 지도에 예전 그리드가 경고 없이 남음**
    - 위치: [EditingPanels.jsx:44-59,130-147](file:///C:/magnetic/frontend/src/components/layout/EditingPanels.jsx#L44-L59), [store.py:2038-2051](file:///C:/magnetic/backend/app/store.py#L2038-L2051)
    - 무슨 일이 일어나는가: 측선 제외는 `setOverlay(null)`로 예전 그리드를 치우고 스무딩은 그리드를 다시 그리지만, `5-0 센서 고도 보정`, `5-1 비행 고도 정규화`, `5-0 블록·센서 간 레벨 맞춤`, `재비행 구간 비교`의 `onApplied`는 `processSummary`와 `points`만 갱신하고 지도의 `overlay`를 그대로 둔다. 백엔드 `DERIVED_RESULTS`(`store.py:2038`)에도 그리드가 포함되지 않아 상단 노란 배너(`stale_results`)에도 현재 지도가 옛 자료 기반이라는 경고가 뜨지 않는다. 사용자는 보정이 반영된 그리드를 보고 있다고 오해한다.
    - 고치는 방법: 네 패널의 `onApplied`에서 `overlay`가 표시 중이면 `refreshCurrentOverlay()`로 갱신하거나 `setOverlay(null)`로 비우고 재그리딩을 안내한다.
    - 확신도: 높음 (코드 직접 확인).

13. **P1 · 다중 구역 자동 경계가 있을 때 "0. 탐사 설계 도우미" 비행 계획이 422 실패함**
    - 위치: [SurveyDesignPanel.jsx:63-67](file:///C:/magnetic/frontend/src/components/SurveyDesignPanel.jsx#L63-L67), [project_grids.py:165](file:///C:/magnetic/backend/app/project_grids.py#L165), [models.py:1066](file:///C:/magnetic/backend/app/models.py#L1066)
    - 무슨 일이 일어나는가: 탐사 구역이 여러 블록으로 분리되면 `display_boundary_polygon`은 `[[[lat, lon], ...], ...]`(다중 링) 형태로 저장된다. `SurveyDesignPanel.jsx:64`는 `boundaryPolygon?.length >= 3`만 검사하고 중첩 배열을 그대로 `FlightPlanRequest.polygon: list[list[float]]`로 전송해 422 오류를 일으킨다(2개 구역일 때는 경계가 있는데도 "(없음)"으로 비활성화됨).
    - 고치는 방법: `Array.isArray(boundaryPolygon[0]?.[0])`로 다중 링을 구분해, 다중 구역이면 구역 선택 드롭다운 또는 가장 넓은 구역 선택을 제공한다.
    - 확신도: 높음 (코드 직접 확인).

---

### 2. 작업 흐름의 걸림돌

14. **P1 · 처리 후 다음 단계인 "9. 그리딩"·"10. 파생 그리드"가 접혀 있고, 베이스 생략 시 진행 표시줄이 2번에 멈춰 있음**
    - 위치: [GriddingSection.jsx:25](file:///C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx#L25), [DerivedGridSection.jsx:17](file:///C:/magnetic/frontend/src/components/workflow/DerivedGridSection.jsx#L17), [WorkflowProgress.jsx:12](file:///C:/magnetic/frontend/src/components/WorkflowProgress.jsx#L12)
    - 무슨 일이 일어나는가: 처음 쓰는 연구자가 1·2·3~5(기본 열림)를 순서대로 마치고 나면, 다음 핵심 단계인 `9. 그리딩`과 `10. 파생 그리드`가 기본 접힘 상태라 아래로 내려 직접 찾아 열어야 한다. 게다가 `베이스 자료 없이 진행`을 선택해 3~5 처리를 완료해도 `WorkflowProgress.jsx:12`가 `base: !!baseSummary`만 검사해 상단 체크리스트는 계속 `2. 베이스 자료 업로드`를 현재 할 일로 표시한다.
    - 고치는 방법: `WorkflowProgress`에 `assumeConstant`를 넘겨 `base` 완료 조건을 `!!baseSummary || assumeConstant`로 고치고, `processSummary`가 생성되면 `9. 그리딩` `<details>`를 자동으로 연다.
    - 확신도: 높음 (코드 직접 확인).

15. **P1 · 오래 걸리는 보고서(Word/HTML/PDF)·프로젝트 저장에서 하단 진행 표시줄과 취소 버튼이 뜨지 않음**
    - 위치: [api.js:341,568,579](file:///C:/magnetic/frontend/src/api.js#L341), [project_report.py:137](file:///C:/magnetic/backend/app/project_report.py#L137), [JobProgress.jsx:18](file:///C:/magnetic/frontend/src/components/JobProgress.jsx#L18)
    - 무슨 일이 일어나는가: 그림 포함 보고서(Word/HTML/PDF)는 백엔드에서 지도 6장을 새로 그려 수십 초 걸리고 `@_as_job("보고서 만들기")`로 진행률까지 보고한다. 하지만 `api.js:341` `requestBlob()`이 `options.method && options.method !== "GET"`일 때만 `setBusy(+1)`을 호출하기 때문에, `GET` 방식인 보고서 생성과 `프로젝트 저장` 중에는 하단 `JobProgress` 막대와 취소 버튼이 아예 나타나지 않고 상단 버튼 텍스트(`생성 중...`/`저장 중...`)만 바뀐 채 대기하게 된다.
    - 고치는 방법: `requestBlob()`에 `track = true` 옵션을 두고 `exportReportDocument`, `saveProject` 등 오래 걸리는 GET 다운로드에서도 `setBusy(+1)`이 호출되게 한다.
    - 확신도: 높음 (코드 직접 확인).

16. **P1 · 되돌릴 수 없는 초기화·자동저장 삭제가 확인 없이 한 번의 클릭으로 즉시 실행됨**
    - 위치: [LineEditor.jsx:301,370](file:///C:/magnetic/frontend/src/components/LineEditor.jsx#L301), [AutosaveBanner.jsx:108](file:///C:/magnetic/frontend/src/components/AutosaveBanner.jsx#L108), [AnomalyCandidatePanel.jsx:177](file:///C:/magnetic/frontend/src/components/AnomalyCandidatePanel.jsx#L177)
    - 무슨 일이 일어나는가: 여러 측선·영역을 수동 편집한 뒤 `수동 편집 모두 되돌리기`를 실수로 누르거나, `AutosaveBanner`의 `삭제` 버튼, 스무딩·구조물 모델 차감의 `전체 되돌리기`를 누르면 확인 절차 없이 즉시 모든 편집이나 자동저장 파일이 영구 삭제된다.
    - 고치는 방법: 네 버튼의 클릭 핸들러 앞에 `window.confirm(...)` 확인 한 줄씩 추가한다.
    - 확신도: 높음 (코드 직접 확인).

17. **P1 · 표적탐지 내보내기 실패 시 이유가 안 보이고, 드론 자료보다 DEM을 먼저 올리면 404 오류가 남**
    - 위치: [TargetDetectionPanel.jsx:91,97](file:///C:/magnetic/frontend/src/components/TargetDetectionPanel.jsx#L91-L97), [InversionPanel.jsx:121-130](file:///C:/magnetic/frontend/src/components/InversionPanel.jsx#L121-L130), [useInversion.js:55](file:///C:/magnetic/frontend/src/hooks/useInversion.js#L55)
    - 무슨 일이 일어나는가: (a) `TargetDetectionPanel`의 CSV/Shapefile 내보내기 버튼은 `.catch`가 없어 실패해도 화면에 오류가 표시되지 않는다. (b) `InversionPanel`의 DEM 파일 `<input>`은 `ready` 체크로 막혀 있지 않고 `handleUploadDem`이 `ensureProject()` 없이 `projectId`를 바로 써서, 드론 자료보다 DEM을 먼저 선택하면 `/api/projects/null/upload/dem`으로 요청되어 알 수 없는 오류가 난다.
    - 고치는 방법: 표적탐지 내보내기에 `.catch(handleError)`를 연결하고, `handleUploadDem`에서 `const id = await ensureProject()`를 호출한다.
    - 확신도: 높음 (코드 직접 확인).

18. **P2 · 구조물 제거·스무딩 적용 후 보고 있던 파생 그리드(RTP/AS 등)가 원본 그리드로 강제 전환됨**
    - 위치: [useProcessingEdits.js:230-241](file:///C:/magnetic/frontend/src/hooks/useProcessingEdits.js#L230-L241)
    - 무슨 일이 일어나는가: 연구자가 `AS`나 `RTP` 화면을 보면서 지상구조물을 하나씩 제거(모델 차감·스무딩)하면 `_afterSmoothingApplied`가 `handleGrid()`만 호출해 `activeTransform`을 `"none"`으로 되돌린다. 매번 10번 패널로 돌아가 같은 파생 그리드를 다시 눌러야 효과를 확인할 수 있다.
    - 고치는 방법: `_afterSmoothingApplied`에서 `handleGrid()` 대신 `refreshCurrentOverlay()`를 호출한다.
    - 확신도: 높음 (코드 직접 확인).

---

### 3. 문구

19. **P1 · 같은 지구물리 용어를 화면 곳곳에서 다른 이름으로 부르고 영어·내부 용어가 뒤섞임**
    - 위치: [InversionPanel.jsx:88,163,240](file:///C:/magnetic/frontend/src/components/InversionPanel.jsx#L88), [ProspectivityPanel.jsx:36-40](file:///C:/magnetic/frontend/src/components/ProspectivityPanel.jsx#L36-L40), [DerivedGridSection.jsx:24-25,36](file:///C:/magnetic/frontend/src/components/workflow/DerivedGridSection.jsx#L24-L36), [ContactPanel.jsx:28](file:///C:/magnetic/frontend/src/components/ContactPanel.jsx#L28), [AnomalyCandidatePanel.jsx:38-41](file:///C:/magnetic/frontend/src/components/AnomalyCandidatePanel.jsx#L38-L41), [BaseStationSection.jsx:46,347](file:///C:/magnetic/frontend/src/components/workflow/BaseStationSection.jsx#L46), [ProcessingSection.jsx:432](file:///C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx#L432), [InversionVolumeView.jsx:363](file:///C:/magnetic/frontend/src/components/InversionVolumeView.jsx#L363)
    - 무슨 일이 일어나는가: 처음 쓰는 연구자가 서로 다른 기능으로 오해하기 쉬운 불일치가 곳곳에 있다.
      - 자화율: `자화율` / `대자율` / `천부 감수율` → **`자화율 (SI)`** (역산 천부층은 **`천부 자화율`**)로 통일.
      - 자력 이상: `자력 이상` / `자기이상` → **`자력 이상`**으로 통일.
      - RTP: `자극환산` / `극자기화 변환` / `극자기 변환` → **`자극환산 (RTP)`**로 통일.
      - AS · THDR · 상향연속: `AS`·`ASA`·`해석신호`·`Analytic Signal` → **`해석신호 (AS)`**, `THDR`·`THD`·`총수평도함수` → **`총수평미분 (THDR)`**, `상방연속`·`상향연속` → **`상향연속`**으로 통일.
      - 베이스: `베이스(일변화) 자료` / `기준국` → **`베이스(기준국) 자료`**로 통일.
      - 영어/내부 용어 직역: `given information` → **`사전 지질정보`**, `discrepancy principle` → **`목표 잡음수준 자동 맞춤`**, `이상대 블롭 뷰` → **`3차원 이상대 뷰`**, `프로스펙티비티` → **`광물 유망도 분석`**, `정규화 4th/8th difference` → **`4차·8차 차분 잡음 지표`**.
    - 고치는 방법: 해당 컴포넌트의 라벨·선택지 문구를 위 제안 문구로 통일한다.
    - 확신도: 높음 (코드 직접 확인).

20. **P2 · 실제 화면 번호·위치·스타일과 다른 안내 문구 5곳**
    - 위치: [LineEditor.jsx:13,311-313](file:///C:/magnetic/frontend/src/components/LineEditor.jsx#L13), [DroneUploadSection.jsx:51](file:///C:/magnetic/frontend/src/components/workflow/DroneUploadSection.jsx#L51), [OfflineMapPanel.jsx:56](file:///C:/magnetic/frontend/src/components/OfflineMapPanel.jsx#L56), [NearestIntermagnetComparisonView.jsx:92](file:///C:/magnetic/frontend/src/components/NearestIntermagnetComparisonView.jsx#L92)
    - 무슨 일이 일어나는가: (a) `LineEditor.jsx:13`이 `(2. 자료 처리 → 측선 판별 설정)`이라 안내하지만 2번은 베이스 업로드이며 실제는 `3~5. 필터 · 측선판별 · 보정`이다(`DroneUploadSection.jsx:51`도 `3번 자료 처리`로 표기). (b) `LineEditor.jsx:311`은 `위 "12. 참조 레이어"`라고 쓰여 있지만 12번은 아래에 있고, 기본 제거 방식이 `구조물 모델 차감`인데 설명(312행)은 `"주변 값으로 보간되어 왜곡이 제거됩니다"`로 고정되어 있다. (c) `OfflineMapPanel.jsx:56`은 `"아래 지도 레이어 목록"`이라 쓰지만 실제 레이어 컨트롤은 지도 **오른쪽 위**에 있다. (d) `NearestIntermagnetComparisonView.jsx:92`는 `"굵은 검은 테두리 그래프"`가 결합 추정 자료라고 안내하지만, 실제 `Panel`(29행)은 모든 그래프 테두리가 동일한 `#e6dac0` 1px이다.
    - 고치는 방법: 각 안내 문구를 실제 번호·위치·현재 `removalMethod`에 맞게 고치고, 결합 추정 `Panel`에 실제 `border: "2px solid #2c2418"`을 주거나 문구를 `"가장 아래 어두운 갈색 그래프"`로 고친다.
    - 확신도: 높음 (코드 직접 확인).

---

### 4. 화면 구성

21. **P1 · 오른쪽 패널의 번호가 중복·역전되어 있고 15개 이상 패널이 펼쳐져 범례·측정이 맨 아래에 묻힘**
    - 위치: [EditingPanels.jsx](file:///C:/magnetic/frontend/src/components/layout/EditingPanels.jsx), [AnalysisPanels.jsx](file:///C:/magnetic/frontend/src/components/layout/AnalysisPanels.jsx), [MapReadout.jsx](file:///C:/magnetic/frontend/src/components/layout/MapReadout.jsx), [SensorHeightPanel.jsx:78](file:///C:/magnetic/frontend/src/components/SensorHeightPanel.jsx#L78), [BlockLevelingPanel.jsx:88](file:///C:/magnetic/frontend/src/components/BlockLevelingPanel.jsx#L88)
    - 무슨 일이 일어나는가: 오른쪽 280px 패널의 순서와 번호가 `5-0`(센서 고도) → `5-1`(고도 정규화) → `7` → `5-0`(블록 맞춤, 중복) → 무번호(재비행) → `7-1` → `7-2` → `12` → `13~14` → `14-3`~`14-7` → `0`(탐사 설계) → `15`(가이드라인) → 표적탐지 → `14-1`(QC 인증서) → `15`(AI 챗봇, 중복) → `16` → `17` → `범례` 순으로 뒤섞여 있다. 게다가 대부분이 접히지 않은 채 펼쳐져 있어 지도를 보며 가장 자주 쓰는 **범례(컬러맵·수동 범위·최댓값 이동·포인트 값)**와 **거리/면적 측정**에 닿으려면 수천 픽셀을 내려야 한다.
    - 고치는 방법: `MapReadout`(범례 + 측정)을 오른쪽 패널 최상단(또는 지도 위 접이식 카드)으로 옮기고, `7-1`·`7-2`·`12`·`14-3`~`14-7`·`14-1`·`15`·`16`을 기본 접힘 `<details>`로 감싸며 중복/역전된 번호를 정리(또는 `편집 / 해석 / 도구` 3탭으로 분리)한다.
    - 확신도: 높음 (코드 직접 확인).

22. **P2 · "3~5. 필터 · 측선판별 · 보정"에 고급 설정이 전부 펼쳐져 실행 버튼이 멀고, 등록된 노치필터가 안 보임**
    - 위치: [ProcessingSection.jsx:31-370](file:///C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx#L31-L370), [GuidelinePanel.jsx:163](file:///C:/magnetic/frontend/src/components/GuidelinePanel.jsx#L163)
    - 무슨 일이 일어나는가: 왼쪽 320px 패널에서 `3~5. 필터 · 측선판별 · 보정` 안에 필터·GPS 지연·스파이크·IMU 흔들림·측선 판별·좌표계·베이스 시간 오프셋·헤딩·통계적 레벨링·타이라인 입력칸 20여 개가 한꺼번에 펼쳐져 있어, 처음 쓰는 연구자가 `자료 처리 실행` 버튼까지 한참 내려야 한다. 반대로 15번 가이드라인 패널에서 추가한 `노치필터 주파수`는 이 섹션에 전혀 표시되지 않아 처리 시 노치필터가 적용되는지 알 수 없다.
    - 고치는 방법: 기본값으로 대부분 충분한 세부 옵션(GPS 지연, 스파이크·IMU 세부, 수동 EPSG, 베이스 시간 오프셋, 헤딩·타이라인 세부)을 `세부 보정 설정` `<details>`로 접고, `notch_filter.frequencies_hz`가 비어 있지 않으면 실행 버튼 위에 현재 적용 예정 주파수 목록을 보여준다.
    - 확신도: 높음 (코드 직접 확인).

23. **P2 · 참조 레이어 순서 버튼(`▲`/`▼`)이 화살표 방향과 반대로 움직임**
    - 위치: [LayerManager.jsx:56,198-218](file:///C:/magnetic/frontend/src/components/LayerManager.jsx#L198-L218), [referenceLayers.js:93-100](file:///C:/magnetic/frontend/src/lib/referenceLayers.js#L93-L100)
    - 무슨 일이 일어나는가: `LayerManager`는 배열을 인덱스 0부터 아래로 나열하면서 "목록 아래쪽이 위 레이어"라고 안내하고, `▲`(`title="위로"`)를 누르면 `moveLayer(..., "up")`이 항목을 `idx + 1`(목록 아래쪽)로 이동시킨다. 화면에서 `▲`를 누르면 행이 아래로 내려가고 `▼`를 누르면 위로 올라가 직관과 반대다.
    - 고치는 방법: 화면 목록을 역순(위쪽 = 지도에서 위 레이어)으로 렌더링하고 `▲`가 목록과 지도 Z-순서 모두에서 위로 올리도록 맞춘다.
    - 확신도: 높음 (코드 직접 확인).

---

### 5. 접근성 · 성능

24. **P2 · 파워스펙트럼 그래프가 오른쪽 패널 폭(280px)을 넘쳐 잘리고, 시계열 SVG 뷰가 대용량 자료에서 매 프레임 전체 경로를 재계산함**
    - 위치: [GuidelinePanel.jsx:132](file:///C:/magnetic/frontend/src/components/GuidelinePanel.jsx#L132), [App.jsx:311](file:///C:/magnetic/frontend/src/App.jsx#L311), [LineProfileView.jsx:37-43,157-164](file:///C:/magnetic/frontend/src/components/LineProfileView.jsx#L37-L43), [BaseStationView.jsx:31-34](file:///C:/magnetic/frontend/src/components/BaseStationView.jsx#L31-L34)
    - 무슨 일이 일어나는가: (a) 오른쪽 사이드바 폭이 `280px`(패딩 제외 약 230px)인데 `GuidelinePanel.jsx:132` Plotly 차트가 `width: 280` 고정이라 오른쪽 축/그래프가 잘린다. (b) `LineProfileView`는 드래그 선택 중 마우스를 움직일 때마다 `pathD`/`rawPathD`와 모든 제외/스무딩 `<circle>`을 `useMemo` 없이 매 프레임 재계산하고, `BaseStationView`는 1초 간격 다일 베이스 로그(수십만 점)를 다운샘플링 없이 단일 SVG `<path>` 문자열로 그려 브라우저가 버벅이거나 멈출 수 있다.
    - 고치는 방법: `GuidelinePanel` 차트를 `autosize: true` + `style={{ width: "100%", height: 180 }}`으로 바꾸고, `LineProfileView`의 경로 문자열을 `useMemo`로 감싸며, `BaseStationView`에 화면 폭(900px) 기준 버킷 min/max 다운샘플링을 적용한다.
    - 확신도: 높음 (`GuidelinePanel` 폭 초과·`LineProfileView` 비메모이제이션은 코드 직접 확인; 대용량 베이스 로그에서의 실제 체감 지연 정도는 코드 구조 기반 추정).

---

### 가장 먼저 고칠 5건
1. **범례 단위·소수점·포인트 제목 하드코딩 수정 (#1)** — 파생그리드·역산 단면·자력 이상의 수치 해석을 직접 틀리게 만듦.
2. **베이스·INTERMAGNET 적용 시 `assume_constant` 자동 해제 (#2)** — 베이스를 올리고도 일변화 보정이 조용히 빠지는 사고 방지.
3. **역산 수평 단면 상태에서 신뢰도·내보내기·경계 편집 422 차단 (#3)** — 역산 단면 확인 후 저장/경계 수정 흐름이 바로 깨짐.
4. **프로젝트 불러오기 시 DEM·스무딩·이전 해석 레이어 동기화 (#5, #9)** — 저장/복원 후 숨은 DEM이 AGL을 무시하거나 남의 프로젝트 레이어가 겹침.
5. **오른쪽 패널 범례 최상단 이동 + 미접힘 패널 접기·번호 정리 (#21)** — 가장 자주 쓰는 범례·측정 도구가 수천 픽셀 아래 묻혀 작업 흐름을 매번 끊음.
