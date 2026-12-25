파일 수정, 서버·테스트 실행 없이 코드로 검토했습니다. **23건**이며, 확신도는 코드 근거의 강도를 뜻합니다.

1. **P1 · 새 드론 자료를 올려도 이전 지도가 남음** · [useSurveyUploads.js:51](/C:/magnetic/frontend/src/hooks/useSurveyUploads.js:51), [store.py:337](/C:/magnetic/backend/app/store.py:337)  
   기존 자료 처리·격자 생성 → 다른 드론 파일 업로드 → 서버는 처리 결과를 초기화하지만 화면은 드론 요약만 바꿉니다. 이전 측점·격자·처리 완료 표시가 새 자료의 결과처럼 남습니다.  
   **작게 수정:** 업로드 성공 시 처리 이후 화면 상태를 비우고 “자료가 교체되었습니다. 다시 처리하세요” 표시. **확신도: 높음 — 양쪽 초기화 경로 확인.**

2. **P1 · 프로젝트를 바꾸면 이전 해석 결과와 실행취소 이력이 섞임** · [App.jsx:92](/C:/magnetic/frontend/src/App.jsx:92), [useProcessingEdits.js:253](/C:/magnetic/frontend/src/hooks/useProcessingEdits.js:253)  
   A에서 해석·평활 작업 → B 프로젝트 불러오기 → 오일러·후보·심도 결과와 평활 이력 등이 초기화되지 않습니다. 특히 A에서 여러 번 평활한 뒤 B에서 실행취소하면, A의 측점 번호로 B에 평활 요청을 보낼 수 있습니다.  
   **작게 수정:** 프로젝트 교체 시 해석 결과·선택 상태·프로파일·평활 이력을 함께 초기화. **확신도: 높음 — 복원 함수와 실행취소 요청 확인.**

3. **P1 · 베이스를 교체해도 이전 보정 결과가 유효한 것으로 남음** · [store.py:403](/C:/magnetic/backend/app/store.py:403), [store.py:1278](/C:/magnetic/backend/app/store.py:1278)  
   베이스 A로 처리 → 베이스 B 업로드 → 베이스 표시는 B로 바뀌지만 처리값은 A 기준으로 유지됩니다. 보고서도 새 베이스 요약과 옛 처리 결과를 함께 사용할 수 있습니다.  
   **작게 수정:** 베이스 교체 시 “베이스 변경 — 재처리 필요” 상태를 설정하고 결과 내보내기를 제한. **확신도: 높음 — 교체·보고서 생성 코드 확인.**

4. **P1 · 저장한 DEM이 복원되어도 화면은 DEM이 없는 것처럼 동작** · [project_persistence.py:326](/C:/magnetic/backend/app/project_persistence.py:326), [InversionPanel.jsx:143](/C:/magnetic/frontend/src/components/InversionPanel.jsx:143)  
   DEM과 지오이드 보정값을 사용 → 저장 → 새 화면에서 불러오기 → 서버에는 DEM이 있지만 `demStatus`는 복원되지 않습니다. AGL 입력이 나타나고 지오이드 보정 입력은 숨겨지며, 재역산 시 화면 초기값인 보정량 0이 전송될 수 있습니다.  
   **작게 수정:** 복원 응답에 DEM 상태·역산 설정을 포함해 입력란까지 복원. **확신도: 높음 — 저장·복원·재역산 경로 확인.**

5. **P1 · 고도 정규화·레벨링 적용 후에도 지도는 적용 전 격자** · [EditingPanels.jsx:55](/C:/magnetic/frontend/src/components/layout/EditingPanels.jsx:55), [EditingPanels.jsx:135](/C:/magnetic/frontend/src/components/layout/EditingPanels.jsx:135)  
   격자 생성 → 고도 정규화 또는 블록·반복측선 레벨링 적용 → 요약과 측점만 갱신됩니다. 격자 이미지는 남아서, “적용됨”을 보고도 실제로는 보정 전 이상대를 해석하게 됩니다.  
   **작게 수정:** 적용 성공 시 현재 격자를 재생성하거나 지우고 “보정 적용 완료 — 격자 재생성 필요” 표시. **확신도: 높음 — 적용 콜백 확인.**

6. **P1 · 파생량과 자화율의 단위가 모두 nT로 표시됨** · [MapReadout.jsx:95](/C:/magnetic/frontend/src/components/layout/MapReadout.jsx:95), [MapView.jsx:354](/C:/magnetic/frontend/src/components/MapView.jsx:354)  
   AS·수직미분·틸트·역산 단면을 표시 → 범례는 항상 nT, 파생 격자의 등치선 툴팁도 nT입니다. 지점값 핀은 종류별 단위를 사용하므로 같은 화면 안에서도 서로 모순됩니다.  
   **작게 수정:** 결과 종류별 단위를 범례·등치선에 공통 적용. 예: AS `nT/m`, 2VD `nT/m²`, 틸트 `°`, 자화율 `SI`. **확신도: 높음 — 고정 단위와 기존 단위표 확인.**

7. **P1 · 컬러맵을 바꾸면 지도와 범례의 색이 달라짐** · [MapReadout.jsx:100](/C:/magnetic/frontend/src/components/layout/MapReadout.jsx:100), [MapView.jsx:1189](/C:/magnetic/frontend/src/components/MapView.jsx:1189)  
   격자 생성 → 범례의 컬러맵 변경 → 범례는 즉시 바뀌지만 지도는 기존 PNG입니다. 역산 단면도 서버의 기본 컬러맵과 화면 선택값이 달라질 수 있습니다.  
   **작게 수정:** 표시 중인 범례는 `overlay.cmap`을 사용하고, 새 색상 선택은 지도 재생성과 함께 적용. **확신도: 높음 — 이미지·범례의 서로 다른 상태 참조 확인.**

8. **P1 · ‘현재 결과 저장’이 화면에 없는 결과를 저장함** · [useGridDisplay.js:346](/C:/magnetic/frontend/src/hooks/useGridDisplay.js:346), [DerivedGridSection.jsx:292](/C:/magnetic/frontend/src/components/workflow/DerivedGridSection.jsx:292)  
   격자 생성 → 셀 크기·배경 제거·평활 등을 변경하되 재생성하지 않음 → “현재 결과” 저장 → 마지막 화면이 아니라 변경한 입력값으로 다시 계산합니다. “화면에 보이는 색상 그대로”라는 설명도 성립하지 않습니다.  
   **작게 수정:** 마지막 생성에 사용한 설정으로 저장하거나 “설정 변경됨 — 다시 생성 후 저장”으로 막기. **확신도: 높음 — 내보내기 요청 구성 확인.**

9. **P1 · 그림 포함 보고서가 화면의 파생 처리 조건을 재사용하지 않음** · [project_report.py:59](/C:/magnetic/backend/app/project_report.py:59), [project_report.py:74](/C:/magnetic/backend/app/project_report.py:74)  
   배경 제거·등가 소스·미분 전 평활 등을 적용해 해석 → 보고서 생성 → 보고서는 별도 셀 크기와 기본 보간으로 격자를 만들고 AS·1VD 등을 직접 계산합니다. 화면에서 확인한 이상대와 다른 그림이 들어갈 수 있습니다.  
   **작게 수정:** 마지막 적용 설정을 보고서에도 전달. 별도 조건을 유지한다면 그림마다 “보고서 기본 조건으로 재계산”과 실제 조건 명시. **확신도: 높음 — 별도 계산 경로 확인.**

10. **P1 · 파생 격자를 바꿔도 이전 신뢰도 레이어가 남음** · [useGridDisplay.js:298](/C:/magnetic/frontend/src/hooks/useGridDisplay.js:298), [MapArea.jsx:82](/C:/magnetic/frontend/src/components/layout/MapArea.jsx:82)  
    특정 격자의 신뢰도 표시 → 다른 파생량·설정으로 계산 → 값 지도만 바뀌고 신뢰도는 유지됩니다. 이전 결과의 신뢰도를 현재 이상대에 적용해 읽게 됩니다.  
    **작게 수정:** 새 결과를 표시할 때 신뢰도 레이어를 비우거나 같은 설정으로 재계산. **확신도: 높음 — 변환 성공 시 신뢰도 초기화 누락 확인.**

11. **P1 · 재처리가 수동 편집과 후처리를 확인 없이 초기화함** · [useProcessingEdits.js:70](/C:/magnetic/frontend/src/hooks/useProcessingEdits.js:70), [store.py:992](/C:/magnetic/backend/app/store.py:992)  
    측점 제외·평활·구조물 제거·레벨링 작업 → 필터값 변경 후 “자료 처리 실행” → 해당 편집과 고도 정규화 등이 초기화됩니다. 버튼에는 이런 영향이 안내되지 않습니다.  
    **작게 수정:** 편집이 존재할 때만 “다시 처리하면 수동 제외·구조물 제거·레벨링 등이 초기화됩니다” 확인 표시. **확신도: 높음 — 실행 경로와 초기화 항목 확인.**

12. **P1 · 파생 격자 위 측점이 서로 다른 물리량의 색 범위를 공유함** · [MapView.jsx:1223](/C:/magnetic/frontend/src/components/MapView.jsx:1223), [MapArea.jsx:76](/C:/magnetic/frontend/src/components/layout/MapArea.jsx:76)  
    AS·틸트 등 생성 → 격자 위 측점 표시 → 측점 값은 여전히 TMI/자력이상인데 색 범위는 파생 격자의 범위를 사용합니다. 측점 색이 포화되거나 배경과 엉뚱하게 대응합니다.  
    **작게 수정:** 파생 격자 위 측점은 위치 확인용 단색으로 표시하거나 독립된 측점 범례 사용. **확신도: 높음 — 측점 값과 색 범위 전달 확인.**

13. **P2 · 빠른 심도추정에 심도 기준면 설명이 없음** · [DepthEstimationPanel.jsx:33](/C:/magnetic/frontend/src/components/DepthEstimationPanel.jsx:33), [project_interpretation.py:315](/C:/magnetic/backend/app/project_interpretation.py:315)  
    틸트·AS·스펙트럼 심도추정 실행 → 결과에는 “심도 ○m”만 나옵니다. 계산에는 비행고도·AGL·DEM이 들어가지 않아, 지표 아래 깊이로 보고서에 옮겨 적기 쉽습니다.  
    **작게 수정:** “관측면 기준 추정 심도 — 비행고도 미차감”을 결과와 지도 툴팁에 명시. **확신도: 중간 — 고도 입력 미사용은 확인, 사용자 오독 영향은 추정.**

14. **P2 · 표시 값을 바꾸면 측점 지도에 이전 파생량 이름이 붙음** · [useProcessingEdits.js:91](/C:/magnetic/frontend/src/hooks/useProcessingEdits.js:91), [useGridDisplay.js:505](/C:/magnetic/frontend/src/hooks/useGridDisplay.js:505)  
    AS 표시 → 지도 표시 값을 TMI로 변경 → 격자는 지워지지만 `activeTransform`은 AS로 남습니다. 화면에는 TMI 측점이 나오고 범례·현재 결과 이름은 AS를 유지합니다.  
    **작게 수정:** 표시 값 변경 시 파생량 선택도 함께 초기화. **확신도: 높음 — 상태 변경과 범례 분기 확인.**

15. **P2 · 역산 수평 단면에서 ‘현재 결과 GeoTIFF 저장’이 실패함** · [useGridDisplay.js:369](/C:/magnetic/frontend/src/hooks/useGridDisplay.js:369), [models.py:356](/C:/magnetic/backend/app/models.py:356)  
    역산 수평 단면 표시 → 현재 결과 저장 → `inversion_slice`를 일반 파생 변환으로 전송합니다. 서버 허용 변환 목록에 없어 검증 오류가 납니다. 신뢰도 계산도 같은 분기에 들어갑니다.  
    **작게 수정:** GeoTIFF는 기존 역산 단면 전용 API로 연결하고, 지원하지 않는 작업은 비활성화·이유 표시. **확신도: 높음 — 요청 분기와 허용값 확인.**

16. **P2 · 자동 보간 반경의 표시값이 실제 계산과 다름** · [GriddingSection.jsx:44](/C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx:44), [gridding.py:367](/C:/magnetic/magcore/gridding.py:367)  
    반경을 비워둠 → 화면은 `max(셀 2개, 측선 간격 × 0.6)`을 자동값으로 표시 → 실제로는 셀별 국소 간격에 1.2를 적용하는 계산을 사용합니다. 표시 숫자를 직접 입력하면 자동과도 다른 결과가 됩니다.  
    **작게 수정:** 숫자 추정을 없애고 “자동: 위치별 측선 간격 기반”으로 표시하거나 서버 계산 정보를 사용. **확신도: 높음 — 표시식·계산식 확인.**

17. **P2 · 이상 후보 탐지의 기본 셀 크기가 화면 5m, 서버 2m** · [appDefaults.js:104](/C:/magnetic/frontend/src/appDefaults.js:104), [models.py:973](/C:/magnetic/backend/app/models.py:973)  
    설정을 건드리지 않고 후보 탐지 실행 → 화면은 서버 기본값 대신 5m를 명시적으로 전송합니다. 같은 “기본 설정”이라도 호출 경로에 따라 탐지 격자가 달라집니다.  
    **작게 수정:** 기본값을 일치시키거나, 5m가 의도된 화면 프리셋이면 그렇게 명시. **확신도: 높음 — 기본값·전송 경로 확인; 탐지 영향 크기는 미검증.**

18. **P2 · 상방연속 기본 높이가 화면과 서버에서 다름** · [appDefaults.js:109](/C:/magnetic/frontend/src/appDefaults.js:109), [project_grids.py:797](/C:/magnetic/backend/app/project_grids.py:797)  
    셀 크기를 10m 이외로 변경 → 상방연속 실행 → 화면은 고정 20m를 전송하지만 서버의 생략값은 셀 크기의 2배입니다. 10m 격자에서만 우연히 같습니다.  
    **작게 수정:** “자동: 셀 크기의 2배”를 기본으로 두거나 고정 20m를 명시적 프리셋으로 구분. **확신도: 높음 — 서버 모델의 `None`과 실제 기본 계산 확인.**

19. **P2 · 실제 기본 보간법은 선형인데 ‘원본 셀’을 기본값으로 안내** · [GriddingSection.jsx:32](/C:/magnetic/frontend/src/components/workflow/GriddingSection.jsx:32), [useGridDisplay.js:17](/C:/magnetic/frontend/src/hooks/useGridDisplay.js:17)  
    보간 메뉴를 열어 “기본값”을 선택하려 함 → 현재 기본인 선형에서 최근접 보간으로 바꾸게 됩니다. “원본 셀”이라는 이름도 보간하지 않는 자료처럼 읽힙니다.  
    **작게 수정:** “선형 보간 — 기본값”, “최근접 보간 — 빠름”으로 변경. **확신도: 높음 — 초기값과 문구 확인.**

20. **P2 · 실패 메시지가 멀리 표시되고 잘못된 입력란 이름도 사라짐** · [WorkflowSteps.jsx:17](/C:/magnetic/frontend/src/components/WorkflowSteps.jsx:17), [api.js:41](/C:/magnetic/frontend/src/api.js:41)  
    왼쪽 패널 아래에서 격자·내보내기 실행 → 검증 실패 → 오류는 패널 위쪽에 표시됩니다. API 오류 변환은 필드 경로를 버리고 메시지만 남겨, 무엇을 고칠지 찾기 어렵습니다.  
    **작게 수정:** 실행 버튼 근처에도 오류 표시, 필드 경로를 화면 이름으로 변환. 예: “셀 크기(m)는 0보다 커야 합니다.” **확신도: 높음 — 오류 저장·배치·변환 코드 확인.**

21. **P2 · ‘베이스 없이 진행’을 선택해도 다음 단계가 계속 베이스 업로드** · [WorkflowProgress.jsx:12](/C:/magnetic/frontend/src/components/WorkflowProgress.jsx:12)  
    베이스 없이 진행 선택 → 처리·격자 생성 완료 → 진행표는 베이스 자료가 없다는 이유로 계속 2단계를 현재 단계로 표시합니다. 정상 완료한 사용자를 이전 단계로 돌려보냅니다.  
    **작게 수정:** 해당 모드를 진행표에 전달하고 “베이스 생략 — 일변화 미보정” 상태로 표시. **확신도: 높음 — 완료 판정 조건 확인.**

22. **P2 · 다른 지역 프로젝트를 열어도 지도는 첫 지역에 머묾** · [MapView.jsx:148](/C:/magnetic/frontend/src/components/MapView.jsx:148)  
    A 지역 자료 표시 → 멀리 떨어진 B 프로젝트 불러오기 → 자동 화면 맞춤이 최초 한 번만 실행되어 A 위치를 계속 봅니다. B 자료가 안 불러와진 것처럼 보일 수 있습니다.  
    **작게 수정:** 자료 교체 식별자가 바뀔 때 화면 맞춤을 다시 수행하고 “자료 전체 보기” 버튼 제공. **확신도: 높음 — 최초 실행 플래그 확인.**

23. **P2 · 범례와 해석상 중요한 경고가 오른쪽 패널 맨 아래에 묻힘** · [App.jsx:312](/C:/magnetic/frontend/src/App.jsx:312), [MapReadout.jsx:92](/C:/magnetic/frontend/src/components/layout/MapReadout.jsx:92)  
    격자를 생성 → 색과 적용 조건을 확인하려 함 → 편집·역산·여러 해석 도구·챗봇·오프라인 지도 아래까지 내려가야 범례를 봅니다. 미분 평활 미적용·등가 소스 실패 같은 경고도 그 뒤에 있습니다.  
    **작게 수정:** 현재 결과 이름·범례·미적용 경고만 오른쪽 상단이나 지도 위에 고정. **확신도: 중간 — 배치 순서는 확인, 실제 노트북에서의 가시성은 미실행 추정.**

**가장 먼저 고칠 5건**

- **2번:** 프로젝트 전환 시 이전 편집 이력이 새 자료에 적용되는 경로 차단.
- **1번:** 드론 자료 교체 직후 이전 지도·처리 완료 상태 초기화.
- **11번:** 재처리로 사라지는 수동 편집·후처리 사전 확인.
- **4번:** DEM 사용 상태와 지오이드 보정값 복원.
- **6번:** 범례·등치선의 물리량별 단위 수정.