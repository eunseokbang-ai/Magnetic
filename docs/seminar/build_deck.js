// DroneMag Studio seminar deck. Run: bash build.sh  (or: node build_deck.js -> DroneMag_Studio_세미나.pptx)
// Numbers on the slides come from fig/*_summary.json (written by make_figures_*.py) or from the
// constants in COUNTS below; where each one comes from is listed in deck_sources_2026-12.md.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
let applyTheme = null;
try {
  ({ applyTheme } = require(process.env.PPTX_SKILL_DIR + "/scripts/apply_theme.js"));
} catch (e) {
  console.warn("apply_theme.js not found (PPTX_SKILL_DIR) - the deck is written without the theme pass");
}

const FIG = path.join(__dirname, "fig");
const fig = (name) => {
  const p = path.join(FIG, name);
  return fs.existsSync(p) ? p : null;
};
const readJson = (name) => (fs.existsSync(path.join(FIG, name)) ? JSON.parse(fs.readFileSync(path.join(FIG, name), "utf8")) : {});
const A = readJson("andong_summary.json");            // 안동: 그림 스크립트가 남긴 수치
const AP = readJson("andong_process_summary.json");   // 안동: 처리 응답 전체
const G = readJson("gasado_summary.json");            // 가사도
const MS = readJson("methods_summary.json");          // 고도 정규화 합성 시험
const n = (v, d = 0) => (v === undefined || v === null || Number.isNaN(Number(v)) ? "–" : Number(v).toLocaleString("ko-KR", { maximumFractionDigits: d, minimumFractionDigits: d }));
const pct = (v, d = 1) => n(Number(v) * 100, d);

// 2026-12-25에 센 값 (명령은 deck_sources_2026-12.md)
const COUNTS = {
  date: "2026-12-25", commit: "2366666",
  magcoreModules: 72, magcoreLines: 19491, backendTestFiles: 116, commits: 198,
  passedBackend: 949, passedFrontend: 98, passedMinemag: 58,
};
// 매뉴얼에서 옮긴 값 (절 번호는 deck_sources_2026-12.md)
const MANUAL = {
  spacingField: 2.10, spacingFirst: 1.00, spacingSecond: 0.69,
  invBoundsGasado: [436, 3.9], invBoundsAndong: [708, 39],
  haenamPoints: "96.5만", haenamBlocks: "약 7만",
  confMidLine: 0.58, confMissingLine: 0.17,
};

const THEME = {
  name: "DroneMag",
  headFontFace: "Malgun Gothic",
  bodyFontFace: "Malgun Gothic",
  colors: {
    dk1: "16213E", lt1: "FFFFFF", dk2: "2C3E50", lt2: "F2F4F7",
    accent1: "C0392B", accent2: "1F4E79", accent3: "E39B2F", accent4: "2E8B57", accent5: "7F8C8D", accent6: "8E44AD",
    hlink: "1F4E79", folHlink: "8E44AD",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = "방은석";
pres.title = "DroneMag Studio — 드론 자력탐사 자료처리 프로그램";
const C = pres.SchemeColor;
const W = 13.333, H = 7.5, M = 0.6, CW = W - 2 * M;

// ------------------------------------------------------------ layouts
pres.defineSlideMaster({
  title: "TITLE",
  background: { color: THEME.colors.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.2, w: 7.6, h: 1.6, fontSize: 40, bold: true, color: C.background1, align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 3.9, w: 7.6, h: 1.2, fontSize: 20, color: "CADCFC", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "SECTION",
  background: { color: THEME.colors.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.6, w: CW, h: 1.4, fontSize: 38, bold: true, color: C.background1, align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 4.05, w: CW, h: 1.0, fontSize: 18, color: "CADCFC", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: THEME.colors.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.4, w: CW, h: 0.8, fontSize: 28, bold: true, color: C.text1, align: "left", margin: 0 }, text: "" } },
    { text: { text: "DroneMag Studio 세미나 · KIGAM", options: { x: M, y: H - 0.42, w: 6, h: 0.3, fontSize: 10, color: C.accent5, margin: 0 } } },
  ],
  slideNumber: { x: W - 1.2, y: H - 0.42, w: 0.6, h: 0.3, fontSize: 10, color: THEME.colors.accent5 },
});

// ------------------------------------------------------------ helpers
let secTitle = "";
const section = (t) => { secTitle = t; pres.addSection({ title: t }); };
const sectionSlide = (title, sub) => {
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle: secTitle });
  s.addText(title, { placeholder: "title" });
  s.addText(sub, { placeholder: "body" });
  return s;
};
const content = (title) => {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secTitle });
  s.addText(title, { placeholder: "title" });
  return s;
};
const bullets = (s, items, opt = {}) => {
  const x = opt.x ?? M, y = opt.y ?? 1.45, w = opt.w ?? CW, h = opt.h ?? 5.2, fs_ = opt.fontSize ?? 15;
  const runs = [];
  items.forEach((it, i) => {
    if (typeof it === "string") runs.push({ text: it, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 8 } });
    else runs.push({ text: it.text, options: { bullet: it.sub ? { indent: 18 } : true, indentLevel: it.sub ? 1 : 0, bold: !!it.bold, color: it.color, breakLine: i < items.length - 1, paraSpaceAfter: it.sub ? 5 : 8 } });
  });
  s.addText(runs, { x, y, w, h, fontSize: fs_, color: C.text2, valign: "top", isTextBox: true, margin: 0, objectName: "본문" });
};
// width / height of a PNG, read from its header
const pngSize = (p) => {
  const b = Buffer.alloc(24);
  const fd = fs.openSync(p, "r");
  fs.readSync(fd, b, 0, 24, 0);
  fs.closeSync(fd);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
};
// The figure is fitted into the box (x, y, w, h) keeping its shape, centred
// across, at the top; the caption goes right under the drawn figure.
const picture = (s, name, x, y, w, h, caption, opt = {}) => {
  const p = fig(name);
  let bottom = y + h;
  if (!p) {
    s.addShape(pres.ShapeType.rect, { x, y, w, h, fill: { color: C.background2 }, line: { color: C.accent5, width: 0.5 }, objectName: "그림 자리" });
    s.addText(`그림 준비 중: ${name}`, { x, y: y + h / 2 - 0.25, w, h: 0.5, fontSize: 12, color: C.accent5, align: "center", isTextBox: true, objectName: "그림 안내" });
  } else {
    const sz = pngSize(p);
    const scale = Math.min(w / sz.w, h / sz.h);
    const dw = sz.w * scale, dh = sz.h * scale;
    const dy = opt.valign === "middle" ? y + (h - dh) / 2 : y;
    s.addImage({ path: p, x: x + (w - dw) / 2, y: dy, w: dw, h: dh, objectName: name });
    bottom = dy + dh;
  }
  if (caption) s.addText(caption, { x, y: bottom + 0.04, w, h: opt.captionH ?? 0.32, fontSize: 12, color: C.accent5, align: "center", valign: "top", italic: true, isTextBox: true, margin: 0, objectName: "캡션" });
  return bottom;
};
const cards = (s, items, opt = {}) => {
  // items: [{head, body, color}], laid out in a row (or grid with cols)
  const cols = opt.cols ?? items.length, x0 = opt.x ?? M, y0 = opt.y ?? 1.5, gap = opt.gap ?? 0.3;
  const total = opt.totalW ?? CW;
  const w = opt.w ?? (total - gap * (cols - 1)) / cols, h = opt.h ?? 2.1;
  items.forEach((it, i) => {
    const cx = x0 + (i % cols) * (w + gap), cy = y0 + Math.floor(i / cols) * (h + gap);
    s.addShape(pres.ShapeType.roundRect, { x: cx, y: cy, w, h, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.12, objectName: `카드 ${i + 1}` });
    s.addShape(pres.ShapeType.ellipse, { x: cx + 0.2, y: cy + 0.2, w: 0.42, h: 0.42, fill: { color: it.color || C.accent2 }, line: { color: it.color || C.accent2 }, objectName: `카드 아이콘 ${i + 1}` });
    s.addText(String(it.num ?? i + 1), { x: cx + 0.2, y: cy + 0.2, w: 0.42, h: 0.42, fontSize: 13, bold: true, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: `카드 번호 ${i + 1}` });
    s.addText(it.head, { x: cx + 0.72, y: cy + 0.16, w: w - 0.9, h: 0.5, fontSize: opt.headSize ?? 15, bold: true, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: `카드 제목 ${i + 1}` });
    s.addText(it.body, { x: cx + 0.2, y: cy + 0.78, w: w - 0.4, h: h - 0.9, fontSize: opt.bodySize ?? 13, color: C.text2, valign: "top", isTextBox: true, margin: 0, objectName: `카드 내용 ${i + 1}` });
  });
};
const stat = (s, x, y, w, big, label, color, opt = {}) => {
  const h = opt.h ?? 1.5;
  s.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.12, objectName: "통계 카드" });
  s.addText(big, { x, y: y + 0.1, w, h: 0.8, fontSize: opt.fontSize ?? 32, bold: true, color: color || C.accent1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: "통계 값" });
  s.addText(label, { x: x + 0.1, y: y + 0.9, w: w - 0.2, h: h - 0.95, fontSize: 12, color: C.text2, align: "center", valign: "top", isTextBox: true, margin: 0, objectName: "통계 설명" });
};
const keyline = (s, text, y, opt = {}) => s.addText(text, { x: opt.x ?? M, y, w: opt.w ?? CW, h: opt.h ?? 0.5, fontSize: opt.fontSize ?? 15, bold: true, color: opt.color ?? C.accent1, valign: "middle", isTextBox: true, margin: 0, objectName: "요점" });
const headCell = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.accent2 } } });
const notes = (s, t) => s.addNotes(t);

const hc = AP.heading_correction || {}, sl = AP.statistical_leveling || {}, dq = AP.diurnal || {}, nq = A.noise_qc || {}, lr = AP.line_resolution || {};
const noTransit = A.compare_transit_exclusion_off || {};
const gp = G.process || {}, gsh = G.sensor_height || {}, ginv = G.inversion || {}, ghead = G.heading || {};

// ============================================================ 도입
section("도입");
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: secTitle });
  s.addText("DroneMag Studio", { placeholder: "title" });
  s.addText("드론 자력탐사 자료처리·해석 프로그램 — 개발 배경, 구성, 안동·가사도 적용 사례", { placeholder: "body" });
  s.addText("한국지질자원연구원 · 방은석 · 2026년 12월", { x: M, y: 5.3, w: 7.6, h: 0.4, fontSize: 14, color: "CADCFC", isTextBox: true, margin: 0, objectName: "발표자" });
  picture(s, "andong_anomaly_on_imagery.png", 8.6, 1.7, 4.2, 3.9, null, { valign: "middle" });
  notes(s, "발표 순서: 항공자력탐사 개요 → 드론 전용 프로그램이 필요한 이유 → DroneMag Studio 개발 내용 → 안동 사례 → 가사도 사례 → MineMag → 맺음. 수치의 출처는 docs/seminar/deck_sources_2026-12.md.");
}
{
  const s = content("발표 순서");
  cards(s, [
    { head: "개요", body: "측정량과 자기이상, 처리 흐름, 측선 간격·고도와 해상도, 탐사 설계, 유인 항공과 드론의 차이", color: C.accent2 },
    { head: "필요성", body: "드론 고유의 잡음원, 처리에서 반복되는 문제, 설계 목표, 무엇이 다른가", color: C.accent1 },
    { head: "개발 내용", body: "구조와 작업 흐름, 정리·보정, 기준국, 고도, 레벨링·격자, 신뢰도, 해석, 보고서와 내보내기", color: C.accent4 },
    { head: "안동 사례", body: "2026-10-28~29 MagArrow 탐사: 처리 결과, 기존 항공 자력도와의 비교, 측선 분해능, 오일러", color: C.accent3 },
    { head: "가사도 사례", body: "2026-11-03~12, 41회 비행: 청양 기준국, 헤딩 보상, 센서 고도, 3차원 역산", color: C.accent6 },
  ], { y: 1.8, h: 3.3, headSize: 16, bodySize: 14, gap: 0.22 });
  keyline(s, "사례 뒤에 같은 엔진(magcore)을 쓰는 지뢰·불발탄 탐지 프로그램 MineMag을 소개한다.", 5.5, { color: C.text2, fontSize: 14 });
}

// ============================================================ 1. 개요
section("1. 항공자력탐사 개요");
sectionSlide("1. 항공자력탐사 개요", "무엇을 재고, 무엇을 보정해서, 무엇을 보는가");
{
  const s = content("자력탐사의 측정량 — 총자기장과 자기이상");
  bullets(s, [
    { text: "총자기장 F: 지구자기장(약 50,000 nT)과 지하 자화체의 장을 합친 크기", bold: true },
    { text: "자기이상 ΔF = F − (지구 기준장 IGRF) − (시간 변화)", sub: true },
    { text: "자화체의 장은 쌍극자 형태: 한국(복각 약 53°)에서는 물체 바로 위가 아니라 남쪽에 양, 북쪽에 음의 이상", bold: true },
    { text: "극자화 변환(RTP)이 이상을 물체 바로 위로 옮겨 해석을 쉽게 한다", sub: true },
    { text: "강자성 광물(자철석)·철제 구조물·화성암체가 주요 이상원", bold: true },
    { text: "측정은 스칼라(세슘·루비듐 광펌핑)나 벡터(플럭스게이트) 자력계로", sub: true },
  ], { h: 2.3, fontSize: 14 });
  picture(s, "concept_rtp.png", 1.0, 3.75, 11.3, 2.8, "자화체 하나의 이상(좌)과 RTP 후(중), 남북 단면(우) — 합성 자료");
  notes(s, "복각 53도에서 쌍극자 이상이 어떻게 생기는지, RTP가 왜 필요한지 설명.");
}
{
  const s = content("항공자력탐사 자료처리의 표준 흐름");
  const steps = ["자료 취득", "전처리", "측선 정리", "일변화 보정", "IGRF 보정", "레벨링", "그리딩", "파생 격자", "해석"];
  const subs = ["자력계\nGPS·IMU", "스파이크\n필터", "선회·이착륙\n제거", "기준국\n관측소", "지구 기준장\n제거", "헤딩·교차점\n통계", "선형\n최소곡률 등", "RTP·미분\n해석신호", "심도·역산\n표적"];
  const bw = 1.26, gap = 0.1, x0 = M, y = 1.8;
  steps.forEach((t, i) => {
    const x = x0 + i * (bw + gap);
    s.addShape(pres.ShapeType.roundRect, { x, y, w: bw, h: 1.7, fill: { color: i >= 6 ? C.accent2 : i >= 3 ? C.accent4 : C.accent5 }, line: { color: C.background1 }, rectRadius: 0.1, objectName: `단계 ${i + 1}` });
    s.addText([{ text: t, options: { bold: true, fontSize: 13, breakLine: true } }, { text: subs[i], options: { fontSize: 12 } }], { x: x + 0.05, y, w: bw - 0.1, h: 1.7, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: `단계 글 ${i + 1}` });
  });
  s.addText("회색: 취득·정리  |  녹색: 보정  |  파랑: 격자와 해석", { x: M, y: 3.7, w: 12, h: 0.35, fontSize: 12, color: C.accent5, isTextBox: true, margin: 0, objectName: "범례" });
  bullets(s, [
    "각 단계는 서로 다른 오차원을 겨냥한다: 시간 변화(일변화), 공간 기준(IGRF), 측선 간 불일치(레벨링), 표본화(그리딩)",
    "유인 항공에서 수십 년간 정립된 흐름이고, 상용 소프트웨어가 이 흐름을 구현한다",
    "드론 탐사도 같은 뼈대를 쓰지만, 뒤에서 보듯 드론에만 있는 단계가 추가로 필요하다",
  ], { y: 4.3, h: 2.5, fontSize: 16 });
}
{
  const s = content("측선 간격과 비행 고도가 해상도를 정한다");
  picture(s, "concept_sampling.png", M, 1.35, CW, 3.7, "같은 가상의 지하 장(좌)을 유인 항공(중)과 드론(우)이 본 모습 — 고도가 높을수록 작은 이상원은 사라지고, 측선이 성길수록 복원이 거칠어진다", { captionH: 0.5 });
  bullets(s, [
    "포텐셜장은 고도 h에서 파장 λ 성분이 exp(−2πh/λ)로 줄어든다: 고도 300 m에서는 수십 m 규모 이상원이 거의 사라진다",
    "측선 간격의 2배보다 짧은 파장은 복원되지 않는다(샘플링 정리): 드론의 25 m 간격은 유인 항공의 400 m보다 16배 촘촘하다",
  ], { y: 5.75, h: 1.2, fontSize: 13.5 });
}
{
  const sd = A.survey_design || {}, fp = A.flight_plan || {}, by = sd.spacing_by_product || {};
  const s = content("탐사 설계 도우미 — 필요한 산출물에서 측선 간격으로");
  picture(s, "andong_design.png", M, 1.35, CW, 3.85, "안동 자료에서 사후에 계산한 권장 간격(좌)과, 그 간격으로 같은 구역에 세운 비행 계획(우)");
  bullets(s, [
    `센서–이상원 거리 h와 필요한 산출물을 넣으면 권장 측선 간격이 나온다: 자기장 지도 ${MANUAL.spacingField.toFixed(2)}h · 1차 미분 ${MANUAL.spacingFirst.toFixed(2)}h · 2차 미분 ${MANUAL.spacingSecond.toFixed(2)}h (접힘 허용 5 %)`,
    `안동: h 약 ${n(sd.source_distance_m)} m → 자기장 지도 ${n(by.field)} m, 1차 미분 산출물 ${n(by.first_derivative)} m, 2차 미분 ${n(by.second_derivative)} m. 실제 비행 간격은 ${n(lr.line_spacing_m)} m였다`,
    `타이라인(측선 간격의 10배)·재비행 측선·진입 구간을 넣은 계획을 KML로 저장한다. 그림의 계획은 측선 ${n(fp.n_survey_lines)}개·타이라인 ${n(fp.n_tie_lines)}개, 총 ${n((fp.length_m || {}).total / 1000)} km, ${n(fp.n_sorties)}회 비행`,
  ], { y: 5.65, h: 1.35, fontSize: 13 });
  notes(s, "권장 간격 계수는 매뉴얼 2.1절. 안동의 h는 처리 결과의 측선 분해능 진단(스펙트럼)에서 나온 값이다. 비행 계획은 프로그램의 /survey-design/plan 응답을 그린 것.");
}
{
  const s = content("유인 항공 자력탐사 vs 드론 자력탐사");
  const rows = [
    [headCell("항목"), headCell("유인 항공(고정익·헬기)"), headCell("드론(멀티콥터·VTOL)")],
    ["비행 고도", "80~300 m", "20~60 m (지형 추종)"],
    ["측선 간격", "100~500 m", "10~100 m"],
    ["하루 조사 면적", "수백 km²", "수 km²"],
    ["센서 탑재", "스팅어·버드, 보상 비행", "기체 아래 매달림·거치, 센서 흔들림"],
    ["기준국", "별도 지상 기준국", "없는 경우 많음 → 관측소 자료로 대체"],
    ["자료 특성", "긴 측선, 안정 고도", "짧은 측선·잦은 선회, 고도 변화, 헤딩 오차"],
    ["처리 흐름", "수십 년간 정립된 표준 흐름", "같은 뼈대 + 드론 고유 단계"],
  ];
  s.addTable(rows, { x: M, y: 1.5, w: CW, colW: [2.2, 4.9, 5.03], fontSize: 14, color: C.text2, border: { type: "solid", color: "D9DEE5", pt: 0.75 }, rowH: 0.5, valign: "middle", objectName: "비교표" });
  keyline(s, "드론은 '작고 세밀하게, 낮고 자주'. 자료의 성격이 달라지므로 처리도 달라져야 한다.", 5.95);
}

// ============================================================ 2. 필요성
section("2. 드론 전용 프로그램의 필요성");
sectionSlide("2. 드론 전용 프로그램의 필요성", "드론 자료에만 있는 잡음과, 처리에서 반복되는 문제");
{
  const s = content("드론 자력탐사 고유의 잡음원");
  picture(s, "concept_drone_noise.png", M, 1.35, CW, 3.3, "합성 예시 — 센서 흔들림(좌), 왕복 측선의 헤딩 오차가 만드는 줄무늬(중), 지형 추종 비행의 고도 변화(우)");
  cards(s, [
    { head: "센서 흔들림(스웨이)", body: "매달린 센서가 흔들리면 자세가 바뀌어 주기 잡음이 생긴다. IMU로 검출해 제외한다", color: C.accent1 },
    { head: "헤딩 오차", body: "센서 방향에 따른 읽기 편차. 왕복 측선마다 부호가 바뀌어 격자에 줄무늬가 된다", color: C.accent3 },
    { head: "고도 변화", body: "지형 추종 비행은 고도가 수십 m 변하고, 같은 이상이 다른 진폭으로 기록된다", color: C.accent4 },
  ], { y: 5.2, h: 1.7, headSize: 14, bodySize: 12.5 });
}
{
  const s = content("드론 자료 처리에서 반복되는 문제 (1/2) — 자료");
  cards(s, [
    { head: "줄무늬의 원인은 취득 단계", body: "헤딩 오차, 센서 흔들림, 측선 사이를 옮겨 가는 이동 구간은 자료를 얻는 순간에 생긴다.\n\n격자를 만든 뒤에 다듬으면 지도는 매끈해져도 원인은 자료에 남는다.", color: C.accent1 },
    { head: "현장 기준국이 없는 탐사", body: "소규모 드론 탐사는 지상 기준국을 두지 못하는 경우가 많다.\n\n일변화 보정에 쓸 자료를 관측소에서 가져와야 하고, 그 자료가 믿을 만한지도 확인해야 한다.", color: C.accent3 },
    { head: "지형을 따라 나는 비행", body: "센서 고도가 수십 m 변하고, GPS 고도 자체에도 수 m~십수 m의 오차가 있다.\n\n고도를 무시하면 같은 이상이 다른 진폭으로 기록되고, 역산의 깊이도 틀어진다.", color: C.accent4 },
  ], { y: 1.6, h: 3.7, headSize: 16, bodySize: 16 });
  keyline(s, "세 가지 모두 격자를 만들기 전에, 자료 단계에서 다뤄야 한다.", 5.65);
}
{
  const s = content("드론 자료 처리에서 반복되는 문제 (2/2) — 작업");
  cards(s, [
    { head: "짧은 측선과 잦은 선회", body: "수십~수백 개의 측선, 이착륙·선회·이동 구간, 재비행을 가려내고 합치는 일이 탐사마다 되풀이된다.\n\n손으로 하면 시간이 들고, 사람마다 결과가 달라진다.", color: C.accent2 },
    { head: "단계마다 다른 도구", body: "정리·보정·격자·해석·보고서를 여러 도구로 옮겨 가며 하면, 어떤 값으로 무엇을 했는지 놓치기 쉽다.\n\n판단의 근거가 결과와 함께 남아야 한다.", color: C.accent6 },
    { head: "현장에서의 판단", body: "탐사 현장에서 결과를 보고 재비행 여부를 정하려면, 인터넷이 없어도 적재부터 지도까지 한 자리에서 돌아야 한다.\n\n격자에서 끝나지 않고 해석·납품까지 이어져야 한다.", color: C.accent5 },
  ], { y: 1.6, h: 3.7, headSize: 16, bodySize: 16 });
  keyline(s, "그래서 한 프로그램 안에서, 근거를 남기며, 현장에서 돌아야 한다.", 5.65);
}
{
  const s = content("DroneMag Studio의 설계 목표 (1/2)");
  bullets(s, [
    { text: "하나의 웹 화면에서 적재부터 해석·보고서까지", bold: true },
    { text: "값을 바꾸면 지도에 바로 반영, 각 단계의 판단 근거를 화면에 표시", sub: true },
    { text: "드론 고유 단계를 내장", bold: true },
    { text: "이동 구간 자동 제외, 스웨이 검출, 헤딩 효과 캘리브레이션, 센서 고도 보정, 비행 고도 정규화, 관측소 기준국", sub: true },
    { text: "자동 판단 + 사람의 수정", bold: true },
    { text: "측선 자동 판별을 지도에서 영역이나 측점 클릭으로 고치고, 인공구조물 이상을 골라 제거", sub: true },
  ], { w: 6.6, h: 5.2, fontSize: 16 });
  picture(s, "ui_grid.png", 7.6, 1.45, 5.13, 2.45, "DroneMag Studio 화면 (가사도 자기이상)");
  picture(s, "ui_restored.png", 7.6, 4.3, 5.13, 2.45, "측선을 지도에서 확인하고 고치는 화면");
  notes(s, "ui_grid.png은 2026-12-25 화면이다(가사도 41편, 격자 10 m).");
}
{
  const s = content("DroneMag Studio의 설계 목표 (2/2) — 재현성과 로컬 실행");
  bullets(s, [
    { text: "재현 가능한 처리", bold: true },
    { text: "기본값의 근거를 매뉴얼에 남기고, 처리 보고서와 프로젝트 저장·복원으로 같은 결과를 다시 만든다", sub: true },
    { text: "설치 한 번, 로컬 실행", bold: true },
    { text: "측정 자료의 처리·격자·해석은 사용자 PC 안에서 계산한다", sub: true },
    { text: "외부와 통신하는 경로는 오른쪽 네 가지", bold: true },
    { text: "미리 받아 두면 인터넷이 없는 현장에서도 쓸 수 있는 배경지도는 Esri 위성영상과 KIGAM 지질도다", sub: true },
  ], { w: 5.5, h: 5.2, fontSize: 15 });
  const bx = 6.5, bw = 6.23;
  s.addShape(pres.ShapeType.roundRect, { x: bx, y: 1.45, w: 1.75, h: 5.3, fill: { color: C.accent2 }, line: { color: C.accent2 }, rectRadius: 0.1, objectName: "PC" });
  s.addText([{ text: "사용자 PC", options: { bold: true, fontSize: 15, breakLine: true } }, { text: "적재·처리\n격자·해석\n보고서\n프로젝트 저장", options: { fontSize: 12.5 } }], { x: bx + 0.08, y: 1.45, w: 1.59, h: 5.3, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: "PC 글" });
  const ext = [
    ["관측소 자료 내려받기", "INTERMAGNET(BGS GIN)에 관측소 코드와 날짜를 보내고 시계열을 받는다", C.accent4],
    ["배경지도·지질도 타일", "Esri·KIGAM 등 지도 서버에 타일(지도 범위)을 요청한다", C.accent4],
    ["지질 단위·구조물 조회", "KIGAM WFS, OSM Overpass에 조사 범위를 보내고 도형을 받는다", C.accent4],
    ["대화 도우미 (선택)", "API 키를 넣었을 때만. 질문·대화 이력·도구가 조회한 값이 외부 API로 나간다. 측점 자료 전체는 보내지 않는다", C.accent1],
  ];
  ext.forEach(([head, body, color], i) => {
    const y = 1.45 + i * 1.35, x = bx + 2.35, w = bw - 2.35;
    s.addShape(pres.ShapeType.line, { x: bx + 1.75, y: y + 0.6, w: 0.6, h: 0, line: { color: C.accent5, width: 2, beginArrowType: "triangle", endArrowType: "triangle" }, objectName: `연결 ${i + 1}` });
    s.addShape(pres.ShapeType.roundRect, { x, y, w, h: 1.2, fill: { color: C.background2 }, line: { color, width: 1.5 }, rectRadius: 0.08, objectName: `외부 ${i + 1}` });
    s.addText([{ text: head, options: { bold: true, fontSize: 13.5, color: C.text1, breakLine: true } }, { text: body, options: { fontSize: 12 } }], { x: x + 0.12, y: y + 0.04, w: w - 0.24, h: 1.12, color: C.text2, valign: "middle", isTextBox: true, margin: 0, objectName: `외부 글 ${i + 1}` });
  });
  notes(s, "외부 연결은 코드에서 확인한 것: magcore/intermagnet.py(BGS GIN), magcore/tile_cache.py(Esri, KIGAM WMS), magcore/geology_stats.py(KIGAM WFS), magcore/osm_structures.py(Overpass), backend/app/chat.py(Claude API). 온라인 배경지도(OSM·Google 등)는 브라우저가 직접 받는다. 오프라인 미리 받기는 Esri 위성과 KIGAM 지질도만 된다.");
}
{
  const tr = A.transit || {}, gtr = G.transit || {};
  const s = content("기존 처리 흐름과 무엇이 다른가");
  const rows = [
    [headCell("되풀이되는 일"), headCell("DroneMag Studio가 하는 일"), headCell("이 발표의 사례")],
    ["이동·선회 구간 가려내기", "속도와 방위로 이동 구간을 자동 제외, 지도에서 측점을 눌러 구간 선택", `안동 ${n(tr.n_removed)}구간 ${n(tr.length_removed_m / 1000, 1)} km, 가사도 ${n(gtr.n_removed)}구간 ${n(gtr.length_removed_m / 1000, 1)} km`],
    ["현장 기준국이 없을 때", "청양 관측소 폴더 입력·비행일 내려받기, F와 X·Y·Z 대조, 주변 관측소 합성", "가사도 거칠기 2.53 → 1.80 nT"],
    ["고도 다루기", "센서 GPS 고도 보정(m)과 비행 고도 정규화(nT)를 나누어 처리", `가사도 GPS 고도 편향 +${n(gsh.model && gsh.model.mean_m, 1)} m`],
    ["격자를 어디까지 믿을지", "자료 공백 규칙, 신뢰도 레이어를 파생 격자와 오일러 해까지 전파", "안동 신뢰도 지도"],
    ["판단 근거 남기기", "단계마다 수치와 경고, 그림 포함 보고서, 품질 인증서", "안동 보고서 PDF"],
    ["기존 업무와 잇기", "GeoTIFF·Geosoft XYZ·GeoPackage·Shapefile, 내보내기 좌표계 선택", "Geosoft XYZ 예"],
  ];
  s.addTable(rows, { x: M, y: 1.45, w: CW, colW: [2.6, 6.0, 3.53], fontSize: 13, color: C.text2, border: { type: "solid", color: "D9DEE5", pt: 0.75 }, rowH: 0.62, valign: "middle", objectName: "차이표" });
  keyline(s, "다른 프로그램에 이 기능이 없다는 뜻이 아니다. 이 프로그램이 자동으로 하는 일과 근거로 남기는 것을, 이 저장소에서 확인되는 범위로 적었다.", 6.05, { fontSize: 13.5, color: C.text2, h: 0.7 });
  notes(s, "상용 제품과의 기능 비교는 하지 않았다(검증하지 않은 내용은 말하지 않는다). 각 줄의 수치는 뒤 슬라이드에서 그림과 함께 나온다.");
}

// ============================================================ 3. 개발 내용
section("3. DroneMag Studio 개발 내용");
sectionSlide("3. DroneMag Studio 개발 내용", "구조, 작업 흐름, 정리·보정, 격자와 신뢰도, 해석, 납품");
{
  const s = content("프로그램 구조");
  const box = (x, y, w, h, head, body, color) => {
    s.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color }, line: { color }, rectRadius: 0.1, objectName: head });
    s.addText([{ text: head, options: { bold: true, fontSize: 15, breakLine: true } }, { text: body, options: { fontSize: 14 } }], { x: x + 0.15, y: y + 0.1, w: w - 0.3, h: h - 0.2, color: C.background1, valign: "top", isTextBox: true, margin: 0, objectName: head + " 글" });
  };
  box(M, 1.5, 3.8, 2.3, "프런트엔드 (React + Leaflet)", "작업 패널, 캔버스 지도, 격자 오버레이·등고선·힐쉐이드, 측선 편집, 3D 역산 뷰, 참조 레이어, 대화 도우미", C.accent2);
  box(4.77, 1.5, 3.8, 2.3, "백엔드 (FastAPI)", "프로젝트 상태 관리, 처리 파이프라인 호출, GeoTIFF·CSV·보고서 내보내기, 자동 저장, 관측소·지질도 서버 연계", C.accent4);
  box(8.93, 1.5, 3.8, 2.3, "magcore (Python 라이브러리)", `처리·해석 알고리듬 ${n(COUNTS.magcoreModules)}개 모듈, 약 ${n(Math.round(COUNTS.magcoreLines / 100) * 100)}줄 (${COUNTS.date} 기준). DroneMag Studio와 MineMag이 함께 쓴다`, C.accent1);
  s.addShape(pres.ShapeType.line, { x: 4.4, y: 2.65, w: 0.37, h: 0, line: { color: C.accent5, width: 2, endArrowType: "triangle" }, objectName: "화살표 1" });
  s.addShape(pres.ShapeType.line, { x: 8.57, y: 2.65, w: 0.36, h: 0, line: { color: C.accent5, width: 2, endArrowType: "triangle" }, objectName: "화살표 2" });
  bullets(s, [
    "실행: run.bat 하나로 가상환경 준비·빌드·서버 실행·브라우저 열기. 설치본(Inno Setup)도 만들 수 있다",
    `자동 시험: 커밋 ${COUNTS.commit} 기준 백엔드 ${n(COUNTS.passedBackend)}건, 프런트엔드 ${n(COUNTS.passedFrontend)}건, MineMag ${n(COUNTS.passedMinemag)}건 통과`,
    "기술 매뉴얼(이론·단계별 상세·기본값 근거·한계)과 처리 보고서를 함께 유지",
    "입력: MagArrow CSV(사전 보정 MagComp 열 우선 인식)·Log_Drone 2센서·일반 CSV, 기준국 기록, GeoTIFF·KML/KMZ·GeoJSON·CSV 참조 레이어, 대용량 정사영상",
  ], { y: 4.15, h: 2.75, fontSize: 14 });
}
{
  const s = content("작업 흐름 — 다섯 묶음");
  const groups = [
    ["입력", "드론 비행 파일\n기준국·관측소 자료\nDEM·DSM\n참조 레이어", C.accent5],
    ["정리·보정", "스파이크·필터\n측선 판별·이동 구간\n일변화·IGRF\n헤딩·레벨링\n센서 고도·고도 정규화", C.accent4],
    ["격자", "그리딩·자료 공백 규칙\n신뢰도 레이어\nRTP·미분·해석신호\n등고선·힐쉐이드", C.accent2],
    ["해석", "심도 추정·오일러\n3차원 역산\n구조·표적 탐지\n인공구조물 이상 제거", C.accent1],
    ["납품", "그림 포함 보고서\n품질 인증서\nGeoTIFF·Geosoft XYZ\nGeoPackage\n프로젝트 저장", C.accent3],
  ];
  const gw = 2.2, gg = 0.28, gy = 1.4, gh = 2.5;
  groups.forEach(([head, body, color], i) => {
    const x = M + i * (gw + gg);
    s.addShape(pres.ShapeType.roundRect, { x, y: gy, w: gw, h: gh, fill: { color }, line: { color }, rectRadius: 0.08, objectName: `묶음 ${i + 1}` });
    s.addText([{ text: head, options: { bold: true, fontSize: 17, breakLine: true } }, { text: body, options: { fontSize: 13 } }], { x: x + 0.1, y: gy + 0.08, w: gw - 0.2, h: gh - 0.16, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: `묶음 글 ${i + 1}` });
    if (i < groups.length - 1) s.addShape(pres.ShapeType.line, { x: x + gw + 0.02, y: gy + gh / 2, w: gg - 0.04, h: 0, line: { color: C.accent5, width: 2, endArrowType: "triangle" }, objectName: `묶음 화살표 ${i + 1}` });
  });
  picture(s, "ui_grid.png", M, 4.1, 5.6, 2.55, "화면: 왼쪽 작업 패널, 가운데 지도");
  bullets(s, [
    "앞 묶음의 결과가 바뀌면 뒤 묶음의 결과는 다시 만들어야 한다",
    "묶음마다 수치와 경고를 보여 주고, 그대로 보고서에 들어간다",
    "어느 단계에서든 프로젝트를 저장하고 나중에 이어서 할 수 있다",
  ], { x: 6.6, y: 4.2, w: 6.13, h: 2.7, fontSize: 15 });
  notes(s, "ui_grid.png은 2026-12-25 화면이다. 오른쪽 맨 위가 현재 결과 · 범례이고, 패널 번호는 기술 매뉴얼 10장의 표와 같다.");
}
{
  const d = A.drone || {};
  const s = content("자료 적재 — 여러 비행 파일을 하나로");
  bullets(s, [
    { text: "형식 자동 인식", bold: true },
    { text: "MagArrow 10 Hz CSV(끝 쉼표, 사전 보정 MagComp 열), Log_Drone 2센서, 일반 CSV", sub: true },
    { text: "여러 비행 파일을 시간순으로 합치고 중복 시각·비정상 좌표를 제거", bold: true },
    { text: "GPS–자력계 시간 지연", bold: true },
    { text: "사용자가 넣은 지연(초)만큼 궤적을 시간축에서 옮긴다. 지연을 자동으로 추정하지는 않는다", sub: true },
    { text: "기준국 시계 오프셋도 사용자가 넣는 값", bold: true },
    { text: "표본율·속도·고도 QC, 기준국 기록의 공백·스파이크 검사", bold: true },
  ], { w: 6.2, h: 5.3, fontSize: 15 });
  picture(s, "andong_lines.png", 7.1, 1.4, 5.63, 5.0, `안동: 비행 파일 ${n(A.n_files)}개, ${n(d.n_points)}점 → 측선 ${n(AP.n_lines)}개`);
}
{
  const s = content("잡음 QC — 측선별 4차 차분");
  picture(s, "andong_noise_qc.png", M, 1.35, CW, 3.45, "안동: 측선별 정규화 4차 차분 RMS (세로축은 로그)");
  bullets(s, [
    "4차·8차 정규화 차분의 RMS로 측선마다 고주파 잡음을 잰다",
    "표시 기준은 그 탐사의 측선 RMS 중앙값의 3배다(상대 기준). 0.1 nT는 10 Hz 자료의 참고값이고 판정에는 쓰지 않는다",
    `안동: 전체 RMS ${n(nq.overall_rms_4th_diff_nt, 3)} nT, 표시된 측선 ${n(nq.n_lines_flagged)}개(${n(AP.n_lines)}개 중)`,
    `함께 보는 지표: 반복 비행 재현성, 줄무늬 비율(안동 ${n((AP.striping || {}).stripe_ratio_pct, 2)} %)`,
  ], { y: 5.2, h: 1.8, fontSize: 13.5 });
  notes(s, "판정 규칙은 magcore/noise_qc.py: rms_4th > 3.0 x median. 참고값은 표본율에 따라 달라진다(10 Hz에서 0.1 nT).");
}
{
  const pf = A.profile || {};
  const s = content("전처리와 측선 정리");
  bullets(s, [
    { text: "스파이크 제거: 이동 중앙값 + MAD(강건 통계)", bold: true },
    { text: `안동: ${n((AP.despike || {}).pct_spikes_removed, 1)} % (${n((AP.despike || {}).n_spikes_removed)}점) 제거`, sub: true },
    { text: "저역통과: Butterworth 영위상(기본 1 Hz), Savitzky–Golay, 이동평균", bold: true },
    { text: "측선 자동 판별: 주 방향 기준 분류, 이착륙·선회·이동 구간 제외, 짧은 조각 정리", bold: true },
    { text: `안동: 측선 ${n(AP.n_lines)}개, 자동 제외 ${n(AP.n_excluded_auto)}점(전체의 ${n(AP.n_excluded_auto / AP.n_points * 100, 0)} %)`, sub: true },
    { text: "지도에서 수동 편집: 영역을 그려 제외·복원, 측점을 눌러 구간 선택", bold: true },
    { text: "스웨이 검출: IMU 자이로·가속도로 센서가 흔들린 구간을 찾아 제외", bold: true },
  ], { w: 5.2, h: 5.3, fontSize: 14 });
  picture(s, "andong_profile.png", 6.0, 1.6, 6.73, 3.6, `안동 ${n(pf.line_id)}번 측선의 원시값과 처리 결과(각자 중앙값 기준), 아래는 처리로 바뀐 양(폭 ${n(pf.change_p2p_nt, 0)} nT)`, { captionH: 0.55 });
  notes(s, "프로파일의 원시값은 mag_raw(센서가 기록한 값), 처리 결과는 자기이상이다. 둘의 차에서 IGRF 수준을 뺀 것이 아래 칸으로, 일변화·레벨링이 옮긴 양이다.");
}
{
  const tr = A.transit || {}, gtr = G.transit || {}, gno = G.compare_transit_exclusion_off || {};
  const s = content("이동 구간 자동 제외와 측점 클릭 구간 선택");
  picture(s, "andong_transit.png", M, 1.35, 6.3, 5.55);
  stat(s, 7.2, 1.45, 2.65, `${n(noTransit.n_lines)} → ${n(AP.n_lines)}`, "안동 측선 수", C.accent2, { h: 1.35 });
  stat(s, 10.08, 1.45, 2.65, `${n(noTransit.noise_rms_4th_diff_nt, 3)} → ${n(nq.overall_rms_4th_diff_nt, 3)}`, "전체 4차 차분 RMS (nT)", C.accent1, { h: 1.35, fontSize: 26 });
  bullets(s, [
    "측선 사이를 옮겨 가는 구간은 측선 방향과 비슷해서 측선으로 잘못 잡힌다",
    "순항 속도의 1.1배보다 빠르거나 측선 방향에서 5° 넘게 벗어난 구간을 자동으로 뺀다",
    `안동: ${n(tr.n_removed)}구간 ${n(tr.length_removed_m / 1000, 2)} km 제외. 잡음 표시 측선 ${n(noTransit.n_lines_flagged)} → ${n(nq.n_lines_flagged)}개, 레벨링 뒤 거칠기 ${n(noTransit.roughness_after_nt, 1)} → ${n(sl.roughness_after_nt, 1)} nT`,
    `가사도: ${n(gtr.n_removed)}구간 ${n(gtr.length_removed_m / 1000, 1)} km 제외, 측선 ${n(gno.n_lines)} → ${n(gp.n_lines)}개`,
    "자동 판정이 틀린 곳은 지도에서 측점 하나를 눌러 그 구간 전체를 선택하고 제외·복원한다",
  ], { x: 7.2, y: 3.0, w: 5.53, h: 3.95, fontSize: 13.5 });
  notes(s, "제외 전 수치는 같은 자료를 이동 구간 제외만 끄고 다시 처리한 값(andong_summary.json의 compare_transit_exclusion_off).");
}
{
  const s = content("기준국 — 현장 기준국이 없을 때 무엇을 쓸 것인가");
  const opts = [
    ["현장 기준국", "탐사지 가까이에 둔 자력계.\n국소 변동까지 잡는다.\n있으면 이것을 쓴다", C.accent4],
    ["청양(CYG) 관측소 단독", "국내 탐사의 기본.\n폴더째 올리거나 비행일을 내려받는다", C.accent1],
    ["주변 관측소 합성", "청양 자료가 없는 날이나 국외.\nINTERMAGNET 관측소 여럿을 거리 가중으로 섞는다", C.accent2],
    ["보정 없이 진행", "시간 변화가 없다고 가정.\n결과에 그 사실이 표시된다", C.accent5],
  ];
  const ow = 2.75, og = 0.376, oy = 1.6, oh = 2.5;
  opts.forEach(([head, body, color], i) => {
    const x = M + i * (ow + og);
    s.addShape(pres.ShapeType.roundRect, { x, y: oy, w: ow, h: oh, fill: { color }, line: { color }, rectRadius: 0.08, objectName: `선택 ${i + 1}` });
    s.addText([{ text: `${i + 1}  ${head}`, options: { bold: true, fontSize: 15, breakLine: true } }, { text: body, options: { fontSize: 13 } }], { x: x + 0.14, y: oy + 0.1, w: ow - 0.28, h: oh - 0.2, color: C.background1, valign: "middle", isTextBox: true, margin: 0, objectName: `선택 글 ${i + 1}` });
    if (i < opts.length - 1) s.addShape(pres.ShapeType.line, { x: x + ow + 0.03, y: oy + oh / 2, w: og - 0.06, h: 0, line: { color: C.accent5, width: 2, endArrowType: "triangle" }, objectName: `선택 화살표 ${i + 1}` });
  });
  bullets(s, [
    "왼쪽 것이 없으면 오른쪽으로 간다. 원격 관측소는 광역 일변화만 보정하고 탐사지 주변의 국소 변동은 잡지 못한다 — 현장 기준국이 여전히 가장 좋다",
    "관측소 기록(1분값)에는 현장 기준국용 QC(스파이크 제거, 양 끝 자르기)를 적용하지 않는다",
    "기준국 기록이 비행 시간을 얼마나 덮는지, 덮지 못해 바깥으로 늘려 쓴 점이 몇 개인지 보고한다",
  ], { y: 4.5, h: 2.4, fontSize: 14.5 });
  notes(s, "선택 순서는 매뉴얼 3.7절. 청양 단독이 국내 기본이 된 근거는 다음다음 슬라이드의 가사도 실측.");
}
{
  const fx = G.cheongyang_f_vs_xyz || {};
  const s = content("청양 관측소 단독 기준국 — 입력과 검사");
  picture(s, "gasado_cyg_fxyz.png", M, 1.35, 7.5, 4.3, "청양 1분값: 스칼라 F와 X·Y·Z로 계산한 총자력 (가사도 탐사 4일)");
  bullets(s, [
    { text: "IAGA-2002 파일(.min, .sec)을 폴더째 올린다", bold: true },
    { text: "비행일을 알아서 내려받을 수도 있다", bold: true },
    { text: "F와 X·Y·Z 대조", bold: true },
    { text: `그날의 F − F(XYZ)가 95번째 백분위로 1 nT를 넘으면 X·Y·Z 총자력을 쓴다. 2026-11-11은 ${n((fx["20261111"] || {}).p95_abs_deviation_nt, 1)} nT, 나머지 날은 ${n((fx["20261112"] || {}).p95_abs_deviation_nt, 2)}~${n((fx["20261110"] || {}).p95_abs_deviation_nt, 2)} nT`, sub: true },
    { text: "F가 빠진 시각은 X·Y·Z로 채운다", bold: true },
    { text: "비행일을 덮는지 날짜별로 확인", bold: true },
    { text: "쓴 기준국 시계열을 CSV로 내보낸다", bold: true },
  ], { x: 8.4, y: 1.45, w: 4.33, h: 5.4, fontSize: 13.5 });
  keyline(s, "스칼라 자력계가 흔들린 날을 그대로 쓰면 그 흔들림이 탐사 자료에 들어간다.", 5.95, { w: 7.5, fontSize: 14, h: 0.6 });
  notes(s, "그림은 GaSaDo/base_CYG의 파일 4개에서 직접 계산. 판정 규칙(95 % > 1 nT → XYZ)은 매뉴얼 3.7.2절.");
}
{
  const s = content("청양 단독이 주변 관측소 합성보다 나았다 — 가사도 실측");
  picture(s, "gasado_base_compare.png", M, 1.35, 8.2, 3.6, "매뉴얼 3.7.2절의 표를 그린 것");
  bullets(s, [
    `가사도는 청양에서 ${n((G.cheongyang || {}).distance_from_survey_km)} km 떨어져 있다`,
    "같은 자료에 기준국만 바꿔 처리하고, 통계 레벨링 전의 인접 측선 간 거칠기를 비교했다",
    "기준국 없음 2.53 → 청양 단독 1.80 nT. 먼 관측소를 섞은 합성은 2.10 nT로 청양 단독보다 나빴다",
    `이번 재처리에서도 같은 값이 나왔다: 없음 ${n((G.base_table_check_this_run || {})["기준국 없음"], 2)}, 청양 ${n((G.base_table_check_this_run || {})["청양 단독"], 2)} nT`,
  ], { x: 9.1, y: 1.45, w: 3.63, h: 5.4, fontSize: 13.5 });
  keyline(s, "한계: 222 km 밖의 관측소는 탐사지의 국소 변동을 모른다. 거칠기가 1.80 nT에서 더 내려가지 않는 이유의 하나다.", 5.1, { w: 8.2, h: 0.9, fontSize: 14.5 });
  notes(s, "표의 값은 매뉴얼 3.7.2절(가사도, 기준국 QC 없이). 이 발표용 재처리(make_figures_gasado.py)는 '기준국 없음'과 '청양 단독' 두 경우만 다시 돌렸다.");
}
{
  const st = (A.intermagnet && A.intermagnet.stations) || [];
  const names = { CYG: "청양", KNY: "가노야", KAK: "가키오카", MMB: "메만베쓰" };
  const stText = st.map((x) => `${names[x.iaga_code] || x.station_name}(${x.iaga_code}) ${n(x.distance_km)} km`).join(" · ");
  const diff = (A.cheongyang_only || {}).base_difference_during_survey_nt || {};
  const s = content("주변 관측소 합성 — 청양 자료가 없을 때");
  picture(s, "andong_base.png", M, 1.35, CW, 3.55, "안동 탐사 이틀의 기준국 시계열: 4관측소 합성(이 사례에 쓴 것)과 청양 단독");
  bullets(s, [
    "방위가 한쪽으로 몰리지 않게 가까운 관측소를 고르고, 탐사 전 기간을 관측소마다 하나로 이어 받아 거리 가중(IDW)으로 섞는다",
    `안동: ${stText}`,
    "빠진 날은 앞뒤 날의 값에 맞춘 경사로 잇고, 관측소가 들고 날 때 단차가 생기지 않게 가장 가까운 관측소에 수준을 맞춘다",
    `안동에서는 합성과 청양 단독의 차가 비행 시간 동안 rms ${n(diff.rms, 2)} nT, 최대 ${n(diff.max_abs, 1)} nT였다`,
  ], { y: 5.3, h: 1.7, fontSize: 13 });
  notes(s, "MMB는 메만베쓰(Memambetsu). 합성 절차는 매뉴얼 3.7.3절.");
}
{
  const s = content("드론 전용 보정 (1) — 헤딩 효과를 원자료에서 고친다");
  picture(s, "gasado_heading.png", M, 1.35, 7.4, 4.5, "가사도 자기이상 격자: 헤딩 효과 보상 전(좌)과 후(우), 측선 간 레벨링 없이");
  bullets(s, [
    { text: "헤딩 효과: 센서 방향에 따른 읽기 편차", bold: true },
    { text: "캘리브레이션 비행이나 선회 구간에서 추정해 원자료 단계에서 보상한다. 미리 보상한 값(MagComp 열)이 있으면 그것을 쓴다", sub: true },
    { text: "헤딩 레벨링: 왕복 측선의 방향 오프셋을 잰다", bold: true },
    { text: "오프셋이 구역별 산포보다 작으면 헤딩 효과로 보지 않고 적용하지 않는다", sub: true },
    { text: `가사도: 보상 전 오프셋 ${n(ghead.raw_offset_nt, 1)} nT → 보상 후 ${n(ghead.compensated_offset_nt, 1)} nT. 레벨링 전 거칠기 ${n(ghead.raw_roughness_before_leveling_nt, 1)} → ${n(ghead.compensated_roughness_before_leveling_nt, 2)} nT`, bold: true },
    { text: `안동: 오프셋 ${n(hc.offset_nt, 1)} nT, 산포 ${n(hc.offset_spread_nt, 1)} nT → 적용하지 않음`, bold: true },
  ], { x: 8.25, y: 1.45, w: 4.48, h: 5.45, fontSize: 13.5 });
  keyline(s, "원인이 있는 자리(격자 전)에서 고친다. 마이크로레벨링은 마지막 보조 수단이다.", 6.25, { w: 7.4, fontSize: 13.5 });
  notes(s, "가사도의 '보상 전'은 GaSaDo의 원본 파일, '보상 후'는 GaSaDo/compensated의 파일(사전 보정 MagComp 열)을 같은 설정으로 처리한 것이다. 보상 자체는 이 프로그램 밖에서 한 것일 수 있다.");
}
{
  const v0 = (gsh.validation || [])[0] || {}, v5 = (gsh.validation || [])[1] || {}, ce = gsh.check_error_m || {}, agl = gsh.height_above_terrain_m || {};
  const s = content("드론 전용 보정 (2) — 센서 고도: GPS 고도 오차를 고친다 (m)");
  picture(s, "gasado_sensor_height.png", M, 1.35, CW, 3.75, "가사도: 이륙 전·착륙 후 지상 검사에서 잰 GPS 고도 오차(좌), 검사 하나를 빼고 예측했을 때 남는 오차(우)");
  bullets(s, [
    "센서가 땅에 놓여 있는 이륙 전·착륙 후에 GPS 고도와 지형 자료(DSM)의 표고를 비교하면 그 순간의 GPS 고도 오차를 안다",
    `가사도: 검사 ${n(gsh.n_checks)}개 중 ${n(gsh.n_checks_used)}개 사용, 평균 편향 +${n((gsh.model || {}).mean_m, 1)} m, 범위 ${n(ce.min, 0)} ~ +${n(ce.max, 0)} m, 상관 시간 ${n((gsh.model || {}).tau_min, 0)}분`,
    `검사 사이는 시간에 따라 보간한다(크리깅). 남는 오차 ${n(v0.rms_uncorrected_m, 1)} → ${n(v0.rms_kriged_m, 1)} m, 5분 이상 떨어진 검사만 쓰면 ${n(v5.rms_kriged_m, 1)} m`,
    `측선 위 대지 고도의 중앙값이 ${n(agl.before_median, 1)} → ${n(agl.after_median, 1)} m가 됐다. 보정 뒤 불확실도(중앙값 ${n((gsh.sigma_on_lines_m || {}).median, 1)} m)를 측점마다 남긴다`,
  ], { y: 5.5, h: 1.5, fontSize: 12.5 });
  notes(s, "이 보정이 고치는 것은 센서의 높이(m)다. 자기장 값은 바꾸지 않는다. 다음 슬라이드의 고도 정규화(nT)와 다른 일이다. 순서는 센서 고도 보정이 먼저.");
}
{
  const s = content("드론 전용 보정 (3) — 고도 정규화: 값을 한 고도로 옮긴다 (nT)");
  picture(s, "method_height_norm.png", M, 1.35, CW, 3.75, "합성 시험(참값을 아는 경우): 센서 고도(좌), 정규화 전 기준 고도 참값과의 차(중), 정규화 후(우)");
  bullets(s, [
    "격자·FFT 변환·오일러는 측점이 한 수평면에 있다고 가정한다. 지형을 따라 난 자료는 그렇지 않다",
    "측점의 실제 3차원 위치에서 등가 쌍극자층 세 개(깊은 것부터)를 맞추고, 같은 층을 기준 고도에서 계산해 그 차만큼 옮긴다",
    `합성 시험: 기준 고도 참값과의 차가 rms ${n(MS.rms_error_before_nt, 2)} → ${n(MS.rms_error_after_nt, 2)} nT(${n(MS.ratio * 100, 0)} %). 실자료에는 참값이 없어 층이 자료를 맞춘 정도(맞춤 오차)만 보고한다`,
    `해남 ${MANUAL.haenamPoints} 점은 ${MANUAL.haenamBlocks} 블록으로 줄여 32코어에서 1~2분. 센서 고도 보정을 할 것이면 정규화보다 먼저 한다`,
  ], { y: 5.5, h: 1.5, fontSize: 12.5 });
  notes(s, "합성 시험은 backend/tests/synthetic_hill_survey.py(측선 50 m, 대지 고도 50 m, 기복 ±30 m, 잡음 0.3 nT)로, test_height_normalization.py가 재는 것과 같다. 해남 규모와 시간은 매뉴얼 3.14절. 이전 판의 '47.6 nT → 4.9 nT, 83초'는 자료의 표준편차와 층의 맞춤 오차였고 보정 정확도가 아니어서 뺐다.");
}
{
  const s = content("레벨링 — 측선 사이의 수준 차를 없앤다");
  picture(s, "andong_leveling.png", M, 1.35, CW, 3.7, "안동: 통계 레벨링 전(좌)·후(중)의 격자와 그 차(우, 색 범위가 다르다)");
  bullets(s, [
    "교차점(타이라인) 레벨링: 타이라인이 있을 때 교차점의 차를 최소화한다",
    `통계 레벨링: 이웃 측선 사이의 저주파 차를 추세창으로 없앤다. 타이라인이 없는 드론 탐사의 기본. 안동은 추세창 ${n(sl.trend_window_lines)}측선, 거칠기 ${n(sl.roughness_before_nt, 1)} → ${n(sl.roughness_after_nt, 1)} nT, 가장 많이 옮긴 측선 ${n(sl.max_shift_nt, 1)} nT`,
    "비행 간·블록 간 수준 맞춤: 재비행 구간이나 블록이 겹치는 곳의 차로 수준을 맞춘다",
    "마이크로레벨링: 격자에서 측선 방향 줄무늬를 골라 누른다. 앞의 방법으로 남은 것에만 쓴다",
  ], { y: 5.45, h: 1.55, fontSize: 12.5 });
}
{
  const gs = A.grid_settings || {}, gr = (A.grids || {}).grid || {};
  const s = content("그리딩");
  bullets(s, [
    { text: "기본 보간은 선형(linear)", bold: true },
    { text: "최근접·큐빅·스플라인·최소곡률·boxing 가운데 고를 수 있다", sub: true },
    { text: "측선 방향 평활", bold: true },
    { text: "측선 방향은 촘촘하고 횡방향은 성긴 표본 밀도 차를 맞춘다", sub: true },
    { text: "셀 크기 안내", bold: true },
    { text: "측선 간격의 1/4~1/5을 권한다. 그보다 촘촘하면 측선 사이에서 자료가 뒷받침하지 않는 디테일이 생길 수 있다고 알린다", sub: true },
    { text: "자료가 없는 곳은 비운다", bold: true },
    { text: "측점에서 먼 칸, 볼록 껍질 밖, 넓은 공백의 가운데(다음 장)", sub: true },
  ], { w: 5.9, h: 5.4, fontSize: 14.5 });
  picture(s, "andong_anomaly.png", 6.75, 1.4, 5.98, 4.85, `안동 자기이상 격자: 셀 ${n(gs.cell_size_m)} m, 선형 보간, 측선 방향 평활, 추세 제거 없음. 측선 간격 100 m에는 프로그램이 권하는 것보다 촘촘한 셀이다`, { captionH: 0.6 });
  notes(s, `안동 격자는 ${(gr.shape || []).join(" × ")} 셀. 프로그램의 안내: ${(A.grid_notes || {}).cell_size_guideline_warning || ""}`);
}
{
  const gr = G.gap_rule || {};
  const blank = Object.values(gr).filter((v) => v && typeof v === "object").map((v) => v.blank_width_m);
  const s = content("자료 공백 규칙 — 넓은 공백은 가운데부터 비운다");
  picture(s, "gasado_gap_rule.png", M, 1.35, CW, 3.85, "가사도 자료의 한 구역에서 측선을 일부러 뺀 실험(측선 간격 50 m). 회색이 비운 곳");
  bullets(s, [
    "격자는 측점에서 측선 간격의 1.2배까지 채운다. 그래서 간격의 2.4배보다 넓은 공백은 가운데가 남고, 그곳을 비운다",
    `측선 하나가 빠진 100 m 틈은 메우고, 셋이 빠진 200 m 틈은 가운데 ${n(Math.max(0, ...blank))} m를 비운다`,
    "자료로 둘러싸인 구멍에만 적용한다. 탐사 범위의 바깥쪽은 표시 경계가 자른다",
    `메운 곳도 똑같이 믿을 수는 없다. 신뢰도는 측선 사이 한가운데 ${MANUAL.confMidLine}, 측선 하나가 빠진 틈의 가운데 ${MANUAL.confMissingLine}`,
  ], { y: 5.6, h: 1.4, fontSize: 12.5 });
  notes(s, "규칙은 magcore/gridding.py의 _INTERIOR_FILL_FRACTION(1.2)과 _GAP_FILL_SPACINGS(1.0), 매뉴얼 3.11절. 그림은 프로그램의 격자 함수(grid_points)를 그대로 불러 그렸다.");
}
{
  const s = content("파생 격자와 변환");
  picture(s, "andong_derivatives.png", M, 1.35, 8.1, 5.3, "안동: RTP · 해석신호 · 총수평미분 · 1차 수직미분 · 틸트각 · 상향 연속 50 m");
  bullets(s, [
    { text: "변환 전 준비", bold: true },
    { text: "측선 간격이 정하는 해상도 한계로 저역통과하고, 가장자리는 등가 소스로 이어 붙여 테두리 왜곡을 줄인다", sub: true },
    { text: "제공하는 변환", bold: true },
    { text: "RTP·RTE, 1·2차 수직미분, 수평미분과 조합량(해석신호·총수평미분·틸트·θ), 상향 연속, 추세 제거, 마이크로레벨링", sub: true },
    { text: "하향 연속은 제공하지 않는다", bold: true },
    { text: "잡음을 키우는 변환이어서 넣지 않았다", sub: true },
  ], { x: 9.0, y: 1.45, w: 3.73, h: 5.4, fontSize: 14 });
  notes(s, "변환 목록은 backend/app/models.py의 TransformName. 하향 연속은 목록에 없고 magcore/transforms.py가 높이 0 이하를 거부한다.");
}
{
  const cf = A.confidence || {}, e = A.euler || {};
  const s = content("신뢰도 전파 — 격자에서 파생 격자와 오일러 해까지");
  picture(s, "andong_confidence.png", M, 1.35, CW, 3.2, "안동: 자기이상 격자의 신뢰도, RTP의 신뢰도, 오일러 해(신뢰도가 낮은 곳의 해를 따로 표시)");
  bullets(s, [
    "격자 신뢰도는 가장 가까운 측점까지의 거리로 만든 0~1의 지표다",
    "변환은 주변 칸의 값을 끌어다 쓰므로, 변환이 참조하는 범위만큼 신뢰도도 퍼뜨려 파생 격자의 신뢰도를 만든다",
    `안동(셀 ${n((cf.grid || {}).cell_size_m)} m): 신뢰도 0.5 미만인 칸이 자기이상 ${pct((cf.grid || {}).low_fraction)} % → RTP ${pct((cf.rtp || {}).low_fraction)} %, 1차 수직미분 ${pct((cf["1vd"] || {}).low_fraction)} %, 해석신호 ${pct((cf.as || {}).low_fraction)} %`,
    `오일러 해 ${n(e.n_solutions)}개 가운데 ${n(e.n_low_confidence)}개가 신뢰도 0.5 미만인 곳에 있다`,
  ], { y: 4.95, h: 1.55, fontSize: 13 });
  keyline(s, "신뢰도는 자료가 그 값을 얼마나 뒷받침하는지의 지표다. nT 단위의 오차 막대도, 정답일 확률도 아니다.", 6.5, { fontSize: 14 });
  notes(s, "수치는 이 발표용 재처리(셀 5 m, 격자 전체 기준)이다. 매뉴얼 4.9절의 안동 수치(셀 10 m)와는 조건이 달라 값이 다르다.");
}
{
  const s = content("해석 산출물");
  cards(s, [
    { head: "심도 추정", body: "방사평균 파워스펙트럼, 오일러 디컨볼루션(구조지수 선택, 창 이동, 불확실도 필터), 쌍극자 맞춤", color: C.accent2 },
    { head: "3차원 자화율 역산", body: "심도 가중 Tikhonov + IRLS, 지형을 반영한 활성 셀, 지질 단위별 참조 모델, 단면·볼륨 뷰", color: C.accent1 },
    { head: "구조 해석", body: "다중 스케일 경계, 선구조 추출, 접촉면 해석, 지질 단위별 이상 통계, 유망도 매핑", color: C.accent4 },
    { head: "근지표 표적 탐지", body: "국지 극값 후보 → 유도자화 쌍극자 비선형 맞춤 → 심도·모멘트·품질 등급", color: C.accent3 },
  ], { cols: 2, y: 1.5, h: 1.95, headSize: 16, bodySize: 14.5 });
  bullets(s, [
    "해석 결과는 지도 위에 겹쳐 보고, CSV·Shapefile·GeoJSON·GeoTIFF·메쉬(.npz)로 내보낸다",
    "대화 도우미(선택): 프로젝트의 실제 값을 도구로 조회해 답하는 해석 보조. 외부 API를 쓴다",
  ], { y: 5.95, h: 1.0, fontSize: 14 });
}
{
  const ds = ginv.data_support || {}, rc = ginv.remanence_check || {}, rr = ginv.regional_removal || {};
  const s = content("3차원 역산 — 2026년 11월 이후 더한 것");
  cards(s, [
    { head: "자화율 범위 제약", body: `자화율을 0~1 SI 안에서 푼다. 제약 없이 풀면 음의 자화율이 나와 자료를 맞추지 못했다.\n잔차: 가사도 ${MANUAL.invBoundsGasado[0]} → ${MANUAL.invBoundsGasado[1]} nT, 안동 ${MANUAL.invBoundsAndong[0]} → ${MANUAL.invBoundsAndong[1]} nT (매뉴얼 5.6절)`, color: C.accent1 },
    { head: "기본 수준 제거", body: `역산 전에 자료의 수준(상수)을 뺀다. 빼지 않으면 그 수준을 설명하려고 모델 전체에 자화율이 깔린다.\n가사도에서 뺀 수준 ${n(rr.level_nt, 0)} nT`, color: C.accent2 },
    { head: "자료 밖 여유 띠 3칸", body: `모델은 자료 바깥으로 ${n(ds.padding_cells)}칸 더 두되, 결과는 자료 아래 칸만 보여 준다.\n가사도: 모델의 ${pct(ds.padding_model_share, 0)} %가 여유 띠에 있다 → 가장자리는 조심해서 읽으라는 경고`, color: C.accent4 },
    { head: "잔류자화 확인", body: `역산은 유도자화만 가정한다. 가장 강한 이상 6곳을 방향이 자유로운 쌍극자로 맞춰 가정이 깨지는 곳을 알린다.\n가사도 ${n(rc.n_checked)}곳 중 ${n(rc.n_remanent)}곳, 안동 6곳 중 1곳(104°)`, color: C.accent3 },
  ], { cols: 2, y: 1.5, h: 2.55, headSize: 16, bodySize: 14.5 });
  notes(s, "가사도 수치는 이 발표용 재처리(make_figures_gasado.py, 5 m DTM, 가정 잡음 5 nT). 안동의 잔류자화 판정과 범위 제약 전후 잔차는 매뉴얼 5.6절.");
}
{
  const s = content("역산 결과를 읽는 법 — 맞춤과 검증은 다르다");
  picture(s, "gasado_inversion.png", M, 1.3, CW, 3.6, "가사도: 관측, 모델이 계산한 값, 잔차, 모델 자화율의 심도 평균. 빨간 원은 잔류자화 확인이 지목한 곳");
  bullets(s, [
    `잔차 rms ${n(ginv.rms_misfit_nt, 1)} nT는 가정한 잡음(${n(ginv.assumed_noise_nt)} nT)에 맞춰 푼 결과다. 모델이 자료를 설명한다는 뜻이지, 지하가 그렇다는 검증이 아니다`,
    "읽는 순서: ① 뺀 배경이 맞는가 ② 센서 고도를 보정했는가 ③ 잔류자화 경고가 있는가 ④ 자료 아래의 칸인가",
    `가사도 역산은 칸 ${n(ginv.cell_size_m)} m로 측선 간격 50 m보다 크다. 넓은 구역 전체를 한 번에 풀면 해상도가 낮아진다고 프로그램이 알린다`,
    "같은 자료를 맞추는 모델은 여럿이다. 시추·물성·지질도와 맞춰 보아야 해석이 된다",
  ], { y: 5.3, h: 1.7, fontSize: 13.5 });
  notes(s, `역산 조건: 관측 ${n(ginv.n_obs)}점, 활성 셀 ${n(ginv.n_active_cells)}개, ${n(ginv.n_layers)}층, 계산 ${n(ginv.seconds)}초. 자화율 그림은 자료 아래 칸의 두께 가중 평균이다.`);
}
{
  const s = content("지도, 참조 레이어, 현장 운용");
  picture(s, "ui_layers.png", M, 1.4, 7.4, 4.2, "KIGAM 1:5만 지질도 위에 자기이상 격자를 반투명으로 겹친 화면 (가사도)");
  bullets(s, [
    { text: "배경지도", bold: true },
    { text: "온라인: OSM·Esri·Google 위성", sub: true },
    { text: "오프라인으로 미리 받기: Esri 위성영상, KIGAM 지질도(1:5만·25만·100만, 단층)", sub: true },
    { text: "참조 레이어", bold: true },
    { text: "GeoTIFF 업로드, 대용량 GeoTIFF 경로 연동(요청한 타일만 읽기), 타일 폴더", sub: true },
    { text: "KML/KMZ·GeoJSON·CSV 점·선·면", sub: true },
    { text: "격자 표시: 컬러맵·스트레치, 힐쉐이드, 등고선", bold: true },
    { text: "프로젝트 저장·자동 저장·복구", bold: true },
  ], { x: 8.3, y: 1.45, w: 4.43, h: 5.4, fontSize: 13.5 });
  notes(s, "ui_layers.png은 2026-12-25 화면이다(지질도 불투명도 100 %, 격자 55 %). 오프라인 미리 받기 대상은 magcore/tile_cache.py의 Esri와 KIGAM뿐이다.");
}
{
  const rp = A.report || {}, qc = A.qc_certificate || {};
  const s = content("납품 (1) — 그림 포함 보고서와 품질 인증서");
  picture(s, "andong_report_pages.png", M, 1.35, 7.6, 5.2, "프로그램이 만든 안동 보고서 PDF의 쪽들(각 쪽의 위쪽)");
  bullets(s, [
    { text: "처리 보고서: Word · HTML · PDF", bold: true },
    { text: "처리한 값과 설정, 경고, 측선·자기이상·RTP·해석신호·1차 수직미분·신뢰도·기준국 그림이 들어간다", sub: true },
    { text: `안동: PDF ${n(rp.pdf_pages)}쪽, ${n(rp.pdf_bytes / 1e6, 1)} MB`, sub: true },
    { text: "품질 인증서", bold: true },
    { text: "잡음 수준, 반복 측선 재현성, 헤딩 캘리브레이션, 표본 간격, 파일 간 수준 차, 자동 제외 비율을 기준과 견준다", sub: true },
    { text: `안동: 통과 ${n(qc.n_pass)}, 미달 ${n(qc.n_fail)}, 평가 안 함 ${n(qc.n_not_evaluated)}`, sub: true },
    { text: "파일 간 수준 차는 같은 곳을 겹쳐 난 파일끼리만 견준다. 안동 18편은 겹친 곳이 없어 '평가 안 함'", sub: true },
    { text: "미달과 '평가 안 함'을 숨기지 않고 적는다", bold: true },
  ], { x: 8.5, y: 1.45, w: 4.23, h: 5.4, fontSize: 13.5 });
  notes(s, "보고서와 인증서는 make_figures_andong.py가 프로그램의 /report/document, /qc-certificate를 불러 받은 것이다.");
}
{
  const head = (A.geosoft_xyz_head || []).slice(0, 6).map((l) => (l.length > 104 ? l.slice(0, 104) : l));
  const s = content("납품 (2) — 내보내기: 기존 업무로 잇기");
  s.addShape(pres.ShapeType.rect, { x: M, y: 1.45, w: CW, h: 2.25, fill: { color: C.background2 }, line: { color: "D9DEE5", width: 0.75 }, objectName: "XYZ 상자" });
  s.addText(head.map((l, i) => ({ text: l, options: { breakLine: i < head.length - 1 } })), { x: M + 0.15, y: 1.5, w: CW - 0.3, h: 2.15, fontFace: "Consolas", fontSize: 12, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: "XYZ 예" });
  s.addText("안동 자료를 Geosoft XYZ로 내보낸 파일의 첫 여섯 줄", { x: M, y: 3.74, w: CW, h: 0.32, fontSize: 12, color: C.accent5, align: "center", italic: true, isTextBox: true, margin: 0, objectName: "캡션" });
  cards(s, [
    { head: "측점 자료", body: "CSV, XYZ 텍스트, Geosoft XYZ(측선별 블록), GeoPackage 점 레이어", color: C.accent2 },
    { head: "격자", body: "값 GeoTIFF와 컬러 GeoTIFF, Surfer GRD, GeoPackage 격자: 자기이상과 파생 격자", color: C.accent4 },
    { head: "해석 결과", body: "오일러 해·표적·선구조는 CSV·Shapefile·GeoJSON, 역산 모델은 .npz", color: C.accent1 },
    { head: "좌표계", body: "내보낼 좌표계를 고른다: 경위도, Korea 2000 중부·서부·동부·동해 원점, UTM-K, 임의의 EPSG", color: C.accent3 },
  ], { y: 4.3, h: 2.45, headSize: 16, bodySize: 14.5 });
  notes(s, "내보내기 형식은 magcore/export_formats.py와 매뉴얼 9.7절.");
}
{
  const s = content("품질 관리와 재현성");
  stat(s, M, 1.5, 2.8, n(COUNTS.passedBackend), `백엔드 자동 시험 통과 (커밋 ${COUNTS.commit})`, C.accent2);
  stat(s, M + 3.11, 1.5, 2.8, n(COUNTS.backendTestFiles), "백엔드 시험 파일", C.accent4);
  stat(s, M + 6.22, 1.5, 2.8, n(COUNTS.magcoreModules), `magcore 모듈 (약 ${n(Math.round(COUNTS.magcoreLines / 100) * 100)}줄)`, C.accent3);
  stat(s, M + 9.33, 1.5, 2.8, n(COUNTS.commits), `커밋 (2026-07-30 ~ ${COUNTS.date.slice(5)})`, C.accent1);
  bullets(s, [
    { text: "시험의 종류", bold: true },
    { text: "합성 자료 단위 시험, API 통합 시험, 실자료 회귀 시험(안동: 측선 수·잡음·거칠기를 고정). 실자료 시험은 자료가 있는 PC에서만 돈다", sub: true },
    { text: `프런트엔드 ${n(COUNTS.passedFrontend)}건, MineMag ${n(COUNTS.passedMinemag)}건도 같은 커밋에서 통과`, sub: true },
    { text: "시험이 고정하는 것은 시험이 다루는 경우의 수치다. 모든 기본값이 검증됐다는 뜻은 아니다", bold: true },
    { text: "기본값의 근거와 알려진 한계는 기술 매뉴얼에 적는다", bold: true },
    { text: "단계마다 화면에 수치와 경고를 보여 준다", bold: true },
    { text: "예: '구역별 헤딩 오프셋의 산포가 추정값보다 큽니다 — 헤딩 오차가 아니라 측선별 레벨 오차일 가능성이 높습니다'", sub: true },
  ], { y: 3.3, h: 3.65, fontSize: 14 });
  notes(s, `집계일 ${COUNTS.date}. 모듈·줄 수: git ls-files 'magcore/*.py'(__init__ 제외) ${COUNTS.magcoreModules}개, ${n(COUNTS.magcoreLines)}줄. 시험 통과 건수는 커밋 ${COUNTS.commit}의 코드에서 ${COUNTS.date}에 전체를 돌린 결과다.`);
}

// ============================================================ 4. 안동
section("4. 안동 적용 사례");
sectionSlide("4. 안동 적용 사례", "2026년 10월 28~29일 드론 자력탐사 — 처리 결과와 기존 항공 자력도 비교");
{
  const d = A.drone || {};
  const s = content("안동 — 조사 개요");
  picture(s, "andong_lines.png", M, 1.4, 6.3, 5.2, "비행 측선과 원시 총자기장(센서 기록값), Esri 위성영상 위");
  stat(s, 7.3, 1.5, 2.6, n(d.n_points), "측정점 (10 Hz)", C.accent2);
  stat(s, 10.13, 1.5, 2.6, n(AP.n_lines), "자동 판별 측선", C.accent4);
  stat(s, 7.3, 3.2, 2.6, n(A.n_files), "비행 파일", C.accent3);
  stat(s, 10.13, 3.2, 2.6, n(AP.line_spacing_m, 0) + " m", "측선 간격", C.accent1);
  bullets(s, [
    "장비: Geometrics MagArrow(세슘 스칼라), 10 Hz 기록, 안동시 서부 (36.53°N, 128.48°E)",
    "기준국: 현장 기준국 없음 → 주변 4관측소 합성",
    "기존 자료: 항공 자력탐사 RTP 도면(그림을 지오레퍼런싱해 참조 레이어로 사용)",
  ], { x: 7.3, y: 4.95, w: 5.43, h: 2.0, fontSize: 13.5 });
}
{
  const gs = A.grid_settings || {}, tr = A.transit || {}, gr = (A.grids || {}).grid || {};
  const s = content("안동 — 처리 결과 요약");
  stat(s, M, 1.45, 2.8, n((AP.despike || {}).pct_spikes_removed, 1) + " %", "스파이크로 제거한 비율", C.accent1, { h: 1.35 });
  stat(s, M + 3.11, 1.45, 2.8, n(dq.coverage_pct, 0) + " %", "기준국이 비행 시간을 덮은 비율", C.accent4, { h: 1.35 });
  stat(s, M + 6.22, 1.45, 2.8, `${n(sl.roughness_before_nt, 1)} → ${n(sl.roughness_after_nt, 1)}`, "통계 레벨링 전후 측선 간 거칠기 (nT)", C.accent2, { h: 1.35, fontSize: 28 });
  stat(s, M + 9.33, 1.45, 2.8, n(nq.overall_rms_4th_diff_nt, 3) + " nT", "잡음 QC: 전체 4차 차분 RMS", C.accent3, { h: 1.35, fontSize: 28 });
  const rows = [
    [headCell("단계"), headCell("설정"), headCell("결과")],
    ["측선 정리", "자동 판별, 이동 구간 자동 제외", `측선 ${n(AP.n_lines)}개, 이동 구간 ${n(tr.n_removed)}개(${n(tr.length_removed_m / 1000, 2)} km) 제외`],
    ["일변화", "INTERMAGNET 4관측소 거리 가중 합성", `비행 시간의 ${n(dq.coverage_pct, 0)} %를 덮음, 바깥으로 늘려 쓴 점 ${n(dq.n_extrapolated)}개`],
    ["IGRF", `복각 ${n(AP.inclination_deg, 1)}°, 편각 ${n(AP.declination_deg, 1)}°`, "지구 기준장 제거 → 자기이상"],
    ["헤딩 레벨링", "국소 평면, 조용한 구간 40 %", `오프셋 ${n(hc.offset_nt, 1)} nT, 산포 ${n(hc.offset_spread_nt, 1)} nT → ${hc.applied ? "적용" : "적용하지 않음"}`],
    ["통계 레벨링", `추세창 ${n(sl.trend_window_lines)}측선`, `가장 많이 옮긴 측선 ${n(sl.max_shift_nt, 1)} nT, 옮긴 양의 RMS ${n(sl.rms_shift_nt, 1)} nT`],
    ["그리딩", `셀 ${n(gs.cell_size_m)} m, 선형 보간, 측선 방향 평활, 추세 제거 없음`, `격자 ${(gr.shape || []).join(" × ")} 칸`],
  ];
  s.addTable(rows, { x: M, y: 3.05, w: CW, colW: [2.0, 5.0, 5.13], fontSize: 13, color: C.text2, border: { type: "solid", color: "D9DEE5", pt: 0.75 }, rowH: 0.47, valign: "middle", objectName: "처리표" });
  s.addText(`${A.run_at ? A.run_at.slice(0, 10) : COUNTS.date}에 커밋 ${COUNTS.commit}의 프로그램으로 다시 처리한 값`, { x: M, y: 6.5, w: CW, h: 0.32, fontSize: 12, color: C.accent5, italic: true, isTextBox: true, margin: 0, objectName: "처리 조건" });
  notes(s, "수치는 fig/andong_process_summary.json(프로그램의 처리 응답)에서 읽는다. 2026-11-02 판의 41측선·0.433 nT·7측선은 이동 구간 자동 제외가 들어가기 전의 값이다.");
}
{
  const st = AP.anomaly_stats || {}, gr = (A.grids || {}).grid || {};
  const s = content("안동 — 자기이상");
  picture(s, "andong_anomaly_on_imagery.png", M, 1.35, 6.9, 5.3, "셀 5 m, 선형 보간");
  bullets(s, [
    { text: `격자의 값 범위는 ${n(gr.min, 0)} ~ +${n(gr.max, 0)} nT`, bold: true },
    { text: "양의 이상대가 동북동–서남서로 휘어 조사 구역을 가로지른다", bold: true },
    { text: "이상대의 북쪽에 음의 이상이 붙어 있다 — 복각 53°에서 쌍극자 이상이 보이는 모습", sub: true },
    { text: "이상대 안쪽이 여러 덩어리로 나뉘어 보인다", bold: true },
    { text: "덩어리의 크기가 측선 간격(100 m)에 가까워, 뒤의 측선 분해능 진단과 함께 읽어야 한다", sub: true },
    { text: "북쪽 농경지 구역은 이상이 약하다", bold: true },
  ], { x: 7.8, y: 1.45, w: 4.93, h: 5.4, fontSize: 14.5 });
  notes(s, `측점 자기이상의 범위는 ${n(st.min, 0)} ~ ${n(st.max, 0)} nT(표준편차 ${n(st.std, 0)} nT). 격자는 측선 방향 평활 때문에 범위가 조금 좁다.`);
}
{
  const s = content("안동 — 이상원의 가장자리");
  picture(s, "andong_structure.png", M, 1.35, CW, 4.2, "RTP 위에 틸트각 0° 등치선(좌), 총수평미분(우)");
  bullets(s, [
    "틸트각 0° 등치선과 총수평미분의 능선은 자화 경계가 지나는 자리를 가리킨다",
    "이상대의 남쪽 경계는 한 줄로 이어지고, 북쪽은 여러 갈래로 나뉜다",
    "측선 사이(100 m)에서 생긴 무늬가 섞여 있으므로, 측선 방향으로 늘어선 짧은 무늬는 구조로 읽지 않는다",
  ], { y: 5.95, h: 1.05, fontSize: 12.5 });
}
{
  const s = content("안동 — 기존 항공 자력탐사와의 비교");
  picture(s, "andong_airborne_vs_drone.png", M, 1.3, CW, 4.3, "같은 영역: 기존 항공 RTP 도면(좌, 그림을 지오레퍼런싱)과 드론 RTP(우, 셀 5 m, 선형 보간)");
  bullets(s, [
    "항공 자력도에서 하나로 보이는 양의 이상대를 드론 자료는 수백 m 규모의 여러 덩어리로 나눠 보여 준다",
    "두 자료는 비행 고도·측선 간격·처리가 다르다. 항공 도면은 그림이어서 값을 직접 견주지 않고 모양과 위치만 비교한다",
  ], { y: 6.05, h: 0.95, fontSize: 13 });
}
{
  const s = content("안동 — 측선 분해능 진단");
  stat(s, M, 1.5, 2.8, n(lr.line_spacing_m, 0) + " m", "실제 측선 간격", C.accent2);
  stat(s, M + 3.11, 1.5, 2.8, n(lr.unresolved_pct, 0) + " %", "이웃 측선이 보지 못하는 몫", C.accent1);
  stat(s, M + 6.22, 1.5, 2.8, n(lr.source_distance_m, 0) + " m", "스펙트럼으로 추정한 센서–이상원 거리", C.accent4);
  stat(s, M + 9.33, 1.5, 2.8, n(lr.recommended_spacing_m, 0) + " m", "이 이상을 격자에 담는 데 권하는 간격", C.accent3);
  bullets(s, [
    { text: "어떻게 재는가", bold: true },
    { text: `이웃한 세 측선(${n(lr.n_triples)}묶음)에서 가운데 측선의 값을 양옆 측선으로 예측해 보고, 예측하지 못한 몫을 잰다`, sub: true },
    { text: `각 측선이 재는 값의 ${n(lr.unresolved_pct, 0)} %를 이웃 측선은 보지 못한다`, bold: true },
    { text: "그만큼은 격자가 측선 사이에서 채워 넣은 값이고, 파생 격자에 측선 방향 줄무늬로 남는다", sub: true },
    { text: "처리로 고칠 수 있는 것이 아니라 탐사 설계의 문제다", bold: true },
    { text: "앞의 탐사 설계 도우미가 같은 계산을 탐사 전에 한다", sub: true },
  ], { y: 3.35, h: 3.6, fontSize: 15 });
  notes(s, `프로그램의 판정 문구: ${lr.verdict || ""}`);
}
{
  const e = A.euler || {};
  const s = content("안동 — 심도 추정: 오일러 디컨볼루션");
  picture(s, "andong_euler.png", M, 1.35, 6.6, 5.4, `오일러 해(구조지수 ${n(e.structural_index)}, 창 ${n(e.window_size_m)} m, 셀 ${n(e.cell_size_m)} m), 색은 심도`);
  bullets(s, [
    { text: `해 ${n(e.n_solutions)}개, 심도 중앙값 ${n(e.depth_median_m, 0)} m`, bold: true },
    { text: `그 가운데 ${n(e.n_low_confidence)}개는 격자 신뢰도 0.5 미만인 곳에 있다`, sub: true },
    { text: `표시 경계 밖의 해 ${n(e.n_outside_boundary)}개는 뺐다. 격자가 끝나는 곳에 걸친 창은 격자의 끝을 맞춘다`, sub: true },
    { text: "조건에 따라 달라지는 값이다", bold: true },
    { text: "구조지수(이상원의 모양 가정), 창 크기, 셀 크기를 바꾸면 해의 수와 심도가 달라진다", sub: true },
    { text: "프로그램이 낸 경고", bold: true },
    { text: "측점 고도가 171 m 범위로 달라지는데 고도 정규화를 하지 않았다. 고도 변화가 이상의 모양에 섞여 있다", sub: true },
    { text: "격자 가장자리를 따라 늘어선 얕은 해는 경계에서 생긴 것일 가능성이 높아 해석에서 뺀다", bold: true },
  ], { x: 7.5, y: 1.45, w: 5.23, h: 5.4, fontSize: 14 });
}

// ============================================================ 5. 가사도
section("5. 가사도 적용 사례");
sectionSlide("5. 가사도 적용 사례", "2026년 11월 3~12일, 41회 비행 — 청양 기준국, 헤딩 보상, 센서 고도, 3차원 역산");
{
  const up = G.upload || {}, gtr = G.transit || {};
  const s = content("가사도 — 조사 개요");
  picture(s, "gasado_lines.png", M, 1.35, 5.4, 5.55);
  stat(s, 6.4, 1.5, 3.05, n(up.n_points), "측정점 (10 Hz)", C.accent2);
  stat(s, 9.68, 1.5, 3.05, n(G.n_files), "비행 파일", C.accent3);
  stat(s, 6.4, 3.2, 3.05, n(gp.n_lines), "자동 판별 측선", C.accent4);
  stat(s, 9.68, 3.2, 3.05, n(gp.line_spacing_m, 0) + " m", "측선 간격", C.accent1);
  bullets(s, [
    `비행일: ${(G.flight_dates || []).map((d) => d.slice(5)).join(", ")} (UTC 기준)`,
    `기준국: 청양 관측소 1분값, 탐사지에서 ${n((G.cheongyang || {}).distance_from_survey_km)} km`,
    `이동 구간 ${n(gtr.n_removed)}개 ${n(gtr.length_removed_m / 1000, 1)} km 자동 제외`,
    "입력은 헤딩 효과를 미리 보상한 파일(MagComp 열)",
  ], { x: 6.4, y: 4.95, w: 6.33, h: 2.0, fontSize: 13.5 });
  notes(s, "수치는 make_figures_gasado.py가 GaSaDo/compensated의 41개 파일과 base_CYG의 청양 파일을 현재 프로그램으로 처리한 것(fig/gasado_summary.json).");
}
{
  const pv = G.product_vs_this_run || {};
  const s = content("가사도 — 자기이상과 RTP");
  picture(s, "gasado_anomaly_rtp.png", M, 1.35, 8.6, 5.3, "납품 격자(10 m): 총자기장 이상(좌)과 극자화 변환(우)");
  bullets(s, [
    `자기이상은 ${n((pv.product_range_nt || [])[0], 0)} ~ +${n((pv.product_range_nt || [])[1], 0)} nT. 수백 m 크기의 양의 이상 여럿과, 북서쪽의 강한 양·음 짝이 보인다`,
    `지도는 납품한 격자 그대로다. 이 발표의 수치는 같은 자료를 현재 프로그램으로 다시 처리한 값이고, 두 격자의 차는 rms ${n(pv.rms_nt, 1)} nT다`,
  ], { x: 9.4, y: 1.45, w: 3.33, h: 5.4, fontSize: 14 });
  notes(s, "납품 격자는 C:\\magnetic\\GaSaDo\\product의 GeoTIFF. 납품 때의 격자 설정은 기록에서 확인하지 못했다(재처리 격자와 같은 범위·같은 칸이지만 값이 조금 다르다).");
}
{
  const glr = gp.line_resolution || {};
  const s = content("가사도 — 해석신호와 1차 수직미분");
  picture(s, "gasado_as_1vd.png", M, 1.35, 8.6, 5.3, "납품 격자(10 m): 해석신호(좌)와 1차 수직미분(우)");
  bullets(s, [
    "해석신호는 자화 방향에 덜 민감해 이상원의 위치를 보는 데 쓴다. 강한 이상원이 섬의 중앙부와 북서부에 모여 있다",
    `측선 분해능 진단: 이웃 측선이 보지 못하는 몫 ${n(glr.unresolved_pct, 0)} %, 추정 센서–이상원 거리 ${n(glr.source_distance_m, 0)} m. 미분 격자의 측선 방향 무늬는 조심해서 읽는다`,
  ], { x: 9.4, y: 1.45, w: 3.33, h: 5.4, fontSize: 14 });
}
{
  const rc = ginv.remanence_check || {};
  const s = content("가사도 — 이 사례에서 확인한 것");
  cards(s, [
    { head: "청양 기준국", body: `222 km 떨어진 관측소 하나로 측선 간 거칠기가 2.53 → 1.80 nT.\n11월 11일은 스칼라 F가 흔들려 X·Y·Z 총자력으로 바꿔 썼다`, color: C.accent1 },
    { head: "헤딩 보상", body: `보상 전 헤딩 오프셋 ${n(ghead.raw_offset_nt, 1)} nT가 보상 후 ${n(ghead.compensated_offset_nt, 1)} nT.\n통계 레벨링까지 하면 거칠기 ${n(gp.roughness_before_nt, 2)} → ${n(gp.roughness_after_nt, 2)} nT`, color: C.accent3 },
    { head: "센서 고도", body: `GPS 고도가 평균 ${n((gsh.model || {}).mean_m, 1)} m 높게 나왔고 비행마다 달랐다.\n지상 검사 ${n(gsh.n_checks_used)}개로 보정해 대지 고도 중앙값 ${n((gsh.height_above_terrain_m || {}).before_median, 1)} → ${n((gsh.height_above_terrain_m || {}).after_median, 1)} m`, color: C.accent4 },
    { head: "3차원 역산", body: `5 m DTM 위에서 ${n(ginv.n_active_cells)}칸, 잔차 rms ${n(ginv.rms_misfit_nt, 1)} nT, 계산 ${n(ginv.seconds)}초.\n강한 이상 ${n(rc.n_checked)}곳 중 ${n(rc.n_remanent)}곳에 잔류자화 경고`, color: C.accent2 },
  ], { cols: 2, y: 1.5, h: 2.5, headSize: 17, bodySize: 15.5 });
  notes(s, "모두 fig/gasado_summary.json의 값. 거칠기 2.53 → 1.80은 통계 레벨링 전 값으로 매뉴얼 3.7.2절의 표와 같다.");
}

// ============================================================ 6. MineMag
section("6. 확장 — MineMag");
{
  const s = content("같은 엔진의 다른 쓰임 — MineMag (지뢰·불발탄 근지표 표적 탐지)");
  picture(s, "landmine_grids.png", M, 1.4, 7.4, 4.9, "KIGAM 시험장: 드론 0.5 m 비행과 사족보행로봇 2회 반복 측정의 격자");
  bullets(s, [
    "같은 magcore 위에 세운 전용 프로그램: MagDrone R3(플럭스게이트 2탐침, 200 Hz)와 광펌핑 스칼라 쌍 자료",
    "플랫폼 잡음 QC(보행 주기 스펙트럼, 탐침 상관), 논문 워크플로(리샘플·Hampel·가우시안 저역통과·선회 제외·센서별 헤딩 보정)",
    "0.125 m 격자, 총수평미분·해석신호 극대점 피킹, 측정 간 매칭·등급, 매설 심도, 자화 방향 판정",
    "영역 지정·저장, 배경지도·오프라인 타일, 정사영상 — DroneMag Studio의 지도 기능을 함께 쓴다",
  ], { x: 8.3, y: 1.45, w: 4.43, h: 5.4, fontSize: 13.5 });
}

// ============================================================ 맺음
section("맺음");
{
  const s = content("정리와 다음 단계");
  cards(s, [
    { head: "정리", body: "드론 자력탐사는 유인 항공의 처리 뼈대에 드론 고유 단계(이동 구간·스웨이·헤딩·고도·관측소 기준국)를 더해야 한다. DroneMag Studio는 이를 한 화면의 재현 가능한 흐름으로 묶고, 결과를 어디까지 믿을지를 함께 보여 준다.", color: C.accent2 },
    { head: "검증", body: `해남·안동·가사도·KIGAM 시험장 자료로 단계별 수치를 확인했다. 자동 시험은 커밋 ${COUNTS.commit}에서 백엔드 ${n(COUNTS.passedBackend)}건이 통과한다. 역산과 심도 추정은 아직 시추·물성과 견주지 못했다.`, color: C.accent4 },
    { head: "다음 단계", body: "안동·가사도 결과를 시추·지질 자료와 대조, 기술이전(저고도 광역 정밀 드론 자력탐사 자료 취득·처리 기술), MineMag 현장 적용, 화면 구성 정리", color: C.accent1 },
  ], { y: 1.6, h: 3.4, headSize: 16, bodySize: 14 });
  bullets(s, [
    "소스와 매뉴얼: C:\\magnetic (DroneMag Studio, MineMag, magcore, docs/TECHNICAL_MANUAL.md)",
    "이 발표의 수치 출처: docs/seminar/deck_sources_2026-12.md",
    "문의: 방은석, 한국지질자원연구원",
  ], { y: 5.35, h: 1.6, fontSize: 14 });
}
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: secTitle });
  s.addText("감사합니다", { placeholder: "title" });
  s.addText("질문과 토론", { placeholder: "body" });
}

const OUT = path.join(__dirname, "DroneMag_Studio_세미나.pptx");
pres.writeFile({ fileName: OUT }).then(async () => {
  if (applyTheme) await applyTheme(OUT, THEME);
  console.log("written", OUT);
});
