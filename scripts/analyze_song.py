#!/usr/bin/env python3
"""
analyze_song.py — Ultra-fast audio intelligence for Song Music Video mode.

Decodes any input audio file (mp3/wav/m4a/flac/ogg) via ffmpeg into:
  - audio_48k.wav (48 kHz stereo PCM, used for final mastering & muxing)
  - audio_16k.wav (16 kHz mono PCM, used for fast Whisper lyrics sync)
  - audio_envelope.json (per-frame rms, bass, mid, high, beat_hit, bpm)
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys

import numpy as np
from scipy.io import wavfile


def run(cmd):
    print("+ " + " ".join(str(c) for c in cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-8:]
        raise RuntimeError(f"Command failed:\n" + "\n".join(tail))
    return proc


def require(tool):
    if not shutil.which(tool):
        raise RuntimeError(f"Required tool not found on PATH: {tool}")


def normalize_curve(arr, pct=96.0, smooth=0.35):
    if arr.size == 0:
        return arr
    hi = float(np.percentile(arr, pct))
    if hi <= 1e-9:
        return np.zeros_like(arr)
    out = np.clip(arr / hi, 0.0, 1.0)
    if smooth > 0.0 and out.size > 1:
        sm = np.empty_like(out)
        sm[0] = out[0]
        a = 1.0 - smooth
        for i in range(1, out.size):
            sm[i] = a * out[i] + smooth * sm[i - 1]
        out = sm
    return out


def compute_envelope(wav_path, fps=30):
    sr, data = wavfile.read(wav_path)
    if data.dtype == np.int16:
        samples = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        samples = data.astype(np.float32) / 2147483648.0
    else:
        samples = data.astype(np.float32)
    if samples.ndim > 1:
        mono = np.mean(samples, axis=1)
    else:
        mono = samples

    duration_s = float(len(mono)) / float(sr)
    total_frames = max(1, int(math.ceil(duration_s * fps)))
    hop = max(1, int(round(sr / float(fps))))
    win_len = 2048
    hann = np.hanning(win_len).astype(np.float32)
    freqs = np.fft.rfftfreq(win_len, d=1.0 / float(sr))

    bass_mask = (freqs >= 20.0) & (freqs <= 145.0)
    mid_mask = (freqs > 145.0) & (freqs <= 3200.0)
    high_mask = (freqs > 3200.0) & (freqs <= 12000.0)

    rms_raw = np.zeros(total_frames, dtype=np.float32)
    bass_raw = np.zeros(total_frames, dtype=np.float32)
    mid_raw = np.zeros(total_frames, dtype=np.float32)
    high_raw = np.zeros(total_frames, dtype=np.float32)
    flux_raw = np.zeros(total_frames, dtype=np.float32)

    prev_mag = None
    padded = np.pad(mono, (win_len // 2, win_len // 2))

    for f in range(total_frames):
        center = min(len(mono) - 1, int(round((f + 0.5) * sr / float(fps))))
        seg = padded[center : center + win_len]
        if len(seg) < win_len:
            seg = np.pad(seg, (0, win_len - len(seg)))
        rms_raw[f] = float(np.sqrt(np.mean(seg * seg) + 1e-12))

        spec = np.abs(np.fft.rfft(seg * hann))
        bass_raw[f] = float(np.sqrt(np.mean(spec[bass_mask] ** 2) + 1e-12))
        mid_raw[f] = float(np.sqrt(np.mean(spec[mid_mask] ** 2) + 1e-12))
        high_raw[f] = float(np.sqrt(np.mean(spec[high_mask] ** 2) + 1e-12))

        if prev_mag is not None:
            diff = np.maximum(0.0, spec - prev_mag)
            flux_raw[f] = float(np.sum(diff[bass_mask | mid_mask]))
        prev_mag = spec

    rms = normalize_curve(rms_raw, pct=95.0, smooth=0.30)
    bass = normalize_curve(bass_raw, pct=95.0, smooth=0.25)
    mid = normalize_curve(mid_raw, pct=95.0, smooth=0.28)
    high = normalize_curve(high_raw, pct=95.0, smooth=0.25)

    # Beat hit curve: local flux + bass surge -> sharp peak with fast decay
    flux_norm = normalize_curve(flux_raw, pct=96.0, smooth=0.0)
    bass_diff = np.maximum(0.0, np.diff(bass, prepend=bass[0]))
    onset = np.clip(0.65 * flux_norm + 1.4 * bass_diff, 0.0, 1.5)

    # Local adaptive thresholding for crisp punch triggers
    win = max(5, int(round(fps * 0.4)))
    beat_hit = np.zeros(total_frames, dtype=np.float32)
    decay = 0.78 if fps <= 35 else 0.88
    cool = max(2, int(round(fps * 0.16)))
    last_hit = -cool
    cur_val = 0.0
    for f in range(total_frames):
        lo = max(0, f - win)
        hi = min(total_frames, f + win + 1)
        local_mean = float(np.mean(onset[lo:hi]))
        if onset[f] > max(0.28, local_mean * 1.45) and (f - last_hit) >= cool:
            cur_val = min(1.0, float(onset[f]))
            last_hit = f
        else:
            cur_val *= decay
        beat_hit[f] = cur_val

    # Estimate BPM from autocorrelation of onset
    bpm = 120.0
    if total_frames > fps * 4:
        ac_src = onset - np.mean(onset)
        ac = np.correlate(ac_src, ac_src, mode="full")[len(ac_src) - 1 :]
        min_lag = max(1, int(round(fps * 60.0 / 180.0)))
        max_lag = min(len(ac) - 1, int(round(fps * 60.0 / 65.0)))
        if max_lag > min_lag:
            best_lag = min_lag + int(np.argmax(ac[min_lag : max_lag + 1]))
            bpm = round(60.0 * fps / float(best_lag), 1)

    return {
        "duration_s": round(duration_s, 3),
        "fps": fps,
        "total_frames": total_frames,
        "bpm": bpm,
        "rms": [round(float(x), 3) for x in rms],
        "bass": [round(float(x), 3) for x in bass],
        "mid": [round(float(x), 3) for x in mid],
        "high": [round(float(x), 3) for x in high],
        "beat_hit": [round(float(x), 3) for x in beat_hit],
    }


def main():
    p = argparse.ArgumentParser(description="Analyze song audio and extract frame-level beat/energy curves.")
    p.add_argument("--audio", required=True, help="Input audio path (mp3/wav/m4a/flac)")
    p.add_argument("--out-dir", required=True, help="Output directory")
    p.add_argument("--fps", type=int, default=30, help="Target video FPS (30 or 60)")
    p.add_argument("--max-sec", type=float, default=0.0, help="Optional trim duration in seconds (0 = full song)")
    args = p.parse_args()

    require("ffmpeg")
    if not os.path.exists(args.audio):
        raise FileNotFoundError(f"Audio file not found: {args.audio}")

    os.makedirs(args.out_dir, exist_ok=True)
    wav_48k = os.path.join(args.out_dir, "audio_48k.wav")
    wav_16k = os.path.join(args.out_dir, "audio_16k.wav")
    env_json = os.path.join(args.out_dir, "audio_envelope.json")

    trim_args = ["-t", str(args.max_sec)] if args.max_sec and args.max_sec > 0 else []
    run([
        "ffmpeg", "-y", "-v", "error", "-i", args.audio, *trim_args,
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=7",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", wav_48k,
    ])
    run([
        "ffmpeg", "-y", "-v", "error", "-i", wav_48k,
        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav_16k,
    ])

    env = compute_envelope(wav_48k, fps=args.fps)
    env["audio_48k"] = wav_48k
    env["audio_16k"] = wav_16k
    with open(env_json, "w", encoding="utf-8") as fh:
        json.dump(env, fh)

    print(f"Analyzed song: {env['duration_s']}s | {env['total_frames']}f @ {args.fps}fps | est BPM={env['bpm']}")
    print(f"Saved: {env_json}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
