#!/usr/bin/env python3
"""
generate_edge_tts.py — Cloud-friendly TTS for hybrid-3d-explainer-shorts.

The original skill synthesizes narration with Chatterbox MLX, which only runs
on Apple Silicon Macs. GitHub Actions runners are Linux, so this helper uses
Microsoft Edge TTS (`edge-tts`, free, no API key) instead:

  1. Reads a project config.json (name, lang_code, beats, optional voice).
  2. Synthesizes each beat separately with the edge-tts CLI.
  3. Converts every beat MP3 to 48 kHz mono WAV (pcm_s16le) via ffmpeg.
  4. Measures each beat's EXACT duration with ffprobe.
  5. Concatenates the beats with a fixed silence gap into base_voice.wav.
  6. Writes edge_beats.json with exact per-beat start/end times and the
     30 fps frame cuts [1, c2, c3, c4] derived from those exact times.
  7. If the config has a cta_line, also synthesizes it to cta_voice.wav
     (same voice/format) and records cta_duration_s in edge_beats.json —
     the workflow mixes it into the outro window of voice_with_outro.wav
     so the subscribe outro has a spoken CTA, not SFX only (v7).

The resulting base_voice.wav (48 kHz mono) is exactly what
scripts/synthesize_voice.py expects for its --base-wav mode (outro SFX mix +
<name>_beats.json metadata). The scene script should prefer the exact cuts
from edge_beats.json over the uniform-split cuts in <name>_beats.json.

Usage:
    python scripts/generate_edge_tts.py \
        --config shorts/sample_click_pen/config.json \
        --out-dir build/sample_click_pen/audio

Exit code is non-zero on any failure — there is NO silent fallback voice.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

FPS = 30
SAMPLE_RATE = 48000
GAP_SEC = 0.15  # silence inserted between consecutive beats

VOICE_MAP = {
    "hi": "hi-IN-MadhurNeural",        # Hindi (male, energetic)
    "en": "en-US-ChristopherNeural",   # English (US male)
    "en-in": "en-IN-PrabhatNeural",
    "mr": "mr-IN-ManoharNeural",
    "pa": "pa-IN-GurpreetNeural",
    "ta": "ta-IN-ValluvarNeural",
    "te": "te-IN-MohanNeural",
    "bn": "bn-IN-BashkarNeural",
    "ur": "ur-PK-AsadNeural",
}
DEFAULT_VOICE = "en-US-ChristopherNeural"


def run(cmd, **kwargs):
    """Run a command, raising a clear error on failure."""
    print("+ " + " ".join(str(c) for c in cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, **kwargs)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-8:]
        raise RuntimeError(
            f"Command failed (exit {proc.returncode}): {' '.join(str(c) for c in cmd)}\n"
            + "\n".join(tail)
        )
    return proc

def run_edge_tts(cmd, attempts=4):
    """Edge TTS kabhi-kabhi ConnectionClosedBeforeAudio (1006) se girta hai —
    Microsoft service ki temporary ghalti/rate-limit. Backoff ke saath retry."""
    import time
    last = None
    for a in range(1, attempts + 1):
        try:
            return run(cmd)
        except RuntimeError as exc:
            last = exc
            if a < attempts:
                wait = 5 * (3 ** (a - 1))
                print(f"edge-tts attempt {a} failed, {wait}s baad retry...")
                time.sleep(wait)
    raise last


def require(tool):
    path = shutil.which(tool)
    if not path:
        raise RuntimeError(f"Required tool not found on PATH: {tool}")
    return path


def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


def main():
    parser = argparse.ArgumentParser(description="Generate narration WAV + exact beat cuts with Edge TTS.")
    parser.add_argument("--config", required=True, help="Project config.json")
    parser.add_argument("--out-dir", required=True, help="Output directory for audio + edge_beats.json")
    parser.add_argument("--gap-sec", type=float, default=GAP_SEC, help="Silence gap between beats (s)")
    args = parser.parse_args()

    require("ffmpeg")
    require("ffprobe")

    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)

    name = cfg.get("name", "short_01")
    lang_code = str(cfg.get("lang_code", "en")).lower()
    beats = cfg.get("beats") or []
    if not beats:
        raise RuntimeError("Config has no 'beats' list — nothing to synthesize.")
    voice = cfg.get("voice") or VOICE_MAP.get(lang_code, DEFAULT_VOICE)

    os.makedirs(args.out_dir, exist_ok=True)
    work_dir = os.path.join(args.out_dir, "edge_tts_work")
    os.makedirs(work_dir, exist_ok=True)

    print(f"Project : {name}")
    print(f"Language: {lang_code}  Voice: {voice}")
    print(f"Beats   : {len(beats)}  Gap: {args.gap_sec}s  Target: {SAMPLE_RATE} Hz mono WAV")

    beat_wavs = []
    beat_meta = []
    cursor = 0.0

    for i, text in enumerate(beats):
        idx = i + 1
        mp3_path = os.path.join(work_dir, f"beat_{idx}.mp3")
        wav_path = os.path.join(work_dir, f"beat_{idx}.wav")

        # 1) Synthesize this beat with Edge TTS (needs network; fails loudly).
        try:
            run_edge_tts([sys.executable, "-m", "edge_tts",
                 "--voice", voice, "--text", text,
                 "--write-media", mp3_path])
        except RuntimeError as exc:
            raise RuntimeError(
                f"edge-tts failed on beat {idx}. Edge TTS needs internet access "
                f"to Microsoft speech servers. Original error:\n{exc}"
            ) from exc
        if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) == 0:
            raise RuntimeError(f"edge-tts produced no audio for beat {idx}: {mp3_path}")

        # 2) Convert to the exact format synthesize_voice.py --base-wav expects.
        run(["ffmpeg", "-y", "-v", "error", "-i", mp3_path,
             "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", wav_path])

        # 3) Measure exact duration.
        dur = probe_duration(wav_path)
        beat_wavs.append(wav_path)
        beat_meta.append({
            "beat": idx,
            "text": text,
            "start_s": round(cursor, 3),
            "end_s": round(cursor + dur, 3),
            "duration_s": round(dur, 3),
        })
        print(f"  beat {idx}: {dur:.3f}s  [{cursor:.3f} -> {cursor + dur:.3f}]")
        cursor += dur
        if i < len(beats) - 1:
            cursor += args.gap_sec

    total_duration = cursor

    # 4) Build the silence gap clip once.
    gap_wav = os.path.join(work_dir, "gap.wav")
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", f"anullsrc=r={SAMPLE_RATE}:cl=mono", "-t", str(args.gap_sec),
         "-c:a", "pcm_s16le", gap_wav])

    # 5) Concatenate: beat, gap, beat, gap, ... -> base_voice.wav
    concat_list = os.path.join(work_dir, "concat.txt")
    with open(concat_list, "w", encoding="utf-8") as fh:
        for i, wav in enumerate(beat_wavs):
            fh.write(f"file '{os.path.abspath(wav)}'\n")
            if i < len(beat_wavs) - 1:
                fh.write(f"file '{os.path.abspath(gap_wav)}'\n")

    base_wav = os.path.join(args.out_dir, "base_voice.wav")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", concat_list, "-ar", str(SAMPLE_RATE), "-ac", "1",
         "-c:a", "pcm_s16le", base_wav])

    measured_total = probe_duration(base_wav)

    # 5b) Optional spoken CTA for the outro window (v7). Same voice and
    # format as the beats; the workflow delays + mixes it over the outro
    # SFX in voice_with_outro.wav. Missing cta_line -> skipped silently.
    cta_duration = None
    cta_line = (cfg.get("cta_line") or "").strip()
    if cta_line:
        cta_mp3 = os.path.join(work_dir, "cta.mp3")
        cta_wav = os.path.join(work_dir, "cta.wav")
        try:
            run_edge_tts([sys.executable, "-m", "edge_tts",
                 "--voice", voice, "--text", cta_line,
                 "--write-media", cta_mp3])
        except RuntimeError as exc:
            raise RuntimeError(
                f"edge-tts failed on cta_line. Original error:\n{exc}"
            ) from exc
        if not os.path.exists(cta_mp3) or os.path.getsize(cta_mp3) == 0:
            raise RuntimeError(f"edge-tts produced no audio for cta_line: {cta_mp3}")
        run(["ffmpeg", "-y", "-v", "error", "-i", cta_mp3,
             "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", cta_wav])
        cta_duration = probe_duration(cta_wav)
        cta_out = os.path.join(args.out_dir, "cta_voice.wav")
        shutil.copyfile(cta_wav, cta_out)
        print(f"  cta: {cta_duration:.3f}s -> {cta_out}")

    # 6) Exact frame cuts at 30 fps: frame numbering starts at 1, and a beat
    #    starting at t seconds begins on frame floor(t*30)+1. This matches the
    #    convention used by synthesize_voice.py (round(start*fps)+1 is within
    #    one frame; floor keeps cuts on the first frame of the new beat).
    cuts_frames = [1] + [int(b["start_s"] * FPS) + 1 for b in beat_meta[1:]]

    meta = {
        "name": name,
        "lang_code": lang_code,
        "voice": voice,
        "fps": FPS,
        "sample_rate": SAMPLE_RATE,
        "gap_sec": args.gap_sec,
        "beats": beat_meta,
        "total_duration_s": round(measured_total, 3),
        "cuts_frames": cuts_frames,
        "cta_duration_s": round(cta_duration, 3) if cta_duration else None,
    }
    beats_json = os.path.join(args.out_dir, "edge_beats.json")
    with open(beats_json, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)

    print("\n=== Edge TTS summary ===")
    print(f"base voice : {base_wav} ({measured_total:.3f}s @ {SAMPLE_RATE} Hz mono)")
    print(f"beats json : {beats_json}")
    print(f"cuts (30fps frames): {cuts_frames}")
    if cta_duration:
        print(f"cta voice          : cta_voice.wav ({cta_duration:.3f}s)")
    print(f"total main frames  : {int(round(measured_total * FPS))}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - top-level clear error reporting
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)
