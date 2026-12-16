#!/bin/bash
set -euo pipefail

PROJECT_DIR="/Users/USER/project/leo-studio/projects/epang-palace"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
PYTHON="/opt/homebrew/bin/python3.13"
LOG_FILE="$PROJECT_DIR/renders/native24_overnight.log"

mkdir -p "$PROJECT_DIR/renders/frames_native24"

{
  echo "============================================================"
  echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Starting Epang Palace Native 24fps (2160f) Full Render"
  echo "============================================================"

  for CHUNK in act1 act2 act35 act6 act7; do
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] >>> Running chunk: $CHUNK"
    caffeinate -i "$BLENDER" --factory-startup --background \
      "$PROJECT_DIR/epang_palace_master.blend" \
      --python "$PROJECT_DIR/scripts/render_native_24fps.py" \
      -- "$CHUNK" 1920 1080 14 22
  done

  echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] >>> All 5 chunks finished. Assembling native 24fps 4K deliverables..."
  caffeinate -i "$PYTHON" "$PROJECT_DIR/scripts/assemble_4k_native24.py"

  echo "============================================================"
  echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] ALL DONE! Native 24fps 4K silent & subtitled videos delivered."
  echo "============================================================"
} 2>&1 | tee -a "$LOG_FILE"
