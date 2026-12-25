// What the recognised drone file formats are called on screen. The keys
// are the names the loader gives them (backend io_/drone_loader.py,
// _detect_format); the screen shows the label, never the key.
// Tested in droneFormats.test.js.

const DRONE_FORMAT_LABELS = {
  generic: "일반 로거 CSV (Geometrics MagArrow 등)",
  sensys_r3_raw: "SENSYS MagDrone R3 원본 로그",
  sensys_r3_asc: "SENSYS MagDrone R3 ASC",
  sensys_r1: "SENSYS MagDrone R1",
  microinfinity: "MicroInfinity Mag",
};

export function droneFormatLabel(format) {
  return DRONE_FORMAT_LABELS[format] || "그 밖의 형식";
}

// The formats of the uploaded files as one line, each label once.
export function droneFormatsText(formats) {
  return [...new Set((formats || []).map(droneFormatLabel))].join(", ");
}
