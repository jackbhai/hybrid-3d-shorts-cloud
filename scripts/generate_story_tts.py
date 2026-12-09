#!/usr/bin/env python3
"""
generate_story_tts.py — Story Mode TTS + Cinematic Sound Design + WordBoundary timings.

Synthesizes scene-by-scene Edge-TTS narration with WordBoundary timestamps,
layers a warm atmospheric cinema drone bed (-23 dB) + synthesized scene-cut
whoosh & sub-bass impact booms at every cut, mixes outro SFX + spoken CTA,
and outputs:
  - base_voice.wav (48 kHz mono mastered story track with SFX & drone)
  - <name>_voice_with_outro.wav (48 kHz mono, full track + 3D outro SFX/CTA)
  - edge_beats.json (exact cuts_frames + all_words for animated story captions)
  - <name>_beats.json (main_frames, outro_frames, total_frames)
"""

import argparse
import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import sys

import numpy as np
import soundfile as sf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
from synthesize_voice import mix_outro  # noqa: E402

SAMPLE_RATE = 48000
GAP_SEC = 0.22
TICKS_PER_SEC = 10_000_000.0

VOICE_MAP = {
    "hi": "hi-IN-MadhurNeural",
    "hi-f": "hi-IN-SwaraNeural",
    "en": "en-US-ChristopherNeural",
    "en-in": "en-IN-PrabhatNeural",
    "mr": "mr-IN-ManoharNeural",
    "pa": "pa-IN-GurpreetNeural",
    "ta": "ta-IN-ValluvarNeural",
    "te": "te-IN-MohanNeural",
    "bn": "bn-IN-BashkarNeural",
    "ur": "ur-PK-AsadNeural",
}
DEFAULT_VOICE = "en-US-ChristopherNeural"


def run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-8:]
        raise RuntimeError("Command failed:\n" + "\n".join(tail))
    return proc


def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


def split_words_proportional(text, start_s, dur_s):
    tokens = [t for t in re.split(r"\s+", text.strip()) if t]
    if not tokens:
        return []
    weights = [max(1, len(re.sub(r"[^\w]", "", t)) or len(t)) for t in tokens]
    total_w = float(sum(weights))
    words, cur = [], start_s
    for tok, w in zip(tokens, weights):
        wd = dur_s * (w / total_w)
        words.append({"word": tok, "start_s": round(cur, 3), "end_s": round(cur + wd, 3)})
        cur += wd
    return words


async def _synth_async(text, voice, rate, mp3_path):
    import edge_tts

    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text, voice, rate=rate)

    words = []
    with open(mp3_path, "wb") as fh:
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                fh.write(chunk["data"])
            elif chunk.get("type") == "WordBoundary":
                w_start = float(chunk["offset"]) / TICKS_PER_SEC
                w_dur = max(0.05, float(chunk["duration"]) / TICKS_PER_SEC)
                w_text = str(chunk.get("text", "")).strip()
                if w_text:
                    words.append({"word": w_text, "start_s": w_start, "end_s": w_start + w_dur})
    return words


def synth_clip(text, voice, rate, mp3_path, wav_path):
    raw_words = asyncio.run(_synth_async(text, voice, rate, mp3_path))
    if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) == 0:
        raise RuntimeError(f"edge-tts failed to write {mp3_path}")
    run(["ffmpeg", "-y", "-v", "error", "-i", mp3_path, "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", wav_path])
    return probe_duration(wav_path), raw_words


def build_cinema_soundbed(n_samples, sr, cut_times_s):
    """Synthesize warm atmospheric cinema pad + sub-bass scene-cut whoosh/booms."""
    t = np.arange(n_samples, dtype=np.float64) / float(sr)
    # Deep warm C2 + G2 + C3 fifth harmonic pad with slow breathing LFO
    lfo = 0.72 + 0.28 * np.sin(2.0 * math.pi * 0.18 * t)
    pad = (
        0.50 * np.sin(2.0 * math.pi * 65.41 * t)
        + 0.30 * np.sin(2.0 * math.pi * 98.00 * t)
        + 0.16 * np.sin(2.0 * math.pi * 130.81 * t)
        + 0.08 * np.sin(2.0 * math.pi * 196.00 * t)
    ) * lfo * 0.055

    # Fade in/out edges cleanly
    fade = min(n_samples // 4, int(0.6 * sr))
    if fade > 0:
        pad[:fade] *= np.linspace(0.0, 1.0, fade)
        pad[-fade:] *= np.linspace(1.0, 0.0, fade)

    # Add cinematic sub-boom + filtered air whoosh at every scene transition
    rng = np.random.default_rng(108)
    for idx, ct in enumerate(cut_times_s):
        c_idx = int(round(ct * sr))
        win_pre = int(0.18 * sr)
        win_post = int(0.52 * sr)
        s0 = max(0, c_idx - win_pre)
        s1 = min(n_samples, c_idx + win_post)
        if s1 <= s0:
            continue
        dt = (np.arange(s0, s1) - c_idx) / float(sr)
        # Air whoosh peaks right at transition dt=0
        noise = rng.standard_normal(s1 - s0)
        noise_lp = np.convolve(noise, np.ones(24) / 24.0, mode="same")
        whoosh_env = np.exp(-((dt / 0.12) ** 2))
        whoosh = noise_lp * whoosh_env * 0.16

        # Sub-bass impact boom right after dt >= 0
        boom = np.zeros_like(dt)
        m_post = dt >= 0.0
        dp = dt[m_post]
        boom[m_post] = np.sin(2.0 * math.pi * (82.0 * np.exp(-dp * 3.5) + 34.0) * dp) * np.exp(-dp * 6.5) * 0.24
        pad[s0:s1] += whoosh + boom

    return pad.astype(np.float32)


def main():
    p = argparse.ArgumentParser(description="Synthesize Story Mode TTS + cinema SFX/drone + word timings.")
    p.add_argument("--config", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--rate", default="")
    p.add_argument("--outro-frames", type=int, default=106)
    p.add_argument("--no-sfx", action="store_true")
    args = p.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"Missing required tool: {tool}")

    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)

    name = cfg.get("name", "story_01")
    lang_code = str(cfg.get("lang_code", "hi")).lower()
    voice = cfg.get("voice") or VOICE_MAP.get(lang_code, DEFAULT_VOICE)
    rate = args.rate or cfg.get("voice_rate") or "+10%"
    scenes = cfg.get("scenes") or [{"narration": b} for b in (cfg.get("beats") or [])]
    texts = [str(s.get("narration") or "").strip() for s in scenes if str(s.get("narration") or "").strip()]
    if not texts:
        raise RuntimeError("Story config has no scenes/narration.")

    os.makedirs(args.out_dir, exist_ok=True)
    work_dir = os.path.join(args.out_dir, "tts_work")
    os.makedirs(work_dir, exist_ok=True)

    beat_wavs, beat_meta, all_words = [], [], []
    cursor = 0.0
    for i, txt in enumerate(texts):
        idx = i + 1
        mp3_p = os.path.join(work_dir, f"scene_{idx}.mp3")
        wav_p = os.path.join(work_dir, f"scene_{idx}.wav")
        dur, raw_words = synth_clip(txt, voice, rate, mp3_p, wav_p)
        if raw_words:
            bwords = [
                {
                    "word": w["word"],
                    "start_s": round(cursor + min(w["start_s"], dur), 3),
                    "end_s": round(cursor + min(w["end_s"], dur), 3),
                }
                for w in raw_words
            ]
        else:
            bwords = split_words_proportional(txt, cursor, dur)
        beat_wavs.append(wav_p)
        beat_meta.append({
            "beat": idx,
            "text": txt,
            "start_s": round(cursor, 3),
            "end_s": round(cursor + dur, 3),
            "duration_s": round(dur, 3),
            "words": bwords,
        })
        all_words.extend(bwords)
        print(f"  scene {idx}: {dur:.3f}s [{cursor:.3f} -> {cursor + dur:.3f}] ({len(bwords)} words)")
        cursor += dur + (GAP_SEC if i < len(texts) - 1 else 0.0)

    gap_wav = os.path.join(work_dir, "gap.wav")
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=mono",
         "-t", str(GAP_SEC), "-c:a", "pcm_s16le", gap_wav])

    concat_txt = os.path.join(work_dir, "concat.txt")
    with open(concat_txt, "w", encoding="utf-8") as fh:
        for i, w in enumerate(beat_wavs):
            fh.write(f"file '{os.path.abspath(w)}'\n")
            if i < len(beat_wavs) - 1:
                fh.write(f"file '{os.path.abspath(gap_wav)}'\n")

    raw_voice_wav = os.path.join(work_dir, "voice_only.wav")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", concat_txt,
         "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", raw_voice_wav])

    # Layer subtle cinematic drone + transition whoosh/boom SFX + studio loudnorm
    base_wav = os.path.join(args.out_dir, "base_voice.wav")
    voice_arr, sr_v = sf.read(raw_voice_wav, dtype="float32")
    if voice_arr.ndim > 1:
        voice_arr = np.mean(voice_arr, axis=1)
    if not args.no_sfx and cfg.get("cinema_sfx", True):
        cut_times = [b["start_s"] for b in beat_meta]
        bed = build_cinema_soundbed(len(voice_arr), sr_v, cut_times)
        mixed = voice_arr * 0.90 + bed
        peak = float(np.max(np.abs(mixed)))
        if peak > 0.92:
            mixed *= 0.92 / peak
        mixed_tmp = os.path.join(work_dir, "mixed_pre.wav")
        sf.write(mixed_tmp, mixed, sr_v)
    else:
        mixed_tmp = raw_voice_wav

    run([
        "ffmpeg", "-y", "-v", "error", "-i", mixed_tmp,
        "-af", "highpass=f=75,acompressor=threshold=-20dB:ratio=2.5:attack=5:release=60:makeup=2,loudnorm=I=-14:TP=-1.5:LRA=6",
        "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", base_wav,
    ])
    dur_total = probe_duration(base_wav)

    cta_wav = None
    cta_line = str(cfg.get("cta_line") or "").strip()
    if cta_line:
        cta_wav = os.path.join(args.out_dir, "cta_voice.wav")
        synth_clip(cta_line, voice, rate, os.path.join(work_dir, "cta.mp3"), cta_wav)

    sfx_wav = os.path.join(args.out_dir, f"{name}_outro_sfx.wav")
    out_with_outro = os.path.join(args.out_dir, f"{name}_voice_with_outro.wav")
    main_f, outro_f, total_f = mix_outro(
        base_wav, out_with_outro, sfx_wav,
        cta_wav=cta_wav, outro_frames=args.outro_frames, fps=args.fps,
    )

    cuts_frames = [1] + [int(b["start_s"] * args.fps) + 1 for b in beat_meta[1:]]
    with open(os.path.join(args.out_dir, "edge_beats.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "name": name, "lang_code": lang_code, "voice": voice, "fps": args.fps,
            "sample_rate": SAMPLE_RATE, "beats": beat_meta, "all_words": all_words,
            "total_duration_s": round(dur_total, 3), "cuts_frames": cuts_frames,
        }, fh, indent=2, ensure_ascii=False)

    with open(os.path.join(args.out_dir, f"{name}_beats.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "name": name, "duration_s": round(dur_total, 3), "sample_rate": SAMPLE_RATE,
            "beats": beat_meta, "main_frames": main_f, "outro_frames": outro_f,
            "total_frames": total_f, "cuts": cuts_frames,
        }, fh, indent=2, ensure_ascii=False)

    print(f"Story TTS + Cinema SFX ready: {main_f} main frames | {len(all_words)} words | cuts={cuts_frames}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
