#!/usr/bin/env python3
"""
sync_lyrics.py — Extract & synchronize word-level lyrics timestamps.

Supports three seamless input modes:
  1. Timed `.lrc` file -> exact timestamps parsed directly.
  2. Plain `.txt` lyrics file + audio -> uses faster-whisper vocal timing to
     align user's exact lines (preserving Hindi/Punjabi/Hinglish spelling).
  3. Audio only (no lyrics file provided!) -> transcribes automatically via
     faster-whisper (`word_timestamps=True`) and groups into punchy phrases.
"""

import argparse
import json
import os
import re
import sys

LRC_TS_RE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def split_words_proportional(text, start_s, end_s):
    tokens = [t for t in re.split(r"\s+", text.strip()) if t]
    if not tokens:
        return []
    dur_s = max(0.15, end_s - start_s)
    weights = [max(1, len(re.sub(r"[^\w]", "", t)) or len(t)) for t in tokens]
    total_w = float(sum(weights))
    words = []
    cur = start_s
    for idx, (tok, w) in enumerate(zip(tokens, weights)):
        wd = dur_s * (w / total_w)
        words.append({
            "word": tok,
            "start_s": round(cur, 3),
            "end_s": round(cur + wd, 3),
            "emphasis": len(tok) >= 6 or tok.isupper() or idx == len(tokens) - 1,
        })
        cur += wd
    return words


def parse_lrc(path, total_duration_s):
    entries = []
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            matches = LRC_TS_RE.findall(raw)
            text = LRC_TS_RE.sub("", raw).strip()
            if not matches or not text:
                continue
            for m_str, s_str in matches:
                t = int(m_str) * 60.0 + float(s_str)
                entries.append((t, text))
    entries.sort(key=lambda x: x[0])

    lines = []
    for i, (t_start, text) in enumerate(entries):
        if i + 1 < len(entries):
            t_end = min(entries[i + 1][0] - 0.05, t_start + max(1.2, len(text) * 0.10))
            t_end = max(t_start + 0.4, t_end)
        else:
            t_end = min(total_duration_s, t_start + max(1.5, len(text) * 0.11))
        lines.append({
            "start_s": round(t_start, 3),
            "end_s": round(t_end, 3),
            "text": text,
            "words": split_words_proportional(text, t_start, t_end),
        })
    return lines


def transcribe_whisper(audio_path, model_name="small", lang=""):
    from faster_whisper import WhisperModel

    print(f"Loading faster-whisper '{model_name}' (CPU int8)...")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    kwargs = {"word_timestamps": True, "vad_filter": True}
    if lang and lang != "auto":
        kwargs["language"] = lang

    segments, info = model.transcribe(audio_path, **kwargs)
    print(f"Detected language: {getattr(info, 'language', 'unknown')} (p={getattr(info, 'language_probability', 0):.2f})")

    whisper_words = []
    for seg in segments:
        if getattr(seg, "words", None):
            for w in seg.words:
                txt = (w.word or "").strip()
                if txt:
                    whisper_words.append({
                        "word": txt,
                        "start_s": float(w.start),
                        "end_s": max(float(w.start) + 0.06, float(w.end)),
                    })
        else:
            txt = (seg.text or "").strip()
            if txt:
                whisper_words.extend(split_words_proportional(txt, float(seg.start), float(seg.end)))
    return whisper_words


def group_whisper_words(words, max_words=5, max_chars=26, pause_split=0.38):
    if not words:
        return []
    phrases = []
    cur = []

    def flush():
        if not cur:
            return
        text = " ".join(w["word"] for w in cur)
        phrases.append({
            "start_s": round(cur[0]["start_s"], 3),
            "end_s": round(cur[-1]["end_s"], 3),
            "text": text,
            "words": [
                {
                    "word": w["word"],
                    "start_s": round(w["start_s"], 3),
                    "end_s": round(w["end_s"], 3),
                    "emphasis": len(w["word"]) >= 6 or w["word"].isupper(),
                }
                for w in cur
            ],
        })
        cur.clear()

    for w in words:
        if cur:
            gap = w["start_s"] - cur[-1]["end_s"]
            cur_chars = sum(len(x["word"]) + 1 for x in cur) + len(w["word"])
            ends_punct = cur[-1]["word"].endswith((".", "!", "?", ",", "।"))
            if gap > pause_split or len(cur) >= max_words or cur_chars > max_chars or ends_punct:
                flush()
        cur.append(w)
    flush()
    return phrases


def align_plain_lyrics(txt_path, whisper_words, total_duration_s):
    with open(txt_path, "r", encoding="utf-8") as fh:
        raw_lines = [ln.strip() for ln in fh if ln.strip() and not ln.strip().startswith("#")]
    if not raw_lines:
        return []

    line_tokens = [[t for t in re.split(r"\s+", ln) if t] for ln in raw_lines]
    total_tokens = sum(len(t) for t in line_tokens) or 1

    if len(whisper_words) >= max(4, len(raw_lines)):
        # Distribute Whisper's detected vocal timeline proportionally by token count
        lines = []
        idx = 0
        n_w = len(whisper_words)
        for ln, toks in zip(raw_lines, line_tokens):
            share = max(1, int(round((len(toks) / float(total_tokens)) * n_w)))
            end_idx = min(n_w - 1, idx + share - 1)
            t_start = whisper_words[min(idx, n_w - 1)]["start_s"]
            t_end = max(t_start + 0.5, whisper_words[end_idx]["end_s"])
            lines.append({
                "start_s": round(t_start, 3),
                "end_s": round(t_end, 3),
                "text": ln,
                "words": split_words_proportional(ln, t_start, t_end),
            })
            idx = min(n_w - 1, end_idx + 1)
        return lines

    # Uniform vocal window fallback if Whisper heard very few words (heavy music)
    pad_head = min(1.5, total_duration_s * 0.05)
    usable = max(1.0, total_duration_s - pad_head * 2.0)
    cur = pad_head
    lines = []
    for ln, toks in zip(raw_lines, line_tokens):
        dur = usable * (len(toks) / float(total_tokens))
        t_end = cur + max(0.6, dur)
        lines.append({
            "start_s": round(cur, 3),
            "end_s": round(t_end, 3),
            "text": ln,
            "words": split_words_proportional(ln, cur, t_end),
        })
        cur = t_end
    return lines


def main():
    p = argparse.ArgumentParser(description="Create synced word-level lyrics JSON from LRC, TXT, or pure audio.")
    p.add_argument("--audio", required=True, help="16kHz mono WAV (or any audio)")
    p.add_argument("--envelope", required=True, help="audio_envelope.json")
    p.add_argument("--out", required=True, help="Output lyrics_synced.json")
    p.add_argument("--lyrics", default="", help="Optional .lrc or .txt file")
    p.add_argument("--lang", default="auto", help="Language code hint (auto, hi, en, pa, etc.)")
    p.add_argument("--model", default="small", help="faster-whisper model (tiny, base, small)")
    args = p.parse_args()

    with open(args.envelope, "r", encoding="utf-8") as fh:
        env = json.load(fh)
    total_duration_s = float(env["duration_s"])
    beat_hit = env.get("beat_hit") or []
    fps = int(env.get("fps", 30))

    source_mode = "whisper_auto"
    if args.lyrics and os.path.exists(args.lyrics):
        ext = os.path.splitext(args.lyrics)[1].lower()
        if ext == ".lrc":
            source_mode = "lrc"
            lines = parse_lrc(args.lyrics, total_duration_s)
        else:
            source_mode = "txt_aligned"
            try:
                w_words = transcribe_whisper(args.audio, model_name=args.model, lang=args.lang)
            except Exception as exc:
                print(f"Whisper align fallback ({exc})")
                w_words = []
            lines = align_plain_lyrics(args.lyrics, w_words, total_duration_s)
    else:
        w_words = transcribe_whisper(args.audio, model_name=args.model, lang=args.lang)
        lines = group_whisper_words(w_words)

    # Mark words landing near strong musical beats for extra kinetic punch
    if beat_hit:
        for ln in lines:
            for w in ln["words"]:
                f_idx = min(len(beat_hit) - 1, max(0, int(round(w["start_s"] * fps))))
                if beat_hit[f_idx] >= 0.55:
                    w["emphasis"] = True

    out = {
        "source_mode": source_mode,
        "duration_s": total_duration_s,
        "line_count": len(lines),
        "lines": lines,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    print(f"Lyrics synced ({source_mode}): {len(lines)} lines -> {args.out}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
