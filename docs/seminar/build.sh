#!/bin/bash
# One command for the whole deck:  bash docs/seminar/build.sh
#   pptx (build_deck.js) -> pdf (PowerPoint) -> page PNGs under qa/
# With "figures" as the first argument the figures are made again first:
#   bash docs/seminar/build.sh figures          (uses the cached processing results)
#   bash docs/seminar/build.sh figures --fresh  (reprocesses Andong and Gasado from the raw files)
# Which copy of the program the figure scripts run is MAGNETIC_ROOT (default C:\magnetic).
set -e
cd "$(dirname "$0")"
export PATH="/c/Program Files/nodejs:$PATH"
export PYTHONIOENCODING=utf-8
export PPTX_SKILL_DIR="${PPTX_SKILL_DIR:-C:/Users/Eunseok Bang/AppData/Local/Claude-Data/claude_pzs8sxrjxfjjc/local-agent-mode-sessions/skills-plugin/886b004f-3df7-44b8-9fba-19d56b775716/d0c8f276-23d6-482a-9864-3ac9b7b5d9d9/skills/pptx}"
export NODE_PATH="$(pwd -W 2>/dev/null || pwd)/node_modules"
if [ "$1" = "figures" ]; then
  shift
  for script in make_figures_andong.py make_figures_gasado.py make_figures_methods.py; do
    python "$script" "$@" 2>&1 | grep -v "Warning\|warn(\|tight_layout\|savefig" | tail -4
  done
fi
node build_deck.js 2>&1 | grep -v "^\s*at " | tail -3
HERE_WIN="$(cygpath -w "$(pwd)")"
powershell -NoProfile -ExecutionPolicy Bypass -File export_pdf.ps1 -Pptx "$HERE_WIN\\DroneMag_Studio_세미나.pptx" -Pdf "$HERE_WIN\\DroneMag_Studio_세미나.pdf" 2>&1 | tail -1
python render_pages.py "DroneMag_Studio_세미나.pdf" 70
