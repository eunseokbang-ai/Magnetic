import { useEffect, useMemo, useRef } from "react";
import { MapContainer, TileLayer, LayersControl, ImageOverlay, ScaleControl, CircleMarker, Polyline, Polygon, Tooltip, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "leaflet-draw/dist/leaflet.draw.css";
import "leaflet-draw";
import "leaflet-imageoverlay-rotated";
import { makeColorScale } from "../colormap";
import { minMax } from "../arrayUtils";
import { pointsShareOverlayScale, resultInfo, valueDigits } from "../lib/resultLabels";
import { eulerDepthRange, eulerMarkerStyle } from "../lib/eulerDisplay.js";
import pointCanvasLayer from "../leafletPointCanvasLayer";

// Direct-to-canvas rendering (see leafletPointCanvasLayer.js) instead of one
// L.circleMarker per point - at 100k+ points, per-marker object creation and
// event-listener registration is the actual bottleneck, and it was rebuilt
// from scratch on every color-range/value-field tweak. The layer is created
// once and only re-painted via setData() afterwards.
// `plain` draws every point in one colour - for points shown over an image
// of another quantity (lib/resultLabels.js pointsShareOverlayScale).
const PLAIN_POINT_COLOR = "#2c2418";

function PointLayer({ points, vmin, vmax, cmapName, colorStops, plain, onHover, onClick, clickable }) {
  const map = useMap();
  const layerRef = useRef(null);
  const onHoverRef = useRef(onHover);
  onHoverRef.current = onHover;
  const onClickRef = useRef(onClick);
  onClickRef.current = onClick;
  const clickableRef = useRef(clickable);
  clickableRef.current = clickable;

  useEffect(() => {
    const layer = pointCanvasLayer([], {
      onHover: (p) => onHoverRef.current && onHoverRef.current(p),
      onClick: (p) => onClickRef.current && onClickRef.current(p),
      clickable: () => !!clickableRef.current && !!onClickRef.current,
    });
    layer.addTo(map);
    layerRef.current = layer;
    return () => {
      layer.remove();
      layerRef.current = null;
    };
  }, [map]);

  useEffect(() => {
    if (!layerRef.current) return;
    const colorScale = plain ? Object.assign(() => PLAIN_POINT_COLOR, { pointRadius: 0.75 }) : makeColorScale(cmapName, vmin, vmax, colorStops);
    layerRef.current.setData(points || [], colorScale);
  }, [points, vmin, vmax, cmapName, colorStops, plain]);

  return null;
}

// The stretch of flight selected by a click (see lib/runSelection.js): a
// wide light band under a thin dark line, so it reads on a satellite image
// and on a colour-scaled grid alike. In a pane of its own, above the point
// canvas and below the markers. `fit` (with `fitKey` to re-trigger) moves
// the map to it - for a run picked from a list, not one just clicked.
function RunHighlightLayer({ latlngs, fit, fitKey }) {
  const map = useMap();
  useEffect(() => {
    if (!map.getPane("runSelection")) {
      const pane = map.createPane("runSelection");
      pane.style.zIndex = 450;
      pane.style.pointerEvents = "none";
    }
  }, [map]);

  useEffect(() => {
    if (!latlngs || latlngs.length === 0) return undefined;
    const pane = map.getPane("runSelection") ? "runSelection" : "overlayPane";
    const renderer = L.svg({ pane });
    const group = L.layerGroup([
      L.polyline(latlngs, { pane, renderer, color: "#fde047", weight: 11, opacity: 0.75, interactive: false, lineCap: "round" }),
      L.polyline(latlngs, { pane, renderer, color: "#111827", weight: 2, opacity: 0.95, interactive: false }),
    ]).addTo(map);
    return () => group.remove();
  }, [map, latlngs]);

  useEffect(() => {
    if (!fit || !latlngs || latlngs.length === 0) return;
    map.fitBounds(L.latLngBounds(latlngs).pad(0.6), { maxZoom: 17, animate: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, fit, fitKey]);

  return null;
}

// Pans/zooms the map to a specific point on demand - used by the
// "최댓값/최솟값 위치로 이동" jump button (see WorkflowSteps.jsx). Manually
// finding and clicking the exact extreme cell is genuinely hard once
// cells are only a few screen pixels wide (adjacent cells can look nearly
// identical at typical zoom), so jumping straight there at a deep zoom
// sidesteps that precision problem entirely. `target` carries a `nonce`
// so clicking the same extremum twice in a row (e.g. after regridding)
// still re-triggers the flight even though lat/lon didn't change.
function FlyToTarget({ target }) {
  const map = useMap();
  useEffect(() => {
    if (!target) return;
    map.flyTo([target.lat, target.lon], Math.max(map.getZoom(), 19), { duration: 1.0 });
  }, [target, map]);
  return null;
}

// Renders the grid/derivative/inversion-slice color image using its true
// 3-corner footprint (leaflet-imageoverlay-rotated) instead of a plain
// axis-aligned <ImageOverlay bounds=...>. A UTM grid's rows/columns are
// only exactly north-south/east-west along its own zone's central
// meridian - anywhere else, "grid north" is rotated a little (to a lot,
// for surveys far from the central meridian or spanning a lot of
// longitude) away from true north, so the grid's real footprint on a
// lat/lon map is a sheared/rotated rectangle. A plain axis-aligned
// ImageOverlay can only stretch the PNG into an axis-aligned box, which
// silently drops that shear and visibly displaces the image from its
// true position (confirmed up to ~70m on this app's own multi-line test
// fixture) - exactly the "그리드 이미지 색이랑 실제 클릭값이랑 위치가
//어긋난다" symptom, even though the click-to-inspect readout itself
// (store.py::sample_overlay_value, which re-projects each click
// independently rather than reading off this image) was never affected.
// See processing/render.py::grid_to_png_overlay for where topleft/
// topright/bottomleft come from.
function RotatedImageOverlay({ url, topleft, topright, bottomleft, opacity }) {
  const map = useMap();
  const layerRef = useRef(null);

  useEffect(() => {
    if (!url || !topleft || !topright || !bottomleft) return undefined;
    const layer = L.imageOverlay.rotated(url, topleft, topright, bottomleft, {
      opacity: opacity ?? 1,
    });
    layer.addTo(map);
    layerRef.current = layer;
    return () => {
      layer.remove();
      layerRef.current = null;
    };
    // url already changes whenever topleft/topright/bottomleft do (a new
    // grid/transform response always carries a matching new image), so a
    // fresh layer per url covers repositioning too without needing a
    // separate reposition() call.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, url]);

  useEffect(() => {
    if (layerRef.current) layerRef.current.setOpacity(opacity ?? 1);
  }, [opacity]);

  return null;
}

// Fits the map to the survey once - and once more each time `fitKey`
// changes (another project was opened, new flights were uploaded), so the
// map does not stay over the survey before. Re-processing the same survey
// keeps the key and with it the user's view.
function FitBounds({ points, fitKey }) {
  const map = useMap();
  const fitted = useRef(false);
  const fittedKey = useRef(fitKey);
  useEffect(() => {
    if (!points || points.length === 0) return;
    if (fitted.current && fittedKey.current === fitKey) return;
    fittedKey.current = fitKey;
    const lats = points.map((p) => p.lat);
    const lons = points.map((p) => p.lon);
    const [latMin, latMax] = minMax(lats);
    const [lonMin, lonMax] = minMax(lons);
    const bounds = [
      [latMin, lonMin],
      [latMax, lonMax],
    ];
    map.fitBounds(bounds, { padding: [20, 20] });
    fitted.current = true;
  }, [points, map, fitKey]);
  return null;
}

// Line count is normally a few dozen at most, so plain Leaflet markers (with
// no per-point performance concerns) are fine here - unlike PointLayer this
// doesn't need the canvas approach.
function LineLabels({ lines, visible }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    if (!visible || !lines) return;
    for (const l of lines) {
      if (l.centroid_lat == null || l.centroid_lon == null) continue;
      const icon = L.divIcon({
        className: "line-number-label",
        // 22px (2x the original 11px): the labels sit over a busy colored
        // point cloud and were hard to read at a glance while editing
        // lines. Padding/radius scale with it so the chip stays in
        // proportion instead of the text crowding its own background.
        html: `<div style="background:rgba(37,99,235,0.9);color:white;font-size:22px;font-weight:600;padding:2px 10px;border-radius:6px;white-space:nowrap;transform:translate(-50%,-50%);">#${l.line_id}</div>`,
        iconSize: [0, 0],
      });
      L.marker([l.centroid_lat, l.centroid_lon], { icon, interactive: false }).addTo(group);
    }
  }, [lines, visible]);

  return null;
}

function DrawControl({ enabled, shapeType = "polygon", onShapeDrawn, repeatMode = false }) {
  const map = useMap();
  const controlRef = useRef(null);
  const groupRef = useRef(null);
  // Several DrawControl instances (exclude/boundary/section, etc.) stay
  // mounted on the same shared map at once, each registering its own
  // L.Draw.Event.CREATED listener below - but leaflet-draw fires that
  // event once on the map itself, so every mounted instance's listener
  // receives it regardless of which instance's toolbar the user actually
  // drew with. Gating on enabledRef (kept fresh every render, read at
  // call time so the listener never closes over a stale value) makes
  // only the instance whose own toolbar is currently active react -
  // otherwise drawing with one tool (e.g. line exclusion) also fired the
  // other mounted tools' handlers (e.g. silently force-excluding
  // everything inside the same shape, or overwriting the section path).
  const enabledRef = useRef(enabled);
  enabledRef.current = enabled;

  useEffect(() => {
    if (!groupRef.current) {
      groupRef.current = new L.FeatureGroup();
      map.addLayer(groupRef.current);
    }
    const handleCreated = (e) => {
      if (!enabledRef.current) return;
      const layer = e.layer;
      // Polygon/rectangle getLatLngs() nests one ring array deep; polyline
      // returns a flat array of LatLngs directly - Array.isArray on the
      // first element (an array vs. a LatLng object) tells them apart.
      const rawLatLngs = layer.getLatLngs();
      const latlngs = Array.isArray(rawLatLngs[0]) ? rawLatLngs[0] : rawLatLngs;
      const coords = latlngs.map((ll) => [ll.lat, ll.lng]);
      onShapeDrawn && onShapeDrawn(coords);
      groupRef.current.clearLayers();
    };
    map.on(L.Draw.Event.CREATED, handleCreated);
    return () => map.off(L.Draw.Event.CREATED, handleCreated);
  }, [map, onShapeDrawn]);

  useEffect(() => {
    if (controlRef.current) {
      map.removeControl(controlRef.current);
      controlRef.current = null;
    }
    if (!enabled) return undefined;

    const isPolyline = shapeType === "polyline";
    controlRef.current = new L.Control.Draw({
      draw: {
        polygon: isPolyline ? false : { allowIntersection: false, showArea: false, repeatMode },
        // leaflet-draw's readableArea() throws ("type is not defined") on
        // Leaflet 1.9.x when the rectangle tooltip tries to show area, so
        // this stays off - see https://github.com/Leaflet/Leaflet.draw/issues/1026
        rectangle: isPolyline ? false : { showArea: false },
        polyline: isPolyline ? { showLength: false, repeatMode } : false,
        circle: false,
        circlemarker: false,
        marker: false,
      },
      edit: false,
    });
    map.addControl(controlRef.current);

    return () => {
      if (controlRef.current) {
        map.removeControl(controlRef.current);
        controlRef.current = null;
      }
    };
  }, [enabled, shapeType, repeatMode, map]);

  return null;
}

// Persistent ruler results: each finished distance line or area polygon
// (see App.jsx's measurements state, built in geoMeasure.js) stays drawn on
// the map with its computed length/area labeled at its midpoint/centroid,
// so several anomaly-zone measurements can sit on screen together for
// comparison rather than disappearing after each draw.
function MeasureLayer({ measurements }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    for (const m of measurements || []) {
      let anchor;
      if (m.type === "distance") {
        const line = L.polyline(m.latlngs, { color: "#dc2626", weight: 3 });
        group.addLayer(line);
        anchor = m.latlngs[Math.floor(m.latlngs.length / 2)];
      } else {
        const poly = L.polygon(m.latlngs, { color: "#7c3aed", weight: 2, fillColor: "#7c3aed", fillOpacity: 0.12 });
        group.addLayer(poly);
        anchor = poly.getBounds().getCenter();
      }
      const color = m.type === "distance" ? "#dc2626" : "#7c3aed";
      const icon = L.divIcon({
        className: "measure-value-label",
        html:
          `<div style="background:${color};color:white;font-size:11px;font-weight:700;padding:2px 6px;` +
          `border-radius:4px;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,0.4);transform:translate(-50%,-50%);">` +
          `${m.label}: ${m.valueText}</div>`,
        iconSize: [0, 0],
      });
      group.addLayer(L.marker(anchor, { icon, interactive: false }));
    }
  }, [measurements]);

  return null;
}

// Contour paths come pre-computed from the backend (see processing/contours.py)
// as plain lat/lon polylines; drawn directly with the Leaflet canvas renderer
// rather than one more matplotlib raster so they stay crisp at any zoom and
// can be toggled without waiting for a full grid re-render.
// `kind` is the result the contours were drawn on (lib/resultLabels.js):
// its unit, and enough decimals for its levels, label each line.
function ContourLayer({ contours, kind }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    const features = contours?.features || [];
    if (features.length === 0) return;
    const levels = contours.levels || [];
    const majorEvery = Math.max(1, Math.floor(levels.length / 5) || 1);
    const levelIndex = new Map(levels.map((lv, i) => [lv, i]));
    const { unit } = resultInfo(kind);
    const [levelMin, levelMax] = levels.length > 0 ? minMax(levels) : [0, 0];
    const digits = valueDigits(kind, levelMin, levelMax);
    for (const feat of features) {
      const idx = levelIndex.get(feat.level) ?? 0;
      const isMajor = idx % majorEvery === 0;
      const line = L.polyline(feat.path, {
        color: isMajor ? "#4a3d28" : "#ab9a78",
        weight: isMajor ? 1.6 : 0.8,
        opacity: 0.85,
      });
      line.bindTooltip(`${feat.level.toFixed(digits)} ${unit}`.trim(), { sticky: true });
      group.addLayer(line);
    }
  }, [contours, kind]);

  return null;
}

// The inner edge of the boundary margin (store.py::_boundary_margin):
// outside this line a derived grid is partly measuring its own coverage
// boundary rather than the ground. Dashed and unobtrusive on purpose -
// it is a caution line, not a survey outline, and in "표시" mode it hides
// nothing, so it has to be legible without covering the map.
function BoundaryMarginLayer({ outline }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    for (const path of outline || []) {
      if (!path || path.length < 2) continue;
      const line = L.polyline(path, { color: "#b45309", weight: 1.4, opacity: 0.9, dashArray: "6 4" });
      line.bindTooltip("경계 여백 — 바깥쪽은 격자 외삽 구간이라 파생그리드 줄무늬가 강합니다", { sticky: true });
      group.addLayer(line);
    }
  }, [outline]);

  return null;
}

// Leaflet maps here never rotate (no bearing/heading control), so a north
// arrow is purely a static "up = north" indicator, not a computed rotation.
function NorthArrow() {
  const map = useMap();
  useEffect(() => {
    const control = L.control({ position: "bottomleft" });
    control.onAdd = () => {
      const div = L.DomUtil.create("div");
      div.style.background = "rgba(255,255,255,0.9)";
      div.style.padding = "3px 8px";
      div.style.borderRadius = "4px";
      div.style.boxShadow = "0 1px 4px rgba(0,0,0,0.3)";
      div.style.textAlign = "center";
      div.style.color = "#2c2418";
      div.style.userSelect = "none";
      div.innerHTML = '<div style="font-size:15px;line-height:1;">▲</div><div style="font-size:10px;font-weight:600;">N</div>';
      return div;
    };
    control.addTo(map);
    return () => control.remove();
  }, [map]);
  return null;
}

// Euler deconvolution solutions run from tens to a few thousand, so they
// are drawn on a canvas, sized by their number, and coloured over the
// 5-95% depth range (lib/eulerDisplay.js).
function EulerLayer({ solutions }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    const points = solutions || [];
    if (points.length === 0) return;
    const [dmin, dmax] = eulerDepthRange(points.map((s) => s.depth_m));
    const colorScale = makeColorScale("viridis", dmin, dmax);
    const { radius, weight } = eulerMarkerStyle(points.length);
    const renderer = L.canvas({ padding: 0.5 });
    for (const s of points) {
      const marker = L.circleMarker([s.lat, s.lon], {
        renderer,
        radius,
        color: "#2c2418",
        weight,
        fillColor: colorScale(Math.min(dmax, Math.max(dmin, s.depth_m))),
        fillOpacity: 0.85,
      });
      marker.bindTooltip(`깊이: ${s.depth_m.toFixed(1)} m<br/>불확실도: ±${s.uncertainty_m.toFixed(1)} m`, { sticky: true });
      group.addLayer(marker);
    }
  }, [solutions]);

  return null;
}

// Multi-scale edge detection ("worming") results: THDR ridge points at
// several upward-continuation heights, colored by height so a ridge that
// persists across many heights (a steep, laterally-continuous contact)
// visually stands apart from one that only shows up near the surface
// (a shallow, localised source) - see processing/multiscale_edges.py.
function MultiscaleEdgeLayer({ points }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    const list = points || [];
    if (list.length === 0) return;
    const heights = list.map((p) => p.height_m);
    const hmin = Math.min(...heights);
    const hmax = Math.max(...heights);
    const colorScale = makeColorScale("plasma", hmin, hmax);
    for (const p of list) {
      const marker = L.circleMarker([p.lat, p.lon], {
        radius: 3,
        color: "#2c2418",
        weight: 0.5,
        fillColor: colorScale(p.height_m),
        fillOpacity: 0.85,
      });
      marker.bindTooltip(`상향연속 고도: ${p.height_m.toFixed(0)} m<br/>THDR: ${p.thdr_value.toFixed(2)}`, { sticky: true });
      group.addLayer(marker);
    }
  }, [points]);

  return null;
}

function TargetDetectionLayer({ targets }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    const list = targets || [];
    if (list.length === 0) return;
    list.forEach((t, i) => {
      // radius scales with log(moment) so a huge vehicle-scale target
      // doesn't visually swallow small candidates on the same map
      const radius = 6 + 3 * Math.log10(Math.max(t.moment_am2, 0.01) + 1);
      const marker = L.circleMarker([t.lat, t.lon], {
        radius,
        color: "#2c2418",
        weight: 2,
        dashArray: "3,2",
        fillColor: "#dc2626",
        fillOpacity: 0.55 * t.fit_quality + 0.15,
      });
      marker.bindTooltip(
        `표적 후보 #${i + 1}<br/>심도: ${t.depth_m.toFixed(2)} m<br/>쌍극자모멘트: ${t.moment_am2.toFixed(2)} A·m²` +
          `<br/>크기등급: ${t.size_class}<br/>첨두이상: ${t.peak_anomaly_nt.toFixed(1)} nT<br/>적합도: ${t.fit_quality.toFixed(2)}`,
        { sticky: true }
      );
      group.addLayer(marker);
    });
  }, [targets]);

  return null;
}

// Structure-distortion auto-scan results (store.py::scan_structure_distortion):
// buffered OpenStreetMap building/road regions as filled polygons, plus the
// signal-only compact-anomaly candidates as points colored by whether they
// landed inside one of those regions - a solid highlighted outline marks
// whichever ones are currently checked in StructureDistortionPanel, so the
// selection being about to be smoothed is visible on the map before applying.
function StructureCandidateLayer({ result, selectedPolygonIndices, selectedAnomalyIndices }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    if (!result) return;

    (result.structure_polygons || []).forEach((ring, i) => {
      const selected = selectedPolygonIndices?.has(i);
      const poly = L.polygon(ring, {
        color: selected ? "#0f766e" : "#5eead4",
        weight: selected ? 3 : 1.5,
        fillColor: "#0f766e",
        fillOpacity: selected ? 0.25 : 0.1,
        dashArray: selected ? null : "4,3",
      });
      poly.bindTooltip(`구조물 영역 #${i + 1}`, { sticky: true });
      group.addLayer(poly);
    });

    (result.anomalies || []).forEach((a, i) => {
      const selected = selectedAnomalyIndices?.has(i);
      const color = a.matched_structure ? "#0f766e" : "#b45309";
      const marker = L.circleMarker([a.lat, a.lon], {
        radius: selected ? 8 : 6,
        color: selected ? "#2c2418" : color,
        weight: selected ? 2 : 1,
        fillColor: color,
        fillOpacity: 0.7,
      });
      marker.bindTooltip(
        `${a.matched_structure ? "구조물 매칭" : "미매칭 (직접 확인 필요)"}<br/>` +
          `첨두이상: ${a.peak_anomaly_nt.toFixed(1)} nT<br/>크기: ${a.footprint_m.toFixed(1)} m<br/>적합도: ${a.fit_quality.toFixed(2)}`,
        { sticky: true }
      );
      group.addLayer(marker);
    });
  }, [result, selectedPolygonIndices, selectedAnomalyIndices]);

  return null;
}

// Ranked local anomalies offered as removal candidates
// (processing/anomaly_candidates.py) - a numbered marker over each peak
// with its suggested region around it, so ten places worth looking at can
// be worked through in order instead of hunted for by eye.
function AnomalyCandidateLayer({ result, selectedIndices, removalMethod }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    if (!result) return;

    (result.candidates || []).forEach((c, i) => {
      const selected = selectedIndices?.has(i);
      // orange for anything the operator still has to check by hand (a
      // single-line feature, or one against the edge of coverage), teal
      // for a candidate several lines agree on
      const suspect = c.single_line || c.at_coverage_edge;
      const color = suspect ? "#b45309" : "#0f766e";

      // show the region that will actually be used
      const ring = removalMethod === "model" && c.source_polygon?.length >= 3 ? c.source_polygon : c.polygon;
      if (ring && ring.length >= 3) {
        group.addLayer(
          L.polygon(ring, {
            color,
            weight: selected ? 3 : 1.5,
            fillColor: color,
            fillOpacity: selected ? 0.3 : 0.08,
            dashArray: selected ? null : "4,3",
          })
        );
      }

      const marker = L.marker([c.lat, c.lon], {
        icon: L.divIcon({
          className: "",
          html:
            `<div style="width:22px;height:22px;border-radius:11px;background:${color};` +
            `border:2px solid ${selected ? "#2c2418" : "white"};color:white;font:700 12px/18px sans-serif;` +
            `text-align:center;box-shadow:0 1px 3px rgba(0,0,0,.4)">${c.rank}</div>`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        }),
      });
      marker.bindTooltip(
        `#${c.rank} ${c.peak_anomaly_nt.toFixed(1)} nT (${c.polarity === "max" ? "최대" : "최소"})<br/>` +
          `깊이 약 ${c.depth_m.toFixed(1)} m · 반경 ${c.radius_m.toFixed(0)} m<br/>` +
          `측선 ${c.n_lines}개 · 자료점 ${c.n_points}개` +
          (c.single_line ? "<br/>단일 측선 — 프로파일 확인 필요" : "") +
          (c.at_coverage_edge ? "<br/>자료 경계 — 가장자리 효과 주의" : "") +
          (c.magnetization && c.magnetization.verdict !== "unclear"
            ? `<br/>자화 ${c.magnetization.label} (현재 장에서 ${c.magnetization.angle_from_induced_deg.toFixed(0)}°)`
            : ""),
        { sticky: true }
      );
      group.addLayer(marker);
    });
  }, [result, selectedIndices, removalMethod]);

  return null;
}

// Magnetic lineaments (processing/lineaments.py::extract_lineaments) as
// polylines, colored by strike (0-180deg mapped to a hue wheel so parallel
// structures read as the same color at a glance - matching the rose
// diagram's own coloring, see LineamentPanel.jsx).
function LineamentLayer({ lineaments }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    (lineaments || []).forEach((l, i) => {
      const hue = (l.strike_deg / 180) * 360;
      const color = `hsl(${hue}, 75%, 45%)`;
      const line = L.polyline(l.points_latlon, { color, weight: 3, opacity: 0.85 });
      line.bindTooltip(
        `리니어먼트 #${i + 1}<br/>주향: ${l.strike_deg.toFixed(1)}°<br/>길이: ${l.length_m.toFixed(0)} m`,
        { sticky: true }
      );
      group.addLayer(line);
    });
  }, [lineaments]);

  return null;
}

// Quick depth-estimation point picks (tilt-depth / analytic-signal-depth,
// processing/depth_estimation.py) as circle markers colored on a
// blue(shallow)-to-red(deep) scale over the result's own min/max range.
function DepthEstimationLayer({ points, color }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    const list = points || [];
    if (list.length === 0) return;
    const depths = list.map((p) => p.depth_m);
    const [dmin, dmax] = minMax(depths);
    const span = dmax - dmin || 1;
    list.forEach((p) => {
      const t = (p.depth_m - dmin) / span; // 0=shallow, 1=deep
      const fillColor = `hsl(${220 - 220 * t}, 80%, 50%)`;
      const marker = L.circleMarker([p.lat, p.lon], {
        radius: 3,
        color,
        weight: 1,
        fillColor,
        fillOpacity: 0.8,
      });
      // below the surface the grid was measured on (the flight), not below the ground
      marker.bindTooltip(`심도 추정: 관측면 아래 ${p.depth_m.toFixed(1)} m`, { sticky: true });
      group.addLayer(marker);
    });
  }, [points, color]);

  return null;
}

// Magnetic contact segments (processing/contacts.py) - colored on a
// yellow(barely persistent)-to-purple(persists across every upward-
// continued height) scale, distinct from LineamentLayer's strike-hue
// coloring since a contact has no single strike, only a persistence
// confidence.
// Geology unit polygons from the KIGAM WFS (processing/geology_stats
// .py), drawn as outlines with the unit symbol on hover - filled they
// would hide the anomaly map the operator is comparing them against.
function GeologyUnitLayer({ geojson }) {
  const map = useMap();
  const layerRef = useRef(null);

  useEffect(() => {
    if (layerRef.current) {
      layerRef.current.remove();
      layerRef.current = null;
    }
    if (!geojson || !geojson.features?.length) return undefined;
    const layer = L.geoJSON(geojson, {
      style: (f) => ({
        color: `hsl(${(hashCode(f.properties?.symbol || "") % 360 + 360) % 360}, 55%, 40%)`,
        weight: 1.5,
        opacity: 0.9,
        fillOpacity: 0.0,
      }),
      onEachFeature: (f, l) => {
        const p = f.properties || {};
        l.bindTooltip(`<b>${p.symbol || "?"}</b> ${p.name || ""}${p.age ? `<br/>${p.age}` : ""}`, { sticky: true });
      },
    }).addTo(map);
    layerRef.current = layer;
    return () => {
      layer.remove();
      if (layerRef.current === layer) layerRef.current = null;
    };
  }, [map, geojson]);

  return null;
}

// The geology blocks drawn for the 3-D inversion's reference model
// (13. 3차원 역산 → 지질 정보): each polygon with its number, name and
// susceptibility. A block used to disappear from the map the moment it was
// finished, leaving only a row in the panel - with several blocks there
// was no way to see what was covered, left out, or drawn twice.
const INVERSION_BLOCK_COLORS = ["#0f766e", "#7c3aed", "#b45309", "#be123c", "#1d4ed8", "#4d7c0f"];

function InversionBlockLayer({ units }) {
  if (!units || units.length === 0) return null;
  return units
    .filter((u) => Array.isArray(u.path) && u.path.length >= 3)
    .map((u, i) => {
      const color = INVERSION_BLOCK_COLORS[i % INVERSION_BLOCK_COLORS.length];
      return (
        <Polygon
          key={u.id}
          positions={u.path}
          interactive={false}
          pathOptions={{ color, weight: 2, dashArray: "6 4", fillColor: color, fillOpacity: 0.08 }}
        >
          <Tooltip permanent direction="center" className="inversion-block-label">
            #{u.id} {u.name} · {u.susceptibility_si} SI
          </Tooltip>
        </Polygon>
      );
    });
}

function hashCode(s) {
  let h = 0;
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) | 0;
  return h;
}

function ContactLayer({ contacts }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    (contacts || []).forEach((c, i) => {
      const color = `hsl(${45 + 240 * c.mean_persistence}, 70%, 45%)`;
      const line = L.polyline(c.points_latlon, { color, weight: 3, opacity: 0.85, dashArray: "6,3" });
      line.bindTooltip(
        `접촉면 #${i + 1}<br/>길이: ${c.length_m.toFixed(0)} m<br/>영속성: ${(c.mean_persistence * 100).toFixed(0)}%`,
        { sticky: true }
      );
      group.addLayer(line);
    });
  }, [contacts]);

  return null;
}

// Ranked, explained prospectivity targets (processing/prospectivity.py) -
// circle markers colored/sized by score, with the auto-generated
// per-layer breakdown text shown on hover.
function ProspectivityTargetLayer({ targets }) {
  const map = useMap();
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    (targets || []).forEach((t) => {
      const marker = L.circleMarker([t.lat, t.lon], {
        radius: 8,
        color: "#2c2418",
        weight: 2,
        fillColor: "#f97316",
        fillOpacity: 0.3 + 0.6 * t.score,
      });
      marker.bindTooltip(`TARGET ${String(t.rank).padStart(2, "0")} — 점수 ${t.score.toFixed(2)}<br/>${t.explanation}`, {
        sticky: true,
      });
      group.addLayer(marker);
    });
  }, [targets]);

  return null;
}

// What a pinned value is called and measured in comes from
// lib/resultLabels.js (Project.sample_overlay_value's "label" field is the
// base value field or the derived-grid key) - the same table the legend
// and the contour labels use.

// Click-to-inspect: while active, every map click samples the currently
// displayed grid/derivative overlay at that exact point (bilinear
// interpolation - see Project.sample_overlay_value) and pins the value
// right there, so several points can be read and compared at once without
// leaving the map. Points accumulate until the toggle button is switched
// off, which clears them (see App.jsx's inspectPoints state).
function InspectLayer({ active, points, onPointClick }) {
  const map = useMapEvents({
    click: (e) => {
      if (!active) return;
      onPointClick && onPointClick(e.latlng.lat, e.latlng.lng);
    },
  });
  const groupRef = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    groupRef.current = group;
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const container = map.getContainer();
    container.style.cursor = active ? "crosshair" : "";
    return () => {
      container.style.cursor = "";
    };
  }, [active, map]);

  useEffect(() => {
    const group = groupRef.current;
    if (!group) return;
    group.clearLayers();
    for (const p of points || []) {
      const hasValue = p.in_bounds && p.value_nt != null;
      const info = resultInfo(p.label);
      const text = hasValue ? `${info.name}: ${p.value_nt.toFixed(info.digits ?? 2)} ${info.unit}`.trim() : `${info.name}: 자료 없음`;
      const icon = L.divIcon({
        className: "inspect-value-label",
        html:
          `<div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-100%);">` +
          `<div style="background:${hasValue ? "#2c2418" : "#8a7a5c"};color:white;font-size:11px;font-weight:700;` +
          `padding:2px 6px;border-radius:4px;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,0.4);">${text}</div>` +
          `<div style="width:0;height:0;border-left:4px solid transparent;border-right:4px solid transparent;` +
          `border-top:5px solid ${hasValue ? "#2c2418" : "#8a7a5c"};"></div>` +
          `</div>`,
        iconSize: [0, 0],
      });
      group.addLayer(L.marker([p.lat, p.lon], { icon, interactive: false }));
      group.addLayer(
        L.circleMarker([p.lat, p.lon], { radius: 3, color: "#2c2418", weight: 1, fillColor: "#f59e0b", fillOpacity: 1 })
      );
    }
  }, [points]);

  return null;
}

// Outlines the optional user-drawn display-boundary polygon (see App.jsx's
// boundaryPolygon state / api.js::setDisplayBoundary) so the user can see
// exactly what area grid interpolation/extrapolation is currently clipped
// to, on top of the automatic convex-hull cap the backend always applies.
function BoundaryLayer({ polygon }) {
  const map = useMap();
  const layerRef = useRef(null);

  useEffect(() => {
    if (layerRef.current) {
      layerRef.current.remove();
      layerRef.current = null;
    }
    if (!polygon || polygon.length < 3) return undefined;
    // The boundary is either one flat ring [[lat, lon], ...] (drawn by
    // hand, or auto-generated over a single survey block) or a list of
    // such rings when the survey splits into separate blocks - see
    // store.py::boundary_rings. L.polygon takes the nested form directly,
    // so both shapes render by passing the value through unchanged.
    const layer = L.polygon(polygon, {
      color: "#ea580c",
      weight: 2,
      dashArray: "6 4",
      fill: false,
      interactive: false,
    }).addTo(map);
    layerRef.current = layer;
    return () => {
      layer.remove();
      layerRef.current = null;
    };
  }, [polygon, map]);

  return null;
}

// Reports the current visible map bounds up to the parent (e.g. so the
// offline tile download panel can offer "use the area I'm currently
// looking at" instead of making the user type lat/lon by hand).
function BoundsWatcher({ onBoundsChange }) {
  const map = useMapEvents({
    moveend: () => onBoundsChange && onBoundsChange(map.getBounds()),
  });
  useEffect(() => {
    if (onBoundsChange) onBoundsChange(map.getBounds());
  }, [map, onBoundsChange]);
  return null;
}

// KIGAM geology sheets offered as map overlays. The scales are separate
// layers rather than one auto-switching layer, because which one to trust
// is the geologist's call: 1:50k is the detailed mapping but does not
// cover every island (measured: it returns an empty sheet over Dokdo),
// while 1:250k and 1:1M are complete.
// How far the map zooms in. Leaflet's default stops at 18 (about 0.5 m per
// screen pixel at Korea's latitude), which is where the public basemaps run
// out - but not the user's own data: a drone orthophoto registered as a
// reference layer is tiled by the backend down to its own pixel
// (local_raster.py, up to zoom 24, about 8 mm per pixel), and survey
// points 1 m apart need room too. Each layer says how deep its own tiles
// go (maxNativeZoom); past that Leaflet enlarges the deepest tile it has
// instead of asking the service for tiles that do not exist.
const MAP_MAX_ZOOM = 24;
const BASEMAP_NATIVE_ZOOM = { osm: 19, esri: 18, google: 20, esriOffline: 18, geology: 18 };

const GEOLOGY_LAYERS = [
  { source: "kigam_50k", name: "KIGAM 지질도 1:5만", minZoom: 9, zIndex: 300 },
  { source: "kigam_250k", name: "KIGAM 지질도 1:25만", minZoom: 7, zIndex: 299 },
  { source: "kigam_1m", name: "KIGAM 지질도 1:100만", minZoom: 5, zIndex: 298 },
  { source: "kigam_fault_50k", name: "KIGAM 단층 1:5만", minZoom: 9, zIndex: 310 },
];

const VECTOR_COLORS = ["#d62728", "#1f77b4", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf"];

function VectorLayer({ layer }) {
  const color = VECTOR_COLORS[Math.abs([...layer.name].reduce((h, c) => h + c.charCodeAt(0), 0)) % VECTOR_COLORS.length];
  const style = { color, weight: 2, opacity: layer.opacity, fillOpacity: 0.15 * layer.opacity };
  return (
    <>
      {layer.features.map((f, i) =>
        f.geometry === "Point" ? (
          <CircleMarker key={i} center={f.coordinates[0]} radius={7} pathOptions={{ ...style, fillColor: color, fillOpacity: 0.9 * layer.opacity }} pane="markerPane">
            <Tooltip permanent direction="right" offset={[8, 0]} opacity={layer.opacity}>{f.name}</Tooltip>
          </CircleMarker>
        ) : f.geometry === "LineString" ? (
          <Polyline key={i} positions={f.coordinates} pathOptions={style} pane="markerPane">
            <Tooltip sticky>{f.name}</Tooltip>
          </Polyline>
        ) : (
          <Polygon key={i} positions={f.holes?.length ? [f.coordinates, ...f.holes] : f.coordinates} pathOptions={style} pane="markerPane">
            <Tooltip sticky>{f.name}</Tooltip>
          </Polygon>
        )
      )}
    </>
  );
}

export default function MapView({
  points,
  colorRange,
  cmapName,
  overlay,
  showContours = true,
  gridOpacity,
  confidenceOverlay,
  showPointsOverGrid,
  overlayLayers,
  lines,
  showLineLabels,
  onHoverPoint,
  onPointClick,
  pointsClickable,
  selectedRunLatLngs,
  selectedRunFit,
  selectedRunFitKey,
  drawMode,
  drawShapeType,
  onShapeDrawn,
  eulerSolutions,
  detectedTargets,
  multiscaleEdgePoints,
  lineaments,
  tiltDepthPoints,
  analyticSignalDepthPoints,
  contacts,
  geologyUnits,
  inversionBlocks,
  prospectivityTargets,
  prospectivityOverlay,
  onBoundsChange,
  overlayKind,
  fitKey,
  inspectMode,
  inspectPoints,
  onInspectClick,
  measureMode,
  measurements,
  onMeasureShapeDrawn,
  structureScanResult,
  anomalyCandidateResult,
  anomalyCandidateRemovalMethod,
  selectedAnomalyCandidateIndices,
  selectedStructurePolygonIndices,
  selectedStructureAnomalyIndices,
  boundaryMode,
  boundaryPolygon,
  onBoundaryDrawn,
  flyToTarget,
  geologyOpacity,
}) {
  const center = useMemo(() => [36.3, 127.8], []);
  const pointsVisible = !overlay || showPointsOverGrid;

  return (
    <MapContainer center={center} zoom={7} maxZoom={MAP_MAX_ZOOM} style={{ height: "100%", width: "100%" }} preferCanvas>
      {onBoundsChange && <BoundsWatcher onBoundsChange={onBoundsChange} />}
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="OpenStreetMap">
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            maxNativeZoom={BASEMAP_NATIVE_ZOOM.osm}
            maxZoom={MAP_MAX_ZOOM}
          />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Esri World Imagery (위성)">
          <TileLayer
            attribution="Tiles &copy; Esri"
            url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            maxNativeZoom={BASEMAP_NATIVE_ZOOM.esri}
            maxZoom={MAP_MAX_ZOOM}
          />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Google 위성 (비공식 타일, ToS 주의)">
          <TileLayer
            attribution="&copy; Google"
            url="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}"
            maxNativeZoom={BASEMAP_NATIVE_ZOOM.google}
            maxZoom={MAP_MAX_ZOOM}
          />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Esri 위성 (오프라인 캐시)">
          <TileLayer
            attribution="Tiles &copy; Esri (오프라인 캐시)"
            url="/api/tiles/esri/{z}/{x}/{y}"
            maxNativeZoom={BASEMAP_NATIVE_ZOOM.esriOffline}
            maxZoom={MAP_MAX_ZOOM}
          />
        </LayersControl.BaseLayer>

        {/* KIGAM geology, drawn through this app's own tile endpoint: the
            service is WMS, and the backend turns each tile into the
            GetMap request that covers it (processing/tile_cache.py). That
            also means these cache and work offline like any basemap, and
            that the browser never talks to the service directly - it sits
            behind a filter that refuses anything not shaped like a
            browser. minZoom keeps a 1:50k sheet from being asked to draw
            the whole country into one tile. */}
        {GEOLOGY_LAYERS.map((layer) => (
          <LayersControl.Overlay key={layer.source} name={layer.name}>
            <TileLayer
              url={`/api/tiles/${layer.source}/{z}/{x}/{y}`}
              attribution="지질도 &copy; KIGAM 지오빅데이터 오픈플랫폼"
              minZoom={layer.minZoom}
              maxNativeZoom={BASEMAP_NATIVE_ZOOM.geology}
              maxZoom={MAP_MAX_ZOOM}
              opacity={geologyOpacity ?? 0.6}
              zIndex={layer.zIndex}
            />
          </LayersControl.Overlay>
        ))}
      </LayersControl>

      <FitBounds points={points} fitKey={fitKey} />
      <FlyToTarget target={flyToTarget} />

      {/* user-uploaded reference layers (e.g. GeoTIFF geology maps, or a
          pre-tiled local folder for large orthophotos), bottom to top */}
      {(overlayLayers || [])
        .filter((l) => l.visible && !l.unavailable)
        .map((l) =>
          l.type === "tiles" ? (
            <TileLayer
              key={l.id}
              url={`/api/local-tiles/${l.tile_layer_id}/{z}/{x}/{y}`}
              bounds={l.bounds}
              minZoom={l.min_zoom}
              maxNativeZoom={l.max_zoom}
              maxZoom={MAP_MAX_ZOOM}
              opacity={l.opacity}
              pane="overlayPane"
            />
          ) : l.type === "raster" ? (
            // a GeoTIFF on disk, tiled on demand by the backend
            <TileLayer
              key={l.id}
              url={`/api/local-rasters/${l.raster_layer_id}/{z}/{x}/{y}`}
              bounds={l.bounds}
              minZoom={l.min_zoom}
              maxNativeZoom={l.max_zoom}
              maxZoom={MAP_MAX_ZOOM}
              opacity={l.opacity}
              pane="overlayPane"
            />
          ) : l.type === "vector" ? (
            // drill holes, sample sites, outlines: points as labelled
            // markers, lines and polygons as outlines (markerPane so the
            // labels sit above the grid image and the survey points)
            <VectorLayer key={l.id} layer={l} />
          ) : (
            <ImageOverlay key={l.id} url={l.image_data_url} bounds={l.bounds} opacity={l.opacity} />
          )
        )}

      {overlay &&
        (overlay.topleft && overlay.topright && overlay.bottomleft ? (
          <RotatedImageOverlay
            url={overlay.image_data_url}
            topleft={overlay.topleft}
            topright={overlay.topright}
            bottomleft={overlay.bottomleft}
            opacity={gridOpacity}
          />
        ) : (
          // Fallback for an overlay response that doesn't carry corner
          // points (shouldn't happen from this app's own backend, but
          // keeps this resilient rather than rendering nothing).
          <ImageOverlay url={overlay.image_data_url} bounds={overlay.bounds} opacity={gridOpacity} />
        ))}
      {overlay?.contours && showContours !== false && <ContourLayer contours={overlay.contours} kind={overlayKind} />}
      {overlay?.boundary_margin?.outline?.length > 0 && (
        <BoundaryMarginLayer outline={overlay.boundary_margin.outline} />
      )}

      {confidenceOverlay &&
        (confidenceOverlay.topleft && confidenceOverlay.topright && confidenceOverlay.bottomleft ? (
          <RotatedImageOverlay
            url={confidenceOverlay.image_data_url}
            topleft={confidenceOverlay.topleft}
            topright={confidenceOverlay.topright}
            bottomleft={confidenceOverlay.bottomleft}
            opacity={0.7}
          />
        ) : (
          <ImageOverlay url={confidenceOverlay.image_data_url} bounds={confidenceOverlay.bounds} opacity={0.7} />
        ))}

      {/* colorRange here is the *displayed grid's* range (see App.jsx's
          legendRange), not the raw point min/max: the points sit on top of
          that image, so anything else makes every flight line a stripe of
          the wrong color. Over an image of another quantity (AS, a tilt
          angle, a slice, a grid with its background removed) that range
          is not theirs at all, and they are drawn in one colour. */}
      <PointLayer
        points={pointsVisible ? points : []}
        vmin={colorRange.vmin}
        vmax={colorRange.vmax}
        cmapName={overlay?.cmap || cmapName}
        colorStops={overlay?.color_stops}
        plain={!pointsShareOverlayScale(overlayKind, overlay)}
        onHover={onHoverPoint}
        onClick={onPointClick}
        clickable={pointsClickable}
      />
      <RunHighlightLayer latlngs={pointsVisible ? selectedRunLatLngs : null} fit={selectedRunFit} fitKey={selectedRunFitKey} />

      <LineLabels lines={lines} visible={showLineLabels} />

      {eulerSolutions && <EulerLayer solutions={eulerSolutions} />}
      {detectedTargets && <TargetDetectionLayer targets={detectedTargets} />}
      {multiscaleEdgePoints && <MultiscaleEdgeLayer points={multiscaleEdgePoints} />}
      {lineaments && <LineamentLayer lineaments={lineaments} />}
      {tiltDepthPoints && <DepthEstimationLayer points={tiltDepthPoints} color="#8a4f18" />}
      {analyticSignalDepthPoints && <DepthEstimationLayer points={analyticSignalDepthPoints} color="#7c3aed" />}
      {contacts && <ContactLayer contacts={contacts} />}
      <GeologyUnitLayer geojson={geologyUnits} />
      <InversionBlockLayer units={inversionBlocks} />
      {prospectivityOverlay &&
        (prospectivityOverlay.topleft && prospectivityOverlay.topright && prospectivityOverlay.bottomleft ? (
          <RotatedImageOverlay
            url={prospectivityOverlay.image_data_url}
            topleft={prospectivityOverlay.topleft}
            topright={prospectivityOverlay.topright}
            bottomleft={prospectivityOverlay.bottomleft}
            opacity={0.6}
          />
        ) : (
          <ImageOverlay url={prospectivityOverlay.image_data_url} bounds={prospectivityOverlay.bounds} opacity={0.6} />
        ))}
      {prospectivityTargets && <ProspectivityTargetLayer targets={prospectivityTargets} />}
      {anomalyCandidateResult && (
        <AnomalyCandidateLayer
          result={anomalyCandidateResult}
          selectedIndices={selectedAnomalyCandidateIndices}
          removalMethod={anomalyCandidateRemovalMethod}
        />
      )}
      {structureScanResult && (
        <StructureCandidateLayer
          result={structureScanResult}
          selectedPolygonIndices={selectedStructurePolygonIndices}
          selectedAnomalyIndices={selectedStructureAnomalyIndices}
        />
      )}

      <DrawControl enabled={drawMode} shapeType={drawShapeType} onShapeDrawn={onShapeDrawn} />
      <DrawControl
        enabled={!!measureMode}
        shapeType={measureMode === "distance" ? "polyline" : "polygon"}
        onShapeDrawn={onMeasureShapeDrawn}
        repeatMode
      />
      <DrawControl enabled={!!boundaryMode} shapeType="polygon" onShapeDrawn={onBoundaryDrawn} />
      <BoundaryLayer polygon={boundaryPolygon} />
      <InspectLayer active={inspectMode} points={inspectPoints} onPointClick={onInspectClick} />
      <MeasureLayer measurements={measurements} />
      <ScaleControl position="bottomright" imperial={false} />
      <NorthArrow />
    </MapContainer>
  );
}
