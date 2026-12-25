현재 HEAD `4c91671`(2026-12-02)과 11월 2일 이후 변경 이력을 기준으로 검토했습니다. **파일은 수정하지 않았습니다.** 테스트 실행과 PDF·PPTX 재생성은 하지 않았으며, 아래 시험 수치는 저장된 결과와 시험 코드의 기대값을 대조한 것입니다.

P0는 발견하지 못했습니다. P1은 처리·해석·사용 판단에 영향을 주는 문제, P2는 문서 구조·재현성·정보 갱신 문제로 구분했습니다.

**[기술 매뉴얼](C:/magnetic/docs/TECHNICAL_MANUAL.md) — 12건**

1. **P1 · M1. 일변화 기준값이 상쇄되는 조건을 잘못 일반화**
   
   **위치:** 3.7절 349–361행, C.9의 2511행.  
   **문제:** “날짜별·비행별·전체 평균 중 무엇을 잡든 두 점의 차이는 같다”는 설명은 두 점에 **같은 R**을 쓸 때만 성립합니다. 날짜마다 R을 바꾸면 차이에 `R₂−R₁`이 남습니다. 현재 구현은 전체 입력 시간창에서 하나의 기준값을 구합니다. 별도 처리한 블록을 합칠 때 특히 중요한 차이입니다.  
   **수정:** 공통 기준값을 쓰는 경우와 비행별로 따로 처리하는 경우를 나누고, 후자는 기준 레벨 확인·블록 레벨 맞춤이 필요하다고 설명하십시오.  
   **근거:** [magcore/diurnal.py:80](C:/magnetic/magcore/diurnal.py:80), [backend/app/store.py:823](C:/magnetic/backend/app/store.py:823). **확신도: 코드로 확인.**

2. **P1 · M2. `tmi`를 원시값 또는 일변화까지만 보정한 값으로 오해하게 함**
   
   **위치:** 1.1절 47행, 부록 D의 2690–2691행.  
   **문제:** 실제 `tmi`에는 필터·일변화뿐 아니라 적용한 헤딩·교차점·통계 레벨링도 반영됩니다. 따라서 화면이나 내보내기의 TMI를 원시 총자기장으로 사용하면 처리 전후 비교가 잘못됩니다.  
   **수정:** `mag_raw`, 필터 결과, 보정된 `tmi`, `anomaly`를 한 표에서 구분하고, `anomaly = 보정된 tmi − IGRF`라고 명시하십시오.  
   **근거:** [backend/app/store.py:877](C:/magnetic/backend/app/store.py:877), [backend/app/store.py:980](C:/magnetic/backend/app/store.py:980), [backend/app/store.py:1713](C:/magnetic/backend/app/store.py:1713). **확신도: 코드로 확인.**

3. **P1 · M3. 기본값 요약표와 격자 외삽 설명이 실제 설정과 다름**
   
   **위치:** 7장 1732·1739행, 3.11절 845–848행.  
   **문제:** 요약표의 최소 측선 길이 **150 m**, 선회 완충 **15 m**는 현재 **20 m·5 m**와 다릅니다. `line_params.trend_window`도 해당 설정명이 아닙니다. 자동 마스킹은 국소 간격의 **60%가 아니라 1.2배와 최소 2셀 조건**을 사용합니다. 또한 “볼록껍질 밖으로 채우지 않는다”와 달리 실제로는 여유 폭을 둔 볼록껍질을 사용하며, 거리 한계를 직접 지정하면 이 자동 제한이 적용되지 않습니다.  
   **수정:** 요약표를 실제 필드명으로 고치고, 자동 거리·공백 제한·외곽 여유 폭·사용자 지정 거리의 차이를 3.11절에 함께 설명하십시오.  
   **근거:** [backend/app/models.py:8](C:/magnetic/backend/app/models.py:8), [magcore/gridding.py:364](C:/magnetic/magcore/gridding.py:364). **확신도: 코드로 확인.**

4. **P1 · M4. 3차원 역산의 고도 가정이 서로 모순되고, 센서 고도 보정 순서가 빠짐**
   
   **위치:** 3.13절 899–900행, 3.13.1절 983–984행, 8장 1785행, 10장 권장 순서.  
   **문제:** 앞에서는 3D 역산도 수평면을 가정한다고 하고, 뒤에서는 관측점별 고도를 쓴다고 합니다. 현재 구현은 후자입니다. 고도 정규화가 적용되면 관측 높이를 `z_ref`로 바꿉니다. 중요한 **센서 GPS 고도 보정**은 5.5A에 있지만 전체 흐름과 권장 순서에는 없습니다.  
   **수정:** FFT·오일러와 3D 역산의 가정을 분리하십시오. 권장 순서에 “센서 고도 보정 → 필요시 자기장 고도 정규화 → 격자·해석”을 넣고, 센서 고도 보정을 바꾸면 기존 정규화가 해제된다는 점을 바로 붙이십시오.  
   **근거:** [backend/app/project_inversion.py:275](C:/magnetic/backend/app/project_inversion.py:275), [backend/app/project_sensor_height.py:224](C:/magnetic/backend/app/project_sensor_height.py:224). **확신도: 코드로 확인.**

5. **P1 · M5. 변환의 좌표·정의·추세 제거 설명을 통일해야 함**
   
   **위치:** 4장 991행, 4.2절 1054행, 5.6절 1635–1637행.  
   **문제:** 내부 FFT 규약은 `x=북거`지만 사용자 요청의 `dx`는 **동서 미분**, `dy`는 **남북 미분**입니다. 이 구분이 없습니다. `theta`도 아크탄젠트가 아니라 `acos(THDR/AS)`입니다. 표시용 추세 제거를 단순 최소제곱이라고 설명한 부분은 현재 강건 맞춤 구현 및 4.0절과 충돌합니다.  
   **수정:** 4장 앞에 사용자 변환명·방향·식·단위를 표로 두고 내부 배열 규약은 별도 주석으로 분리하십시오. 추세 제거 설명은 현재 강건 맞춤으로 통일하십시오.  
   **근거:** [backend/app/project_grids.py:782](C:/magnetic/backend/app/project_grids.py:782), [magcore/transforms.py:422](C:/magnetic/magcore/transforms.py:422), [backend/app/project_grids.py:799](C:/magnetic/backend/app/project_grids.py:799). **확신도: 코드로 확인.**

6. **P1 · M6. 자동 저장·복구에 관한 옛 설명이 함께 남아 있음**
   
   **위치:** 7장 1755행, 8장 1774행, 9장 1804·1809행, 9.6절.  
   **문제:** “2분 간격”, “메모리에만 유지”, “복구는 자동이 아니다”가 현재 9.6절과 맞지 않습니다. 저장 간격은 저장 비용의 30배를 15–120초로 제한하며, 프로젝트 주소로 열면 메모리 또는 자동 저장본에서 복구합니다.  
   **수정:** 9·9.3·9.6을 하나의 저장·복구 절로 합치고, 주소가 있는 재접속과 빈 화면의 복구 목록을 구분하십시오. 최소 간격이 15초여도 **편집 정지 8초 조건 때문에 손실 상한이 항상 15초인 것은 아니라는 점**도 명시해야 합니다.  
   **근거:** [backend/app/autosave.py:173](C:/magnetic/backend/app/autosave.py:173), [backend/app/autosave.py:293](C:/magnetic/backend/app/autosave.py:293), [backend/app/main.py:1005](C:/magnetic/backend/app/main.py:1005). **확신도: 코드로 확인.**

7. **P1 · M7. 편집 뒤 기존 해석 결과를 다시 계산해야 한다는 주의가 변경 이력에 묻힘**
   
   **위치:** 5.5절 1302·1309행, 9.12절 2139행, 10장 권장 순서.  
   **문제:** “모든 파생 결과가 같은 편집을 물려받는다”는 설명만 읽으면 역산·오일러 결과도 자동 갱신되는 것으로 이해하기 쉽습니다. 실제로 격자 캐시는 비우지만 기존 해석 결과는 남기고 낡은 결과로 표시합니다.  
   **수정:** 측점 편집·레벨링·고도 보정 절마다 “격자 재생성 / 해석 재실행 필요”를 구분하고, 내보내기 직전에 낡은 결과 표시를 확인하는 단계를 넣으십시오.  
   **근거:** [backend/app/store.py:302](C:/magnetic/backend/app/store.py:302), [backend/app/store.py:354](C:/magnetic/backend/app/store.py:354), [backend/app/project_report.py:107](C:/magnetic/backend/app/project_report.py:107). **확신도: 코드로 확인.**

8. **P1 · M8. 내장 헤딩효과 캘리브레이션의 실제 처리 설명이 빠짐**
   
   **위치:** 2장 흐름도, 3.1·3.9.1절, 10장 2194행.  
   **문제:** 메뉴는 나오지만 연결된 절은 사전 `MagComp`와 왕복 측선 오프셋 설명입니다. 실제 내장 기능인 Compass 기반 자세 보정, 업로드 파일 우선·선회 자료 대체, 교차검증 실패 시 미적용을 설명하지 못합니다.  
   **수정:** IGRF 설명 앞에 별도 절을 두고 필수 입력·두 자료원·기본 꺼짐·품질 기준 3 nT·실패 시 동작을 설명하십시오. 전체 흐름에도 실제 위치인 **일변화 뒤, IGRF 앞**에 넣어야 합니다.  
   **근거:** [backend/app/store.py:847](C:/magnetic/backend/app/store.py:847), [backend/app/store.py:1075](C:/magnetic/backend/app/store.py:1075), [backend/app/store.py:1143](C:/magnetic/backend/app/store.py:1143), [frontend/src/appDefaults.js:170](C:/magnetic/frontend/src/appDefaults.js:170). **확신도: 코드로 확인.**

9. **P1 · M9. 권장 작업 순서가 최신 기준국 선택 지침과 충돌**
   
   **위치:** 3.7.0절 481·517행, 10장 2218행.  
   **문제:** 상세 절에서는 국내 탐사에 청양 단독 자료를 우선 안내하지만, 실제 사용자가 따라갈 권장 순서는 여전히 기준국이 없으면 주변 관측소 합성으로 보냅니다.  
   **수정:** 3.7절 첫머리와 권장 순서에 “현장 기준국 → 국내 청양 파일/비행일 다운로드 → 조건에 따라 주변 관측소 합성”의 선택도를 두십시오. 청양 다운로드는 미게시 날짜를 이웃 날짜로 채우지 않는다는 차이도 함께 보여야 합니다.  
   **근거:** [frontend/src/components/workflow/BaseStationSection.jsx:79](C:/magnetic/frontend/src/components/workflow/BaseStationSection.jsx:79), [frontend/src/components/workflow/BaseStationSection.jsx:128](C:/magnetic/frontend/src/components/workflow/BaseStationSection.jsx:128). **확신도: 코드로 확인.**

10. **P1 · M10. PDF 생성기가 표 안의 수식을 열 구분자로 해석**
    
    **위치:** 매뉴얼 59행의 `|k|`, 432행의 `\|F − F(XYZ)\|`.  
    **문제:** 생성기가 모든 `|`에서 행을 나눕니다. 따라서 59행은 3열이 5열로 분리되고 뒤쪽 내용이 잘립니다. 432행은 헤더 자체가 5열이 되어 데이터와 어긋납니다. 단순 미관 문제가 아니라 수식·측정량의 의미가 손상됩니다.  
    **수정:** 표 파서가 이스케이프와 인라인 코드를 처리하도록 하거나, 해당 수식을 표 밖에 두십시오. 재생성 후 두 표의 수식과 열 대응을 확인해야 합니다.  
    **근거:** [docs/build_manual.py:201](C:/magnetic/docs/build_manual.py:201), [docs/build_manual.py:214](C:/magnetic/docs/build_manual.py:214). **확신도: 코드로 확인.**

11. **P2 · M11. 실측값에 판본·설정이 부족해 서로 다른 결과가 현재값처럼 보임**
    
    **위치:** 개정일 20행, 안동 실측 256·1189행, 9.9절 2069행.  
    **문제:** 개정일은 9월 29일인데 12월 기능까지 포함합니다. 안동은 41측선·세 측선 묶음 32개라는 수치와 이후 37측선이 함께 나오며, 현재 회귀시험은 37측선·묶음 34개를 고정합니다. 거칠기 2.61 nT도 이후 위치 기반 레벨링 시험에서는 2.7751 nT입니다. 역사적 실측값을 오류라고 단정할 수는 없지만 현재 결과와 구별하기 어렵습니다.  
    **수정:** 실측 상자에 자료 범위·커밋·일변화 방식·격자 설정을 붙이고 “당시 결과”와 “현재 회귀 기준”을 분리하십시오. 설정이 다른 수치를 일괄 치환하면 안 됩니다.  
    **근거:** [backend/tests/test_regression_andong.py:84](C:/magnetic/backend/tests/test_regression_andong.py:84), [backend/tests/test_regression_andong.py:106](C:/magnetic/backend/tests/test_regression_andong.py:106), [backend/tests/test_regression_andong.py:136](C:/magnetic/backend/tests/test_regression_andong.py:136). **확신도: 코드로 확인.**

12. **P2 · M12. 운용·알고리듬·변경 이력이 섞여 읽기 경로가 끊김**
    
    **위치:** 읽는 법 12행, 3.7절, 5.5절, 9장 전체, 부록 A.  
    **문제:** 메뉴 대응은 10장인데 9장으로 안내합니다. “작업 상태의 보존” 아래 지질 통계·센서 로더·탐사 설계·신뢰도·내보내기까지 들어 있습니다. 3.7은 약 280행, 5.5는 약 220행이며 사용 절차와 실험 설명이 연속됩니다. “레벨링—세 가지” 아래 실제로는 다섯 하위 절이 있습니다.  
    **수정:** 10장 메뉴표·권장 순서를 2장 뒤로 옮기고, 9.7은 자료 적재, 9.8은 탐사 전 설계, 9.9는 QC, 9.2는 해석으로 옮기십시오. 9.10–9.11은 산출·납품 장으로, 9.12는 변경 이력으로 분리하되 사용상 주의는 해당 절에도 반영해야 합니다. 부록 A에는 분할된 백엔드 `project_*` 모듈의 책임도 추가하십시오.  
    **근거:** [backend/app/store.py:107](C:/magnetic/backend/app/store.py:107). **확신도: 추정 — 구조와 독자 동선에 근거.**

**[README](C:/magnetic/README.md) — 9건**

1. **P1 · R1. Markdown과 PDF가 “같은 내용”이라는 안내에 판본 문제가 있음**
   
   **위치:** `README.md:7`.  
   **문제:** Git 기준 매뉴얼 Markdown의 마지막 변경은 `4c91671`·2026-12-02지만, 연결된 PDF는 `3d92207`·2026-09-29에서 멈춰 있습니다. 현재판과 같은 내용이라고 안내하기 어렵습니다.  
   **수정:** PDF를 갱신할 때까지 판본 날짜를 명시하고, 이후 문서 배포 시 Markdown과 PDF의 기준 커밋을 함께 기록하십시오.  
   **근거:** 두 파일의 Git 이력, [docs/build_manual.py:58](C:/magnetic/docs/build_manual.py:58). **확신도: 코드로 확인 — Git 판본 기준이며 PDF 본문은 별도 추출하지 않음.**

2. **P1 · R2. 기준국이 없으면 자동 수집되는 것처럼 설명**
   
   **위치:** `README.md:83`.  
   **문제:** 처리 버튼이 알아서 자료를 받는 동작은 아닙니다. 기준국이 없고 일정장 가정도 선택하지 않으면 오류를 냅니다. 최신 청양 폴더·비행일 다운로드 경로도 빠져 있습니다.  
   **수정:** 사용자가 기준국 자료를 선택·수집·적용해야 한다고 쓰고, 국내 탐사의 청양 경로를 먼저 소개하십시오.  
   **근거:** [backend/app/store.py:602](C:/magnetic/backend/app/store.py:602), [frontend/src/components/workflow/BaseStationSection.jsx:79](C:/magnetic/frontend/src/components/workflow/BaseStationSection.jsx:79). **확신도: 코드로 확인.**

3. **P1 · R3. 자동 저장 간격과 재접속 동작이 낡음**
   
   **위치:** `README.md:135`.  
   **문제:** 고정 2분이 아니라 비용에 따른 15–120초 간격이며, 프로젝트 주소로 다시 여는 기능이 누락되어 있습니다.  
   **수정:** 저장 간격·편집 정지 조건·주소 복구를 한 문단으로 갱신하고, 자동 저장은 최근 작업의 안전망이며 별도 보관 저장을 대신하지 않는다고 안내하십시오.  
   **근거:** [backend/app/autosave.py:173](C:/magnetic/backend/app/autosave.py:173), [backend/app/main.py:1005](C:/magnetic/backend/app/main.py:1005). **확신도: 코드로 확인.**

4. **P1 · R4. 자기장 고도 정규화만 소개하고 센서 GPS 고도 보정을 누락**
   
   **위치:** `README.md:101`, `README.md:124`.  
   **문제:** 새 기능은 정규화와 다른 문제를 해결합니다. 고도 자체가 틀리면 정규화와 역산 모두 잘못된 높이를 사용할 수 있는데, README에서는 구분할 수 없습니다.  
   **수정:** 고도 정규화 앞에 “이착륙 지상 검사로 센서 GPS 고도 보정”을 추가하고, 고도 보정과 자기장 값 환산의 차이를 한 문장씩 설명하십시오.  
   **근거:** [frontend/src/components/SensorHeightPanel.jsx:81](C:/magnetic/frontend/src/components/SensorHeightPanel.jsx:81), [backend/app/project_sensor_height.py:224](C:/magnetic/backend/app/project_sensor_height.py:224). **확신도: 코드로 확인.**

5. **P2 · R5. 납품 형식 목록이 최신 기능을 누락**
   
   **위치:** `README.md:134`.  
   **문제:** Geosoft XYZ, GeoPackage, 출력 좌표계 선택, 그림 포함 Word·HTML·PDF가 빠지고 보고서는 Markdown만 적혀 있습니다.  
   **수정:** “자료 교환 형식”과 “보고서” 두 줄로 나누십시오. PDF는 요약·그림 모음이고 보정 내역 전문은 Word·HTML에 들어간다는 차이도 적어야 합니다.  
   **근거:** [backend/app/main.py:599](C:/magnetic/backend/app/main.py:599), [frontend/src/components/ExportOptions.jsx:57](C:/magnetic/frontend/src/components/ExportOptions.jsx:57), [magcore/report_document.py:331](C:/magnetic/magcore/report_document.py:331). **확신도: 코드로 확인.**

6. **P2 · R6. 탐사 전에도 사용할 수 있다는 중요한 사용 범위가 빠짐**
   
   **위치:** `README.md:76` 이하 기능 목록.  
   **문제:** 설명이 자료 업로드부터 시작해, 자료 없이 사용하는 탐사 설계 도우미를 발견하기 어렵습니다.  
   **수정:** 첫 항목으로 “0. 탐사 설계”를 두고 권장 측선 간격·탐지 가능성·타이라인/재비행 포함 KML을 소개하십시오. KML은 지형 추종·장애물 회피까지 완성한 비행 명령이 아니라는 범위도 짧게 적으십시오.  
   **근거:** [frontend/src/components/layout/AnalysisPanels.jsx:230](C:/magnetic/frontend/src/components/layout/AnalysisPanels.jsx:230), [magcore/survey_design.py:53](C:/magnetic/magcore/survey_design.py:53). **확신도: 코드로 확인.**

7. **P2 · R7. 모듈 수 68개가 현재 저장소와 다름**
   
   **위치:** `README.md:16`.  
   **문제:** 추적 중인 `magcore/*.py`를 `__init__.py` 제외로 세면 **72개**입니다. “처리 모듈”에 운용·보고 모듈을 포함하는지도 불분명합니다.  
   **수정:** 수치를 유지하려면 집계 범위와 기준 커밋을 붙이십시오. 빠른 소개에는 수를 빼고 공용 라이브러리의 역할을 설명하는 편이 유지하기 쉽습니다.  
   **근거:** 추적 파일 목록 및 [magcore/__init__.py:1](C:/magnetic/magcore/__init__.py:1). **확신도: 코드로 확인.**

8. **P2 · R8. 처음 실행하는 개발자에게 필요한 환경과 실행기의 동작이 부족**
   
   **위치:** `README.md:42`, `README.md:56`.  
   **문제:** 실행기는 기존 Python·npm을 요구하고, `run.bat`은 특정 브랜치로 전환한 뒤 갱신합니다. 시험 명령의 일반 `python`도 실행기가 만든 가상환경을 보장하지 않습니다.  
   **수정:** 사전 요구사항과 지정 브랜치를 명시하고, 시험 명령은 저장소 루트에서 `backend\venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt` 후, `backend`에서 `venv\Scripts\python.exe -m pytest tests -q`로 안내하십시오.  
   **근거:** [run.bat:4](C:/magnetic/run.bat:4), [_launch.bat:20](C:/magnetic/_launch.bat:20), [_launch.bat:69](C:/magnetic/_launch.bat:69), [_launch.bat:108](C:/magnetic/_launch.bat:108). **확신도: 코드로 확인.**

9. **P1 · R9. 오프라인 범위와 AI 기능의 외부 전송 조건을 함께 안내할 필요**
   
   **위치:** `README.md:118`, `README.md:132`.  
   **문제:** 배경지도 목록과 오프라인 기능만 보면 모두 미리 받을 수 있는 것으로 읽힙니다. 실제 대상은 Esri·KIGAM입니다. AI 도우미에는 별도 API 키·인터넷이 필요하며, 질문과 조회된 프로젝트 정보가 외부 API로 전달됩니다.  
   **수정:** 실행 설명 아래에 기능별 연결 조건을 짧게 추가하십시오. 특히 AI의 “읽기 전용”과 “외부로 전송하지 않음”을 혼동하지 않도록 전송 범위를 명시해야 합니다.  
   **근거:** [frontend/src/components/OfflineMapPanel.jsx:66](C:/magnetic/frontend/src/components/OfflineMapPanel.jsx:66), [backend/app/chat.py:214](C:/magnetic/backend/app/chat.py:214), [backend/app/chat.py:264](C:/magnetic/backend/app/chat.py:264). **확신도: 코드로 확인.**

**[세미나 발표자료 원본](C:/magnetic/docs/seminar/build_deck.js) — 12건**

1. **P1 · S1. 구현하지 않은 자동 추정과 다른 QC 판정 규칙을 설명**
   
   **위치:** 15장, `build_deck.js:278`·279·281; 20장 341행.  
   **문제:** GPS 지연을 “속도와 이상의 상관으로 추정”한다고 하지만 구현은 입력받은 상수 지연을 적용합니다. 기준국 시계 오프셋도 사용자 입력입니다. 잡음 측선 표시는 고정 0.1 nT 초과가 아니라 조사 내 RMS 중앙값의 3배를 기준으로 합니다. “하향연속”도 허용 변환 목록에 없습니다.  
   **수정:** 자동 진단·사용자 입력·실제 보정을 구분해 문구를 바꾸고, 0.1 nT는 10 Hz 참고값으로 설명하십시오. 하향연속은 목록에서 빼야 합니다.  
   **근거:** [magcore/gps_lag.py:21](C:/magnetic/magcore/gps_lag.py:21), [frontend/src/components/workflow/ProcessingSection.jsx:241](C:/magnetic/frontend/src/components/workflow/ProcessingSection.jsx:241), [magcore/noise_qc.py:109](C:/magnetic/magcore/noise_qc.py:109), [magcore/noise_qc.py:125](C:/magnetic/magcore/noise_qc.py:125), [backend/app/models.py:356](C:/magnetic/backend/app/models.py:356). **확신도: 코드로 확인.**

2. **P1 · S2. 안동 처리표의 그리딩 설정이 그림 생성 코드와 다름**
   
   **위치:** 27장, `build_deck.js:430`.  
   **문제:** “셀 5 m, 최소곡률, 평면 추세”라고 적혀 있지만 생성 스크립트는 보간법·추세 제거를 지정하지 않습니다. 기본값은 발표자료 작성 당시 커밋에서도 `linear`였습니다.  
   **수정:** 실제 생성 요청의 설정을 표에 반영하십시오. 최소곡률·평면 추세 결과를 의도했다면 같은 조건으로 수치와 그림을 모두 다시 만들어야 합니다.  
   **근거:** [docs/seminar/make_figures_andong.py:128](C:/magnetic/docs/seminar/make_figures_andong.py:128), [backend/app/models.py:384](C:/magnetic/backend/app/models.py:384), 작성 커밋 `adeed90`의 동일 기본값. **확신도: 코드로 확인.**

3. **P1 · S3. 안동 사례의 수치·그림이 이전 처리 결과에 고정**
   
   **위치:** 16·18·26·27·31장, `build_deck.js:12`·292·318·408·423·456.  
   **문제:** 저장된 JSON은 **41측선, 잡음 0.433 nT, 잡음 표시 7측선**이며 분해능 진단 실패도 들어 있습니다. 현재 회귀시험은 이동 구간 제외 이후 **37측선, 0.03649 nT, 1측선**을 고정합니다. 그림 생성기도 기존 캐시가 있으면 처리를 다시 하지 않습니다.  
   **수정:** 기준 커밋과 설정을 정한 뒤 JSON·지도·표·캡션을 함께 갱신하십시오. 현재 회귀시험은 일변화를 끈 조건이므로 그 수치를 기존 가상 기준국 결과에 그대로 대입하면 안 됩니다.  
   **근거:** [docs/seminar/make_figures_andong.py:142](C:/magnetic/docs/seminar/make_figures_andong.py:142), [backend/tests/test_regression_andong.py:14](C:/magnetic/backend/tests/test_regression_andong.py:14), [backend/tests/test_regression_andong.py:86](C:/magnetic/backend/tests/test_regression_andong.py:86), [backend/tests/test_regression_andong.py:129](C:/magnetic/backend/tests/test_regression_andong.py:129). **확신도: 코드로 확인.**

4. **P2 · S4. 프로그램 규모와 검증 범위의 숫자가 낡고 과장됨**
   
   **위치:** 13·23·32장, `build_deck.js:251`·256·372·373·468.  
   **문제:** 62모듈·약 15,500줄·백엔드 시험 파일 90개는 현재 정적 집계인 **72모듈·약 19,420줄·115파일**과 다릅니다. “706개가 모든 알고리듬의 기본값과 수치를 고정”도 검증 범위를 지나치게 넓게 표현합니다. CI에서는 실자료 시험이 빠지고 네트워크 서비스는 모의 처리합니다.  
   **수정:** 숫자를 기준 날짜·집계 범위와 함께 표시하고, 검증을 합성 단위시험·API 통합시험·실자료 회귀·외부 서비스 확인으로 나누십시오. 실제 통과 건수는 최신 시험 보고서에서 가져와야 합니다.  
   **근거:** 추적 소스 정적 집계, [.github/workflows/tests.yml:5](C:/magnetic/.github/workflows/tests.yml:5), [backend/tests/test_regression_andong.py:47](C:/magnetic/backend/tests/test_regression_andong.py:47). **확신도: 코드로 확인.**

5. **P1 · S5. “자료는 PC를 떠나지 않음”과 오프라인 지도 설명이 부정확**
   
   **위치:** 11장 230행, 22장 361행.  
   **문제:** Claude 도우미는 질문·대화 이력과 도구 조회 결과를 외부로 전송합니다. OSM·Google을 포함한 모든 배경지도가 오프라인 대상인 것도 아닙니다.  
   **수정:** 로컬 처리 범위, 선택적 AI 외부 호출, Esri·KIGAM 사전 다운로드를 구분하십시오. 발표에서는 외부 연결이 있는 경로만 화살표로 표시한 작은 구성도가 효과적입니다.  
   **근거:** [backend/app/chat.py:216](C:/magnetic/backend/app/chat.py:216), [backend/app/chat.py:230](C:/magnetic/backend/app/chat.py:230), [backend/app/chat.py:267](C:/magnetic/backend/app/chat.py:267), [frontend/src/components/OfflineMapPanel.jsx:66](C:/magnetic/frontend/src/components/OfflineMapPanel.jsx:66). **확신도: 코드로 확인.**

6. **P1 · S6. 기준국 설명에 청양 단독 사용 경로를 반드시 추가**
   
   **위치:** 17장, `build_deck.js:300`.  
   **문제:** 주변 4관측소 합성만 대표 경로로 소개합니다. 이후 추가된 청양 폴더 입력·비행일 다운로드·F/XYZ 대조·결측 F 보완은 국내 청중에게 더 직접적인 기능입니다.  
   **수정:** 기존 장을 “현장 기준국이 없을 때 무엇을 쓸 것인가”로 바꾸고 선택도와 F/XYZ 비교 그림을 넣으십시오. 합성은 대안으로 설명하고, 원격 관측소로 국소 변동까지 보정되지는 않는다는 한계를 붙이십시오.  
   **근거:** [frontend/src/components/workflow/BaseStationSection.jsx:79](C:/magnetic/frontend/src/components/workflow/BaseStationSection.jsx:79), 매뉴얼 3.7.0절. **확신도: 코드로 확인.**

7. **P1 · S7. 고도 관련 두 보정을 구분하고 성능 수치의 의미를 바로잡아야 함**
   
   **위치:** 18장, `build_deck.js:315`.  
   **문제:** “고도 산포 47.6 nT”는 물리량과 단위가 맞지 않으며, 모델 적합 잔차와 기준 고도에서의 보정 정확도를 구별하지 않습니다. 이후 추가된 센서 GPS 고도 보정도 빠져 있습니다.  
   **수정:** “GPS 높이 오차를 고침(m)”과 “자기장을 기준면으로 환산(nT)”을 두 그림으로 나누십시오. 정규화 성능은 참값이 있는 합성시험의 전후 오차와 실자료 적합 잔차를 별도로 표시해야 합니다.  
   **근거:** [frontend/src/components/SensorHeightPanel.jsx:87](C:/magnetic/frontend/src/components/SensorHeightPanel.jsx:87), [backend/app/project_inversion.py:275](C:/magnetic/backend/app/project_inversion.py:275), 매뉴얼 3.13절·5.5A절. **확신도: 코드로 확인 — 기존 47.6 수치의 산출 근거는 확인되지 않음.**

8. **P1 · S8. 역산 소개에 이후의 핵심 변경과 해석 한계가 빠짐**
   
   **위치:** 21장 348행, 31장 458행.  
   **문제:** Tikhonov·IRLS라는 방법명만으로는 현재 역산을 설명하기 부족합니다. 자화율 범위 제약, 기본 수준 제거, 자료 밖 3셀 여유 띠, 표시 범위 제한, 잔류자화 검사가 추가되었습니다. “역산으로 교차 확인”이라는 말에는 잔차가 작아도 가정이 틀릴 수 있다는 설명이 필요합니다.  
   **수정:** 자료·예측·잔차·자화율 단면을 한 장에 놓고, 배경 제거·센서 고도·잔류자화·자료 범위를 읽는 순서를 제시하십시오. 수치 적합과 지질학적 검증을 구분해야 합니다.  
   **근거:** [magcore/inversion.py:342](C:/magnetic/magcore/inversion.py:342), [backend/app/project_inversion.py:85](C:/magnetic/backend/app/project_inversion.py:85), [backend/app/project_inversion.py:287](C:/magnetic/backend/app/project_inversion.py:287), [backend/app/project_inversion.py:420](C:/magnetic/backend/app/project_inversion.py:420). **확신도: 코드로 확인.**

9. **P2 · S9. 해상도 설명을 탐사 설계와 결과 신뢰도로 연결할 기회를 놓침**
   
   **위치:** 6장 168행, 19장 332행, 23장 371행.  
   **문제:** “간격이 해상도를 제한한다”까지 설명한 뒤 실제 대응으로 이어지지 않습니다. 이후 추가된 설계 도우미와 파생 격자·오일러 신뢰도 전파가 이 논리의 다음 단계입니다.  
   **수정:** 6장 뒤에 “필요 산출물 → 권장 간격 → 타이라인·재비행 KML” 그림을, 사례 뒤에는 자기이상·파생 신뢰도·오일러 해를 같은 범위로 비교하는 그림을 넣으십시오. 신뢰도는 오차 막대나 정답 확률이 아닌 자료 뒷받침 지표라고 명시해야 합니다.  
   **근거:** [magcore/survey_design.py:108](C:/magnetic/magcore/survey_design.py:108), [magcore/uncertainty.py:45](C:/magnetic/magcore/uncertainty.py:45), [backend/app/main.py:707](C:/magnetic/backend/app/main.py:707). **확신도: 코드로 확인.**

10. **P1 · S10. 상용 프로그램과의 차별화 주장은 있으나 비교 근거가 부족**
    
    **위치:** 10장 210–215행, 11장, 32장 469행.  
    **문제:** “기존 흐름은 격자 뒤에서만 처리”, “가상 기준국 단계가 없다”, “현장 사용이 어렵다”는 주장을 제품·버전·모듈·비교 조건 없이 일반화합니다. 차별화의 재료는 있지만, 청중의 질문에 답할 검증 가능한 비교가 부족합니다.  
    **수정:** “국내 드론 자료의 반복 업무를 얼마나 줄이는가”로 설명을 구체화하십시오. 이동 구간 자동 제외와 지도 수정, 청양 F/XYZ 검사, 판단 근거·편집 기록, 신뢰도 표시를 실제 사례로 보여주고, **Geosoft XYZ·GeoPackage로 기존 업무에 연결하는 경로**를 추가하십시오. 이미 구현된 그림 포함 보고서는 현재 기능으로 소개하고 남은 고도화 과제를 구체화해야 합니다.  
    **근거:** [frontend/src/components/ExportOptions.jsx:84](C:/magnetic/frontend/src/components/ExportOptions.jsx:84), [backend/app/project_report.py:135](C:/magnetic/backend/app/project_report.py:135). **확신도: 추정 — 비교 근거의 충분성에 대한 판단이며 경쟁 제품의 기능 부재는 검증하지 않음.**

11. **P2 · S11. 16단계 나열과 기능 소개가 길어 사례로 가는 흐름이 약함**
    
    **위치:** 13–15장, 19·21–24장, 특히 `build_deck.js:262`.  
    **문제:** 발표의 단계 번호는 실제 화면의 처리 5·격자 9·역산 13과 다릅니다. 12–14pt 글로 여러 기능을 나열한 장이 이어지고, 안동 사례 직전에 MineMag로 주제가 바뀝니다. 파생 격자 그림도 20장과 29장에서 반복됩니다.  
    **수정:** 14장은 “입력 → 정리·보정 → 격자 → 해석 → 납품”의 다섯 묶음과 화면 강조 표시로 바꾸십시오. 15·19장은 대표 문제의 전후 그림 중심으로 줄이고, 구조·모듈 수·MineMag 상세는 부록으로 옮기십시오. 안동 조사 개요를 앞당기고 동일 자료를 설명 전반의 예제로 이어 쓰는 구성이 좋습니다.  
    **근거:** [frontend/src/components/layout/AnalysisPanels.jsx:70](C:/magnetic/frontend/src/components/layout/AnalysisPanels.jsx:70), `build_deck.js`의 글자 크기·본문 배치. **확신도: 추정 — 렌더링하지 않은 소스 기반 가독성 판단.**

12. **P1 · S12. “처리 전후” 그림이 실제 원자료 비교가 아님**
    
    **위치:** 16장 296–297행, 26장 405행.  
    **문제:** 프로파일의 회색 선은 `tmi_nt`이고 빨간 선은 `anomaly_nt`입니다. 내보낸 `tmi_nt`는 이미 필터·일변화·레벨링을 거친 값이므로 “처리 전후”가 아닙니다. 측선 그림 역시 이 보정 TMI를 선택하면서 “원시 총자기장”으로 표시합니다.  
    **수정:** 현재 그림을 유지하려면 “보정 TMI와 자기이상 비교”로 고치십시오. 처리 효과를 증명하려면 동일 측점의 원시값·각 단계 결과를 같은 기준선과 축으로 다시 그려야 합니다.  
    **근거:** [docs/seminar/make_figures_andong.py:233](C:/magnetic/docs/seminar/make_figures_andong.py:233), [docs/seminar/make_figures_andong.py:381](C:/magnetic/docs/seminar/make_figures_andong.py:381), [backend/app/store.py:980](C:/magnetic/backend/app/store.py:980), [backend/app/store.py:1714](C:/magnetic/backend/app/store.py:1714). **확신도: 코드로 확인.**

**문서별 가장 먼저 고칠 3건**

| 문서 | 1순위 | 2순위 | 3순위 |
|---|---|---|---|
| 기술 매뉴얼 | **M1** 일변화 기준값 상쇄 조건 | **M4** 고도 가정과 처리 순서 | **M3** 잘못된 기본값·마스킹 설명 |
| README | **R1** PDF 판본 안내 | **R2** 기준국 선택·수집 절차 | **R3** 자동 저장·복구 설명 |
| 발표자료 | **S3** 안동 수치·그림 일괄 갱신 | **S2** 실제 처리 설정 정정 | **S12** 원자료·처리 전후 그림 정정 |