#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 4 ]]; then
  echo "Usage: $0 <main_frames_dir> <outro_frames_dir> <voice_with_outro_wav> <out_mp4> [fps=30]"
  exit 1
fi

MAIN_FRAMES="$1"
OUTRO_FRAMES="$2"
VOICE_WAV="$3"
OUT_MP4="$4"
FPS="${5:-30}"

FFMPEG_BIN="$(command -v ffmpeg || echo /opt/homebrew/bin/ffmpeg)"
FFPROBE_BIN="$(command -v ffprobe || echo /opt/homebrew/bin/ffprobe)"

mkdir -p "$(dirname "$OUT_MP4")"

"$FFMPEG_BIN" -y \
  -framerate "$FPS" -start_number 1 -i "${MAIN_FRAMES}/frame_%04d.png" \
  -framerate "$FPS" -start_number 1 -i "${OUTRO_FRAMES}/frame_%04d.png" \
  -i "${VOICE_WAV}" \
  -filter_complex "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p[v]" \
  -map "[v]" -map "2:a" \
  -c:v libx264 -preset medium -crf 18 -r "$FPS" \
  -c:a aac -b:a 192k -ar 48000 \
  -movflags +faststart -shortest \
  "${OUT_MP4}"

"$FFPROBE_BIN" -v error -show_format -show_streams "${OUT_MP4}"
