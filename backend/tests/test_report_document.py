"""The processing report with its figures, as Word, HTML and PDF
(magcore/report_document.py, app/project_report.py)."""
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.store import store
from magcore.inversion import near_surface_susceptibility
from magcore.report_document import _blocks, _with_figures, grid_figure, split_at_gaps, to_html

DRONE_CSV = "tests/fixtures/sample_drone_survey.csv"
BASE_CSV = "tests/fixtures/sample_base_station.csv"

MARKDOWN = """# 보고서

생성 시각: 2026-11-10

## 1. 원본 자료

- 포인트 수: 100
- **스파이크 제거**: 3개 제거

```json
{"a": 1}
```

## 4. 측선 판별 결과

| 측선 | 포인트 수 |
|---|---|
| #0 | 165 |
| #1 | 4744 |

## 5. 자력값 통계
"""


def _png(color):
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(buf, format="PNG")
    return buf.getvalue()


# --------------------------------------------------------------- the layout
def test_the_markdown_the_report_writes_is_read_into_blocks():
    blocks = _blocks(MARKDOWN)
    assert [b[0] for b in blocks] == ["h", "p", "h", "ul", "code", "h", "table", "h"]
    assert blocks[0] == ("h", 1, "보고서") and blocks[3] == ("ul", ["포인트 수: 100", "**스파이크 제거**: 3개 제거"])
    assert blocks[4] == ("code", '{"a": 1}')
    assert blocks[6] == ("table", [["측선", "포인트 수"], ["#0", "165"], ["#1", "4744"]])        # the |---| rule is not a row


def test_figures_go_at_the_end_of_their_section_and_orphans_at_the_end():
    figures = [{"title": "측선도", "png": _png("red"), "after": "4."}, {"title": "이상도", "png": _png("blue"), "after": "5."},
               {"title": "어디에도 없는 절", "png": _png("green"), "after": "9."}]
    kinds = [(b[0], b[1]["title"] if b[0] == "fig" else b[2] if b[0] == "h" else None) for b in _with_figures(MARKDOWN, figures)]
    order = [k for k in kinds if k[0] in ("h", "fig")]
    assert order == [("h", "보고서"), ("h", "1. 원본 자료"), ("h", "4. 측선 판별 결과"), ("fig", "측선도"), ("h", "5. 자력값 통계"),
                     ("fig", "이상도"), ("fig", "어디에도 없는 절")]


def test_html_is_self_contained_and_escapes_what_it_is_given():
    figures = [{"title": "지도 <1>", "caption": "셀 10 m", "png": _png("red"), "after": "4."}]
    page = to_html(MARKDOWN + "\n<script>alert(1)</script>\n", figures).decode("utf-8")
    assert page.startswith("<!doctype html>") and '<html lang="ko">' in page
    assert "<h2>4. 측선 판별 결과</h2>" in page and "<strong>스파이크 제거</strong>" in page and "<th>측선</th>" in page
    assert page.count("data:image/png;base64,") == 1 and "<strong>그림 1.</strong> 지도 &lt;1&gt; — 셀 10 m" in page
    assert "<script>" not in page and "&lt;script&gt;" in page                       # text is text
    assert "http://" not in page and "https://" not in page                           # nothing fetched from anywhere


def test_a_map_figure_is_a_png_of_sensible_shape():
    values = np.random.default_rng(0).normal(0, 50, (60, 120))
    values[:5, :] = np.nan
    png = grid_figure(values, 500000 + np.arange(120) * 10.0, 4000000 + np.arange(60) * 10.0, "자력 이상도", "nT", contours=True)
    image = Image.open(io.BytesIO(png))
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and image.width > image.height > 300      # a wide survey gives a wide figure
    with pytest.raises(ValueError):
        grid_figure(np.full((4, 4), np.nan), np.arange(4.0), np.arange(4.0), "t", "nT")


# ---------------------------------------------------------- from a project
@pytest.fixture(scope="module")
def project():
    client = TestClient(app)
    pid = client.post("/api/projects").json()["project_id"]
    with open(DRONE_CSV, "rb") as f:
        client.post(f"/api/projects/{pid}/upload/drone", files=[("files", ("d.csv", f.read(), "text/csv"))])
    with open(BASE_CSV, "rb") as f:
        client.post(f"/api/projects/{pid}/upload/base", files=[("files", ("b.csv", f.read(), "text/csv"))])
    assert client.post(f"/api/projects/{pid}/process", json={}).status_code == 200
    return client, pid


def test_the_project_draws_the_maps_it_can_support(project):
    client, pid = project
    p = store.get(pid)
    figures = p.report_figures()
    assert [f["key"] for f in figures] == ["lines", "anomaly", "rtp", "as", "1vd", "confidence", "base"]
    assert all(f["png"][:8] == b"\x89PNG\r\n\x1a\n" and f["title"] and f["after"] for f in figures)
    # the report grid is coarse enough to stay small whatever the survey
    assert p._report_cell_size() >= 2.0
    # an inversion adds its own figure
    assert client.post(f"/api/projects/{pid}/inversion", json={"regularization_strength": 1.0}).status_code == 200
    assert [f["key"] for f in p.report_figures()][-1] == "inversion"


def test_base_record_line_stops_at_a_gap_between_survey_days():
    # two days of 1-minute samples, six days apart: one break, at the gap
    x = np.concatenate([np.arange(0, 3, 1 / 60), np.arange(168, 171, 1 / 60)])
    y = np.arange(len(x), dtype=float)
    xs, ys = split_at_gaps(x, y)
    assert len(xs) == len(x) + 1 and int(np.isnan(xs).sum()) == 1 and int(np.isnan(ys).sum()) == 1
    assert np.isnan(xs[180]) and xs[179] == pytest.approx(3 - 1 / 60) and xs[181] == 168
    # an evenly sampled record is left as it is
    even = np.arange(0, 3, 1 / 60)
    assert len(split_at_gaps(even, even)[0]) == len(even)


def test_inversion_figure_follows_the_ground_not_layer_zero():
    class Mesh:
        pass

    class Result:
        pass

    # 2 x 2 columns, 3 layers; the ground is one layer lower in column (0, 1)
    # and column (1, 1) has no data above it
    active = np.ones((2, 2, 3), dtype=bool)
    active[0, 1, 0] = False
    support = np.array([[True, True], [True, False]])
    mesh = Mesh()
    mesh.active, mesh.data_support = active, support
    result = Result()
    result.mesh = mesh
    result.susceptibility = np.arange(12, dtype=float).reshape(2, 2, 3)
    import magcore.inversion as inv
    cells = inv.interpretable_cells(mesh)
    assert cells.shape == (2, 2, 3)
    top = near_surface_susceptibility(result)
    assert top[0, 0] == 0.0 and top[0, 1] == 4.0 and top[1, 0] == 6.0 and np.isnan(top[1, 1])


def test_report_settings_dump_is_an_appendix_not_the_second_section(project):
    client, pid = project
    md = client.get(f"/api/projects/{pid}/report").text
    appendix = md.index("## 부록. 처리 파라미터 전체 (JSON)")
    # the JSON comes after every result section, and section 2 only points to it
    assert appendix > md.index("## 5. 자력값 통계") > md.index("## 3. 적용된 보정") > md.index("## 2. 처리 파라미터")
    assert "```json" not in md[:appendix] and "```json" in md[appendix:]
    assert '"filter_method"' in md[appendix:]


def test_word_report_has_the_text_and_every_figure(project):
    client, pid = project
    r = client.get(f"/api/projects/{pid}/report/docx")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    doc = Document(io.BytesIO(r.content))
    headings = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    assert headings[0] == "드론 자력탐사 자료 처리 보고서" and any(h.startswith("3. 적용된 보정") for h in headings)
    n_figures = len(store.get(pid).report_figures())
    assert len(doc.inline_shapes) == n_figures
    captions = [p.text for p in doc.paragraphs if p.style.name == "Caption"]
    # numbered in the order they appear: the base record belongs to section 3, so it comes first
    assert len(captions) == n_figures and captions[0].startswith("그림 1. 베이스") and captions[1].startswith("그림 2. 측선")
    assert len(doc.tables) >= 1 and doc.tables[0].cell(0, 0).text == "측선"
    # the base station plot sits in the corrections section, before the line table's section
    texts = [p.text for p in doc.paragraphs]
    assert texts.index(next(t for t in texts if "베이스(일변화) 기록" in t and t.startswith("그림"))) < texts.index(next(t for t in texts if t.startswith("4. 측선 판별")))


def test_html_and_pdf_reports(project):
    client, pid = project
    n_figures = len(store.get(pid).report_figures())
    r = client.get(f"/api/projects/{pid}/report/html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.content.decode("utf-8")
    assert page.count("<figure>") == n_figures and "<h2>5. 자력값 통계" in page
    r = client.get(f"/api/projects/{pid}/report/pdf")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    assert r.content.count(b"/Type /Page\n") + r.content.count(b"/Type /Page ") >= 1
    import fitz

    assert len(fitz.open(stream=r.content, filetype="pdf")) == n_figures + 1          # a summary page, then one figure a page
    # the Markdown report is still what it was
    assert client.get(f"/api/projects/{pid}/report").headers["content-type"].startswith("text/markdown")
    assert client.get(f"/api/projects/{pid}/report/odt").status_code == 404


def test_a_report_needs_processed_data():
    client = TestClient(app)
    pid = client.post("/api/projects").json()["project_id"]
    r = client.get(f"/api/projects/{pid}/report/docx")
    assert r.status_code == 400 and "자료 처리를 먼저" in r.json()["detail"]


def test_report_maps_are_made_with_the_grid_last_shown_on_the_map(monkeypatch):
    """The report used to grid at its own cell size with default options and
    compute AS and 1VD straight from that grid, so its maps could differ
    from the ones looked at. It now takes the settings of the grid last put
    on the map and goes through the screen's own code."""
    import app.project_report as project_report
    from app.models import TransformRequest

    client = TestClient(app)
    pid = client.post("/api/projects").json()["project_id"]
    with open(DRONE_CSV, "rb") as f:
        client.post(f"/api/projects/{pid}/upload/drone", files=[("files", ("d.csv", f.read(), "text/csv"))])
    with open(BASE_CSV, "rb") as f:
        client.post(f"/api/projects/{pid}/upload/base", files=[("files", ("b.csv", f.read(), "text/csv"))])
    assert client.post(f"/api/projects/{pid}/process", json={}).status_code == 200
    p = store.get(pid)

    # nothing gridded on the map yet: the report's own cell size, the request defaults, and it says so
    settings, from_screen = p._report_grid_settings()
    assert not from_screen and settings["cell_size_m"] == p._report_cell_size() and settings["regional_removal"] == "none"
    assert any(word in p._report_conditions(settings, from_screen) for word in ("만든 적이 없어", "no grid was made"))

    # a derived grid on the map, with a background removed and the across-line smoothing off
    shown = {"transform": "as", "value": "anomaly", "cell_size_m": 4.0, "regional_removal": "plane", "derivative_presmooth": False}
    assert client.post(f"/api/projects/{pid}/transform", json=shown).status_code == 200
    settings, from_screen = p._report_grid_settings()
    assert from_screen and settings["cell_size_m"] == 4.0 and settings["regional_removal"] == "plane" and settings["derivative_presmooth"] is False

    # "그리드 생성" afterwards changes the grid settings and leaves the derivative options
    assert client.post(f"/api/projects/{pid}/grid", json={"value": "anomaly", "cell_size_m": 5.0, "regional_removal": "plane"}).status_code == 200
    settings, from_screen = p._report_grid_settings()
    assert settings["cell_size_m"] == 5.0 and settings["derivative_presmooth"] is False

    drawn = {}

    def record(values, easting, northing, title, unit, **kwargs):
        drawn[unit, kwargs.get("cmap")] = np.array(values)
        return grid_figure(values, easting, northing, title, unit, **kwargs)

    monkeypatch.setattr(project_report, "grid_figure", record)
    figures = {f["key"]: f for f in p.report_figures()}
    # the AS in the report is the AS the screen exports with those settings
    expected, _grid = p._export_values(TransformRequest(transform="as", value="anomaly", **settings), True)
    np.testing.assert_array_equal(drawn["nT/m", "magma"], expected)
    assert "5 m" in figures["as"]["caption"] and any(w in figures["as"]["caption"] for w in ("광역 배경 제거", "regional removed"))
    assert not any(w in figures["as"]["caption"] for w in ("측선직각 평활", "across-line"))
    assert any(w in figures["anomaly"]["title"] for w in ("광역 배경 제거", "regional removed"))

    # saved with the project and back with it
    bundle = client.get(f"/api/projects/{pid}/save").content
    other = client.post("/api/projects").json()["project_id"]
    assert client.post(f"/api/projects/{other}/load", files={"file": ("p.magproj", bundle, "application/octet-stream")}).status_code == 200
    assert store.get(other)._report_grid_settings() == (settings, True)
    # new flights: the grid that was on the map is gone, and so are its settings
    with open(DRONE_CSV, "rb") as f:
        client.post(f"/api/projects/{other}/upload/drone", files=[("files", ("d.csv", f.read(), "text/csv"))])
    assert store.get(other).screen_grid_settings == {}
