# CLAUDE.md — C:\magnetic

드론 자력탐사 자료처리 프로그램 **DroneMag Studio**(`backend/` FastAPI + `frontend/` React·Leaflet)와
지뢰탐지 전용 **MineMag**(`minemag/`)의 저장소다. 두 프로그램은 계산 라이브러리 `magcore/`를 같이 쓴다.
구성·실행·기능 목록은 `README.md`, 알고리듬과 기본값의 근거는 `docs/TECHNICAL_MANUAL.md`에 있다.
이 파일은 그 두 문서에 없는 **작업 규칙과 함정**만 적는다.

사용자는 지구물리 연구자다. 대화, 화면 문구, 커밋 메시지, 문서는 한국어로 쓴다. 코드 주석은 영어다.

## 명령

| 무엇 | 어디서 | 명령 | 걸리는 시간 |
|---|---|---|---|
| 백엔드 시험 | `backend/` | `python -m pytest tests -q -p no:warnings` | 전체 9~35분(950여 건). 고친 곳의 파일만 먼저 돌린다 |
| 화면 시험 | `frontend/` | `npx vitest run` | 수 초 |
| 화면 빌드 · 린트 | `frontend/` | `npm run build` · `npm run lint` | 린트 경고 28건이 기준선(늘리지 않는다) |
| MineMag 시험 | `minemag/` | `python -m pytest -q` | 약 5분(58건) |
| 매뉴얼 PDF | 저장소 뿌리 | `python docs/build_manual.py` | "글꼴에 없는 문자" 경고가 나오면 그 문자를 바꾼다 |

- 작업 가지는 `claude/magnetic-processing-improve`다(`run.bat`이 쓰는 가지). **푸시는 사용자가 말할 때만** 한다.
- `run.bat`은 가지를 바꾸고 `git pull`을 하며, 커밋된 화면만 빌드한다. 작업 중에는 실행하지 않는다.
- 화면을 확인할 서버는 `backend/`에서 `python -m uvicorn app.main:app --port 8102`로 따로 띄운다
  (`frontend/dist`를 같이 내주므로 먼저 `npm run build`). 끝나면 내가 띄운 것만 내린다.
- **8000번(DroneMag)과 8100번(MineMag)은 사용자가 쓰고 있을 수 있다. 내리지 않는다.**
- 콘솔이 cp949라 한글·기호를 찍는 스크립트는 `PYTHONIOENCODING=utf-8`을 붙인다.

## 작업 규칙

- **기능 하나에 커밋 하나.** 메시지에 무엇이 왜 틀렸는지와 실측 수치를 적는다.
- **기본값은 실제 탐사 자료로 재서 정한다.** 잰 값을 그 함수의 주석과 매뉴얼(해당 절, 7장 기본값 표)에 적는다.
- **동작이 바뀌면 문서도 같은 작업에서 고친다.** 매뉴얼 Markdown → PDF 재생성 → README. 매뉴얼 본문은 "지금 하는 일"을
  적고, 예전에 어떻게 틀렸는지는 부록 E에 모은다.
- **화면에 보이는 변경은 브라우저에서 직접 눌러 확인한다.** 시험 통과만으로 끝났다고 하지 않는다. 확인하지 못한
  것은 못 했다고 적는다.
- `backend/tests/test_regression_andong.py`는 안동 실자료의 결과 수치를 고정한다. 수치가 움직였을 때 의도한
  변화면 같은 커밋에서 기준값을 고치고 이유를 적는다. 의도하지 않았으면 그것이 회귀다.
- 외부 검토(Codex, Antigravity)의 지적은 코드와 대조해 확인한 것만 고친다. 받은 것, 버린 것(이유), 미룬 것을
  사용자에게 나눠 알린다. 검토에는 코드와 문서만 보낸다(현장 자료, `.env`, 키는 보내지 않는다).

## 구조에서 알아야 할 것

- **백엔드.** 프로젝트 상태는 `backend/app/store.py`의 `Project`와 `project_*.py` 믹스인 8개에 있다. 프로젝트는
  메모리에 있고 자동 저장으로 복구된다. 계산은 전부 `magcore/`를 부른다. MineMag와 같이 쓰므로 `magcore`를
  고치면 MineMag 시험도 돌린다.
- **화면.** `App.jsx`는 조립만 한다. 상태와 핸들러는 `src/hooks/use*.js`에, React 없이 도는 판정은
  `src/lib/*.js`(옆에 `*.test.js`)에 둔다. 컴포넌트는 props 대신 `useApp()`으로 읽는다. 새 상태는 그 영역의
  훅에 넣고 `return {}`에 더한다. 훅은 앞에서 부른 훅의 것만 읽을 수 있고, `src/appStructure.test.js`가 이
  순서와 `useApp()` 이름을 검사한다(빌드와 린트는 이 오류를 못 잡는다).
- **"지도에 뜬 결과".** `useGridDisplay`의 `shownRequest`가 지금 지도 그림을 만든 요청이다. 저장·신뢰도·다시
  그리기처럼 "지금 보이는 것"을 다루는 기능은 설정 칸의 상태가 아니라 `resultRequest()`를 읽는다.
- **자료가 바뀌면 낡는 결과.** 측점 편집·재처리 때 `data_revision`이 오른다. 새 해석 결과를 추가하면 이
  체계에 넣어 낡은 결과로 표시되게 한다.

## 함정

- **방위각 규약.** `Project.dominant_azimuth_deg`는 동쪽 기준(atan2(dy, dx))이다. 북쪽 기준을 받는 모듈
  (`line_resolution`, `repeat_passes`)에는 반드시 `project_common.azimuth_from_north`를 거쳐 넘긴다. 세 번 틀렸다.
- **줄 끝.** `core.autocrlf=true`이고 작업 파일은 CRLF·LF가 섞여 있다. 스크립트로 고칠 때는 `newline=""`로 읽어
  줄 끝을 보존한다. Bash heredoc으로 덧붙인 줄은 LF다.
- **Bash heredoc의 역슬래시.** 두 개가 하나로 줄어든다. 역슬래시가 든 코드는 파일로 쓰거나 `chr(92)`를 쓴다.
- **MagArrow CSV.** 줄 끝에 쉼표가 있어 `index_col=False`로 읽는다. GPS 고도는 수 m 편향과 느린 흔들림이
  있어(가사도 실측 +9.7 m, ±9 m) 그대로 믿지 않는다.
- **평균 측선 속도는 기준이 못 된다.** 지형 추종 비행은 측선 속도가 임무 속도의 1/4까지 떨어진다. 이동 구간
  판정은 순항 속도와 비교한다.
- **30초 이상 간격의 베이스는 관측소 1분 기록으로 보고 현장 로거용 QC(트림·스파이크)를 건너뛴다.**
- **OSM 타일은 프록시 캐시나 일괄 내려받기를 하지 않는다**(이용 정책). 오프라인용은 Esri 위성과 KIGAM 지질도뿐이다.

## 건드리지 않는 것

- 현장 자료 폴더(`AnDong_Mag/`, `ChoongJu_Mag/`, `GaSaDo/`, `HaeNam_Mag/`, `JeJu_Cave_MAg/`, `Landmine/`)는
  저장소에 넣지 않고, 원본을 고치지 않는다. 가공본은 새 파일이나 하위 폴더(`compensated/` 등)에 만든다.
- `docs/` 아래 mp4 같은 큰 산출물은 커밋하지 않는다.
- 사용자가 묻고 아직 답하지 않은 결정(기본값, 규칙의 적용 범위)은 임의로 바꾸지 않고 그대로 둔 채 알린다.
