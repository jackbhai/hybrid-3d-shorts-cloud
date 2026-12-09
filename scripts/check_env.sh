#!/usr/bin/env bash
set -euo pipefail

echo "=== Hybrid 3D Explainer Shorts: Environment Check ==="

find_bin() {
  local name="$1"
  if command -v "$name" >/dev/null 2>&1; then
    command -v "$name"
  elif [[ -x "/opt/homebrew/bin/$name" ]]; then
    echo "/opt/homebrew/bin/$name"
  elif [[ -x "/Applications/Blender.app/Contents/MacOS/Blender" && "$name" == "blender" ]]; then
    echo "/Applications/Blender.app/Contents/MacOS/Blender"
  else
    return 1
  fi
}

BLENDER_BIN="$(find_bin blender || true)"
FFMPEG_BIN="$(find_bin ffmpeg || true)"
FFPROBE_BIN="$(find_bin ffprobe || true)"
PY_BIN="${PYTHON_BIN:-$(command -v python3 || true)}"

echo "blender : ${BLENDER_BIN:-MISSING (install Blender 4.x/5.x)}"
echo "ffmpeg  : ${FFMPEG_BIN:-MISSING (brew install ffmpeg)}"
echo "ffprobe : ${FFPROBE_BIN:-MISSING (bundled with ffmpeg)}"
echo "python3 : ${PY_BIN:-MISSING}"

if [[ -n "$BLENDER_BIN" ]]; then
  "$BLENDER_BIN" --version | head -n 1 || true
fi

if [[ -n "$PY_BIN" ]]; then
  "$PY_BIN" -c '
import importlib.util
for pkg in ("numpy", "soundfile", "mlx", "mlx_audio"):
    found = importlib.util.find_spec(pkg) is not None
    print(f"py.{pkg:10s}:", "OK" if found else "NOT INSTALLED (optional unless cloning voice locally via MLX)")
' || true
fi
