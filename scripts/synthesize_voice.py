"""Self-contained voice cloning (Chatterbox Multilingual V3 MLX), studio mastering, and 3D outro SFX mixer."""

import argparse
import json
import math
import os
import shutil
import subprocess
import numpy as np
import soundfile as sf


def find_ffmpeg() -> str:
    return shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"


def _trim_silence(arr: np.ndarray, sr: int, thresh: float = 0.015, pad_s: float = 0.025) -> np.ndarray:
    if arr.size == 0:
        return arr
    peak = float(np.max(np.abs(arr)))
    if peak == 0.0:
        return arr
    idx = np.where(np.abs(arr) > peak * thresh)[0]
    if idx.size == 0:
        return arr
    pad = int(pad_s * sr)
    return arr[max(0, int(idx[0]) - pad) : min(len(arr), int(idx[-1]) + pad)]


def synthesize_chatterbox_beats(
    ref_audio: str,
    beats: list[str],
    out_wav: str,
    model_id: str = "mlx-community/chatterbox-multilingual-v3",
    lang_code: str = "hi",
    exaggeration: float = 0.80,
    cfg_weight: float = 0.38,
    temperature: float = 0.75,
    pause_sec: float = 0.04,
    atempo: float = 1.18,
    master: bool = True,
) -> tuple[float, int, list[dict]]:
    import mlx.core as mx
    from mlx_audio.tts.utils import load_model

    print(f"Loading {model_id} on Apple Silicon MLX...")
    model = load_model(model_id)
    sr = model.sample_rate

    ref_wav, ref_sr = sf.read(ref_audio, dtype="float32")
    if ref_wav.ndim > 1:
        ref_wav = np.mean(ref_wav, axis=1)
    conds = model.prepare_conditionals(mx.array(ref_wav), ref_sr, exaggeration=exaggeration)
    print(f"Prepared speaker conditionals from {ref_audio} ({len(ref_wav) / ref_sr:.2f}s @ {ref_sr} Hz)")

    beat_waves = []
    for idx, text in enumerate(beats):
        if getattr(model, "mtl_tokenizer", None) is not None:
            toks = model.mtl_tokenizer.text_to_tokens(text, language_id=lang_code)
            print(f"Synthesizing beat {idx + 1}/{len(beats)} ({toks.shape[1]} tokens)")
        results = list(
            model.generate(
                text=text,
                conds=conds,
                lang_code=lang_code,
                exaggeration=exaggeration,
                cfg_weight=cfg_weight,
                temperature=temperature,
                repetition_penalty=1.18,
                verbose=False,
            )
        )
        arr = np.concatenate([np.asarray(r.audio, dtype=np.float32).squeeze() for r in results])
        arr = _trim_silence(arr, sr)
        peak = float(np.max(np.abs(arr))) if arr.size else 0.0
        if peak > 0.0:
            arr = arr * (0.85 / peak)
        beat_waves.append(arr)

    pause = np.zeros(int(pause_sec * sr), dtype=np.float32)
    lead_pad = np.zeros(int(0.05 * sr), dtype=np.float32)
    tail_pad = np.zeros(int(0.25 * sr), dtype=np.float32)

    pieces = [lead_pad]
    cursor = len(lead_pad) / float(sr)
    beat_meta = []
    for i, arr in enumerate(beat_waves):
        start_s = cursor / atempo
        pieces.append(arr)
        cursor += len(arr) / float(sr)
        end_s = cursor / atempo
        beat_meta.append({"beat": i + 1, "start_s": round(start_s, 3), "end_s": round(end_s, 3)})
        if i < len(beat_waves) - 1:
            pieces.append(pause)
            cursor += len(pause) / float(sr)
    pieces.append(tail_pad)

    combined = np.concatenate(pieces)
    peak = float(np.max(np.abs(combined))) if combined.size else 0.0
    if peak > 0.0:
        combined = combined * (0.89125 / peak)

    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    raw_tmp = out_wav + ".raw.wav"
    sf.write(raw_tmp, combined, samplerate=sr)

    ffmpeg_bin = find_ffmpeg()
    if master:
        af_chain = (
            f"atempo={atempo:.3f},"
            "highpass=f=85,"
            "equalizer=f=160:t=q:w=1.2:g=1.5,"
            "equalizer=f=3200:t=q:w=1.4:g=3.0,"
            "treble=g=2.5:f=9000,"
            "acompressor=threshold=-20dB:ratio=2.8:attack=4:release=50:makeup=2,"
            "loudnorm=I=-14:TP=-1.5:LRA=5"
        )
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", raw_tmp, "-af", af_chain, "-ar", "48000", "-ac", "1", out_wav],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        os.remove(raw_tmp)
    else:
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", raw_tmp, "-ar", "48000", "-ac", "1", out_wav],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        os.remove(raw_tmp)

    info = sf.info(out_wav)
    return float(info.duration), int(info.samplerate), beat_meta


def synthesize_outro_sfx(duration_s: float = 3.533333, sr: int = 48000) -> np.ndarray:
    """Create crisp 48kHz whoosh-in + tactile mouse click + shimmering YouTube bell ding."""
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    sfx = np.zeros(n, dtype=np.float64)

    whoosh_mask = t < 0.38
    tw = t[whoosh_mask]
    rng = np.random.default_rng(42)
    noise = rng.standard_normal(tw.shape[0])
    env_w = np.sin(math.pi * tw / 0.38) ** 1.4
    sweep = np.sin(2.0 * math.pi * (120.0 + 520.0 * (tw / 0.38)) * tw) * 0.16
    sub_pop = np.sin(2.0 * math.pi * 110.0 * np.exp(-tw * 18.0) * tw) * np.exp(-tw * 18.0) * 0.30
    noise_lp = np.convolve(noise, np.ones(16) / 16.0, mode="same")
    sfx[whoosh_mask] += (noise_lp * 0.14 + sweep + sub_pop) * env_w

    click_t0 = 1.60
    cmask = (t >= click_t0) & (t < click_t0 + 0.06)
    tc = t[cmask] - click_t0
    sfx[cmask] += (
        0.55 * np.sin(2.0 * math.pi * 1650.0 * tc) * np.exp(-tc * 190.0)
        + 0.45 * np.sin(2.0 * math.pi * 620.0 * tc) * np.exp(-tc * 130.0)
        + 0.30 * np.sin(2.0 * math.pi * 3200.0 * tc) * np.exp(-tc * 280.0)
    )

    bell_t0 = 1.72
    bmask = t >= bell_t0
    tb = t[bmask] - bell_t0
    ding = (
        0.44 * np.sin(2.0 * math.pi * 1318.5 * tb) * np.exp(-tb * 4.2)
        + 0.24 * np.sin(2.0 * math.pi * 1975.5 * tb) * np.exp(-tb * 5.6)
        + 0.18 * np.sin(2.0 * math.pi * 2637.0 * tb) * np.exp(-tb * 7.0)
        + 0.09 * np.sin(2.0 * math.pi * 3322.4 * tb) * np.exp(-tb * 9.5)
    )
    attack = np.minimum(1.0, tb / 0.004)
    sfx[bmask] += ding * attack

    peak = float(np.max(np.abs(sfx)))
    if peak > 0:
        sfx = sfx * (0.65 / peak)
    return sfx.astype(np.float32)


def mix_outro(
    base_wav: str,
    out_with_outro: str,
    sfx_wav_out: str,
    cta_wav: str | None = None,
    outro_frames: int = 106,
    fps: int = 30,
) -> tuple[int, int, int]:
    base, sr_b = sf.read(base_wav, dtype="float32")
    if base.ndim > 1:
        base = np.mean(base, axis=1)
    assert sr_b == 48000, f"Expected 48000 Hz base WAV, got {sr_b}"

    main_frames = math.ceil((len(base) / float(sr_b)) * fps)
    total_frames = main_frames + outro_frames

    main_samples = round((main_frames / float(fps)) * sr_b)
    total_samples = round((total_frames / float(fps)) * sr_b)
    outro_samples = total_samples - main_samples

    main_pad = np.zeros(main_samples, dtype=np.float32)
    main_pad[: min(len(base), main_samples)] = base[: min(len(base), main_samples)]

    sfx = synthesize_outro_sfx(duration_s=outro_samples / float(sr_b), sr=sr_b)
    sf.write(sfx_wav_out, sfx, sr_b)
    outro_buf = sfx.copy()

    if cta_wav and os.path.exists(cta_wav):
        cta, sr_c = sf.read(cta_wav, dtype="float32")
        if cta.ndim > 1:
            cta = np.mean(cta, axis=1)
        assert sr_c == 48000, f"Expected 48000 Hz CTA WAV, got {sr_c}"
        cta_offset = int(0.14 * sr_b)
        avail = outro_samples - cta_offset
        cta_clip = cta[: max(0, avail)].copy()
        if len(cta_clip) < len(cta) and len(cta_clip) > 0:
            fade_n = min(len(cta_clip), int(0.06 * sr_b))
            cta_clip[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
        outro_buf[cta_offset : cta_offset + len(cta_clip)] += cta_clip * 0.92

    peak = float(np.max(np.abs(outro_buf)))
    if peak > 0.89:
        outro_buf *= 0.89 / peak

    full = np.concatenate([main_pad, outro_buf])
    sf.write(out_with_outro, full, sr_b)
    return main_frames, outro_frames, total_frames


def main():
    parser = argparse.ArgumentParser(description="Synthesize Short narration & 3D outro SFX track.")
    parser.add_argument("--config", required=True, help="JSON config with name, lang_code, beats, optional cta_line")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--ref-audio", default="", help="5-10s dry reference WAV for voice cloning")
    parser.add_argument("--base-wav", default="", help="Skip TTS and mix outro onto existing 48kHz WAV")
    parser.add_argument("--atempo", type=float, default=1.18)
    parser.add_argument("--exaggeration", type=float, default=0.80)
    parser.add_argument("--cfg-weight", type=float, default=0.38)
    parser.add_argument("--temperature", type=float, default=0.75)
    parser.add_argument("--pause-sec", type=float, default=0.04)
    parser.add_argument("--outro-frames", type=int, default=106)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)

    name = cfg.get("name", "short_01")
    lang_code = cfg.get("lang_code", "hi")
    beats = cfg["beats"]
    cta_line = cfg.get("cta_line", "")

    os.makedirs(args.out_dir, exist_ok=True)
    base_wav = args.base_wav or os.path.join(args.out_dir, f"{name}_voice.wav")
    cta_wav = os.path.join(args.out_dir, f"{name}_outro_cta.wav")
    sfx_wav = os.path.join(args.out_dir, f"{name}_outro_sfx.wav")
    out_with_outro = os.path.join(args.out_dir, f"{name}_voice_with_outro.wav")
    beats_json = os.path.join(args.out_dir, f"{name}_beats.json")

    if not args.base_wav:
        if not args.ref_audio or not os.path.exists(args.ref_audio):
            raise FileNotFoundError("--ref-audio (5-10s dry WAV) is required unless passing --base-wav")
        dur, sr, beat_meta = synthesize_chatterbox_beats(
            args.ref_audio,
            beats,
            base_wav,
            lang_code=lang_code,
            exaggeration=args.exaggeration,
            cfg_weight=args.cfg_weight,
            temperature=args.temperature,
            pause_sec=args.pause_sec,
            atempo=args.atempo,
        )
        if cta_line:
            synthesize_chatterbox_beats(
                args.ref_audio,
                [cta_line],
                cta_wav,
                lang_code=lang_code,
                exaggeration=min(0.9, args.exaggeration + 0.02),
                cfg_weight=args.cfg_weight,
                temperature=0.72,
                pause_sec=0.02,
                atempo=min(1.25, args.atempo + 0.04),
            )
    else:
        info = sf.info(base_wav)
        dur, sr = float(info.duration), int(info.samplerate)
        # Uniform beat split fallback when using external pre-recorded WAV
        seg = dur / float(len(beats))
        beat_meta = [{"beat": i + 1, "start_s": round(i * seg, 3), "end_s": round((i + 1) * seg, 3)} for i in range(len(beats))]
        cta_wav = None

    main_f, outro_f, total_f = mix_outro(
        base_wav,
        out_with_outro,
        sfx_wav,
        cta_wav=cta_wav if cta_line else None,
        outro_frames=args.outro_frames,
        fps=args.fps,
    )
    cuts = [1] + [max(2, round(b["start_s"] * args.fps) + 1) for b in beat_meta[1:]]

    meta = {
        "name": name,
        "duration_s": round(dur, 3),
        "sample_rate": sr,
        "beats": beat_meta,
        "main_frames": main_f,
        "outro_frames": outro_f,
        "total_frames": total_f,
        "cuts": cuts,
    }
    with open(beats_json, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)

    print(f"Saved: {out_with_outro} | {total_f}f ({total_f / args.fps:.2f}s) | cuts={cuts}")


if __name__ == "__main__":
    main()
