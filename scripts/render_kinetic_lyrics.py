#!/usr/bin/env python3
"""
render_kinetic_lyrics.py — Ultra-fast heavy kinetic typography + beat FX engine.

Composites onto pre-rendered Blender 3D background frames (`--bg-frames`),
applying live beat-reactive bass zoom, impact camera shake, expanding shockwave
rings, glowing particles, 36-band audio spectrum bars, 3D-extruded neon/gold
word-by-word spring-bounce lyrics (or story captions), and optional HUD/progress.

Streams directly to an `.mp4` chunk (`--out-mp4`) via ffmpeg OR writes PNGs
(`--out-dir`) so 20 parallel GitHub runners finish full songs in minutes.
"""

import argparse
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

THEME_PALETTES = {
    "neon_cyber": {
        "primary": (0, 235, 255),
        "secondary": (255, 45, 175),
        "text_main": (255, 255, 255),
        "text_dim": (185, 210, 235),
        "pill_bg": (10, 22, 48),
    },
    "gold_cinema": {
        "primary": (255, 195, 45),
        "secondary": (255, 110, 30),
        "text_main": (255, 252, 240),
        "text_dim": (215, 195, 165),
        "pill_bg": (28, 18, 8),
    },
    "blueprint_3d": {
        "primary": (75, 225, 255),
        "secondary": (255, 200, 60),
        "text_main": (255, 255, 255),
        "text_dim": (180, 215, 250),
        "pill_bg": (12, 34, 72),
    },
    "fire_pulse": {
        "primary": (255, 95, 25),
        "secondary": (255, 215, 50),
        "text_main": (255, 248, 240),
        "text_dim": (225, 175, 160),
        "pill_bg": (38, 10, 8),
    },
}

LATIN_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/data/data/ai.antigem/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/system/fonts/SourceSansPro-Bold.ttf",
    "/system/fonts/DroidSans-Bold.ttf",
]

DEVANAGARI_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-ExtraBold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
    "/system/fonts/NotoSansDevanagari-VF.ttf",
    "/system/fonts/NotoSerifDevanagari-VF.ttf",
]

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def find_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return ""


def load_font(path, size):
    if path:
        try:
            fnt = ImageFont.truetype(path, size=size)
            if "-VF." in path:
                try:
                    fnt.set_variation_by_name("Bold")
                except Exception:
                    pass
            return fnt
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def ease_out_back(x):
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def ease_out_cubic(x):
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def convert_beats_to_caption_lines(beats_data):
    """Turn Edge-TTS beats + word timings into punchy 3-5 word caption lines."""
    words = beats_data.get("all_words") or []
    if not words:
        lines = []
        for b in beats_data.get("beats") or []:
            toks = [t for t in re.split(r"\s+", (b.get("text") or "").strip()) if t]
            if not toks:
                continue
            s0, s1 = float(b["start_s"]), float(b["end_s"])
            step = (s1 - s0) / float(len(toks))
            for i, tok in enumerate(toks):
                words.append({
                    "word": tok,
                    "start_s": s0 + i * step,
                    "end_s": s0 + (i + 1) * step,
                })
    lines = []
    cur = []
    for w in words:
        cur.append({
            "word": w["word"],
            "start_s": float(w["start_s"]),
            "end_s": float(w["end_s"]),
            "emphasis": len(w["word"]) >= 6 or w["word"].isupper(),
        })
        chars = sum(len(x["word"]) + 1 for x in cur)
        if len(cur) >= 4 or chars >= 24 or w["word"].endswith((".", "!", "?", "।", ",")):
            lines.append({
                "start_s": cur[0]["start_s"],
                "end_s": cur[-1]["end_s"] + 0.08,
                "text": " ".join(x["word"] for x in cur),
                "words": list(cur),
            })
            cur.clear()
    if cur:
        lines.append({
            "start_s": cur[0]["start_s"],
            "end_s": cur[-1]["end_s"] + 0.08,
            "text": " ".join(x["word"] for x in cur),
            "words": list(cur),
        })
    return lines


def detect_beat_peaks(beat_hit, threshold=0.62):
    peaks = []
    for i, val in enumerate(beat_hit):
        prev_v = beat_hit[i - 1] if i > 0 else 0.0
        next_v = beat_hit[i + 1] if i + 1 < len(beat_hit) else 0.0
        if val >= threshold and val >= prev_v and val >= next_v:
            if not peaks or (i - peaks[-1][0]) >= 4:
                peaks.append((i, float(val)))
    return peaks


def build_particles(count=36, seed=42):
    rng = np.random.default_rng(seed)
    return [
        {
            "x": float(rng.uniform(0.03, 0.97)),
            "y": float(rng.uniform(0.0, 1.0)),
            "speed": float(rng.uniform(0.03, 0.12)),
            "drift": float(rng.uniform(-0.02, 0.02)),
            "phase": float(rng.uniform(0.0, 2.0 * math.pi)),
            "radius": float(rng.uniform(2.5, 9.5)),
            "layer": int(i % 2),  # 0=primary, 1=secondary
        }
        for i in range(count)
    ]


# Global per-worker state initialized once per worker process
_CTX = {}


def _build_vignette(W, H, strength=0.42):
    yy, xx = np.ogrid[:H, :W]
    nx = (xx - W * 0.5) / (W * 0.5)
    ny = (yy - H * 0.5) / (H * 0.5)
    r2 = nx * nx + ny * ny
    alpha = np.clip((r2 - 0.35) * strength * 255.0, 0, 175).astype(np.uint8)
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[..., 3] = alpha
    return Image.fromarray(rgba, mode="RGBA")


def _init_worker(ctx):
    global _CTX
    _CTX = ctx
    _CTX["font_latin"] = load_font(ctx["latin_path"], ctx["font_size"])
    _CTX["font_dev"] = load_font(ctx["dev_path"] or ctx["latin_path"], ctx["font_size"])
    _CTX["font_hud"] = load_font(ctx["latin_path"], ctx["hud_size"])
    _CTX["font_sub"] = load_font(ctx["latin_path"], max(20, int(ctx["hud_size"] * 0.78)))
    _CTX["vignette_img"] = _build_vignette(ctx["width"], ctx["height"], ctx.get("vignette", 0.42))


def _pick_font(word):
    if DEVANAGARI_RE.search(word):
        return _CTX["font_dev"]
    return _CTX["font_latin"]


def _measure_word(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=3)
    return (bbox[2] - bbox[0], bbox[3] - bbox[1], bbox[0], bbox[1])


def _wrap_words(draw, words, max_width, space_w):
    rows = []
    cur = []
    cur_w = 0
    for w in words:
        fnt = _pick_font(w["word"])
        ww, wh, bx, by = _measure_word(draw, w["word"], fnt)
        add_w = ww + (space_w if cur else 0)
        if cur and cur_w + add_w > max_width:
            rows.append(cur)
            cur = [(w, fnt, ww, wh, bx, by)]
            cur_w = ww
        else:
            cur.append((w, fnt, ww, wh, bx, by))
            cur_w += add_w
    if cur:
        rows.append(cur)
    return rows


def _render_frame(f_idx):
    ctx = _CTX
    W, H = ctx["width"], ctx["height"]
    fps = ctx["fps"]
    t = (f_idx - 1) / float(fps)
    pal = ctx["palette"]
    mode = ctx["mode"]

    # 1) Background frame (looped if shorter than song) + bass zoom + beat shake
    bg_paths = ctx["bg_paths"]
    if bg_paths:
        bg_idx = (f_idx - 1) % len(bg_paths)
        bg = Image.open(bg_paths[bg_idx]).convert("RGB")
        if bg.size != (W, H):
            bg = bg.resize((W, H), Image.Resampling.BILINEAR)
    else:
        bg = Image.new("RGB", (W, H), pal["pill_bg"])

    bass_v = float(ctx["bass"][min(len(ctx["bass"]) - 1, f_idx - 1)]) if ctx["bass"] else 0.0
    mid_v = float(ctx["mid"][min(len(ctx["mid"]) - 1, f_idx - 1)]) if ctx["mid"] else 0.0
    high_v = float(ctx["high"][min(len(ctx["high"]) - 1, f_idx - 1)]) if ctx["high"] else 0.0
    hit_v = float(ctx["beat_hit"][min(len(ctx["beat_hit"]) - 1, f_idx - 1)]) if ctx["beat_hit"] else 0.0
    rms_v = float(ctx["rms"][min(len(ctx["rms"]) - 1, f_idx - 1)]) if ctx["rms"] else 0.0

    dutch_list = ctx.get("dutch_deg") or []
    split_list = ctx.get("rgb_split_px") or []
    flare_list = ctx.get("flare") or []
    sec_list = ctx.get("section") or []
    dutch_ang = float(dutch_list[min(len(dutch_list) - 1, f_idx - 1)]) if dutch_list else 0.0
    split_px = float(split_list[min(len(split_list) - 1, f_idx - 1)]) if split_list else 0.0
    flare_v = float(flare_list[min(len(flare_list) - 1, f_idx - 1)]) if flare_list else (hit_v * 0.8)
    sec_name = sec_list[min(len(sec_list) - 1, f_idx - 1)] if sec_list else "verse"

    if mode == "lyrics":
        drop_boost = 1.03 if sec_name == "drop" else 1.0
        zoom = (1.0 + 0.065 * bass_v + 0.045 * hit_v) * drop_boost
        if abs(dutch_ang) > 0.2:
            zoom = max(zoom, 1.08)
        shake_amp = (8.0 if sec_name == "drop" else 5.0) * max(0.0, hit_v - 0.50) / 0.50 if hit_v > 0.50 else 0.0
        sx = int(round(math.sin(f_idx * 2.7) * shake_amp))
        sy = int(round(math.cos(f_idx * 3.9) * shake_amp))
        if abs(dutch_ang) > 0.2:
            bg = bg.rotate(dutch_ang, resample=Image.Resampling.BILINEAR)
        if zoom > 1.002 or sx != 0 or sy != 0:
            nw, nh = int(round(W * zoom)), int(round(H * zoom))
            bg_z = bg.resize((nw, nh), Image.Resampling.BILINEAR)
            cx = clamp((nw - W) // 2 + sx, 0, max(0, nw - W))
            cy = clamp((nh - H) // 2 + sy, 0, max(0, nh - H))
            bg = bg_z.crop((cx, cy, cx + W, cy + H))

        if hit_v > 0.45:
            bg = ImageEnhance.Brightness(bg).enhance(1.0 + 0.25 * (hit_v - 0.45))

        # Chromatic RGB split on heavy drops
        if split_px >= 1.5:
            shift = int(round(split_px))
            arr = np.asarray(bg)
            shifted = arr.copy()
            shifted[:, shift:, 0] = arr[:, :-shift, 0]
            shifted[:, :-shift, 2] = arr[:, shift:, 2]
            bg = Image.fromarray(shifted, mode="RGB")

    canvas = bg.convert("RGBA")

    # 2) Lyrics mode FX: particles + beat shockwaves + anamorphic flare + 36-bar spectrum + HUD
    if mode == "lyrics":
        fx_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fx_draw = ImageDraw.Draw(fx_layer)

        # Anamorphic horizontal lens flare streak on heavy hits
        if flare_v >= 0.48:
            fl_a = int(clamp((flare_v - 0.45) * 290, 0, 170))
            fy = int(H * (0.48 if H > W else 0.50))
            fl_h = int(6 + 18 * flare_v)
            fl_w = int(W * (0.55 + 0.42 * flare_v))
            fx0 = (W - fl_w) // 2
            fx_draw.ellipse((fx0, fy - fl_h, fx0 + fl_w, fy + fl_h), fill=(*pal["primary"], fl_a // 2))
            fx_draw.ellipse((W // 2 - fl_w // 4, fy - fl_h // 2, W // 2 + fl_w // 4, fy + fl_h // 2),
                            fill=(255, 255, 255, fl_a))

        # Floating glowing embers/bokeh (faster during drops)
        speed_mult = 1.65 if sec_name == "drop" else 1.0
        for pt in ctx["particles"]:
            py = (pt["y"] - t * pt["speed"] * speed_mult * (1.0 + 0.9 * rms_v)) % 1.0
            px = (pt["x"] + math.sin(t * 1.4 + pt["phase"]) * 0.025 + t * pt["drift"]) % 1.0
            cx, cy = int(px * W), int(py * H)
            r = pt["radius"] * (1.0 + 0.50 * hit_v)
            col = pal["primary"] if pt["layer"] == 0 else pal["secondary"]
            a_core = int(clamp(120 + 110 * rms_v + 70 * hit_v, 40, 235))
            a_halo = int(a_core * 0.28)
            fx_draw.ellipse((cx - r * 2.2, cy - r * 2.2, cx + r * 2.2, cy + r * 2.2), fill=(*col, a_halo))
            fx_draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*col, a_core))

        # Beat-drop shockwave rings
        ring_cx, ring_cy = W // 2, int(H * (0.48 if H > W else 0.50))
        for pk_f, pk_val in ctx["peaks"]:
            dt_f = (f_idx - 1) - pk_f
            if 0 <= dt_f <= int(fps * 0.55):
                prog = dt_f / float(fps * 0.55)
                rad = int((0.10 + 0.62 * ease_out_cubic(prog)) * min(W, H))
                alpha = int((1.0 - prog) ** 1.5 * 170 * pk_val)
                width = max(2, int((1.0 - prog) * 14))
                if alpha > 4:
                    fx_draw.ellipse(
                        (ring_cx - rad, ring_cy - rad, ring_cx + rad, ring_cy + rad),
                        outline=(*pal["primary"], alpha),
                        width=width,
                    )

        # Symmetric 36-band audio spectrum at lower safe area
        n_bars = 36
        spec_w = int(W * 0.78)
        spec_x0 = (W - spec_w) // 2
        spec_y = int(H * (0.83 if H > W else 0.87))
        bar_step = spec_w / float(n_bars)
        bar_w = max(4, int(bar_step * 0.58))
        max_h = int(H * (0.095 if H > W else 0.12))
        half = n_bars // 2
        for bi in range(n_bars):
            dist_c = abs(bi - (n_bars - 1) / 2.0) / float(half)
            band_energy = (1.0 - dist_c) * (0.75 * bass_v + 0.25 * hit_v) + dist_c * (0.6 * mid_v + 0.4 * high_v)
            ripple = 0.5 + 0.5 * math.sin(t * 9.0 + bi * 0.65)
            bh = max(8, int(max_h * clamp(0.18 + 0.82 * band_energy * (0.65 + 0.35 * ripple))))
            bx = int(spec_x0 + bi * bar_step)
            col = pal["primary"] if bi % 2 == 0 else pal["secondary"]
            fx_draw.rounded_rectangle((bx, spec_y - bh, bx + bar_w, spec_y), radius=bar_w // 2, fill=(*col, 210))

        # Top HUD pill (title / artist) + progress bar
        if ctx["title"]:
            pill_w = min(int(W * 0.84), 760)
            pill_h = 84 if not ctx["artist"] else 112
            px0 = (W - pill_w) // 2
            py0 = int(H * 0.055)
            fx_draw.rounded_rectangle(
                (px0, py0, px0 + pill_w, py0 + pill_h),
                radius=28,
                fill=(*pal["pill_bg"], 185),
                outline=(*pal["primary"], 195),
                width=3,
            )
            fx_draw.text((W // 2, py0 + (42 if not ctx["artist"] else 38)),
                         ctx["title"], font=ctx["font_hud"], fill=(*pal["text_main"], 245), anchor="mm")
            if ctx["artist"]:
                fx_draw.text((W // 2, py0 + 82),
                             ctx["artist"], font=ctx["font_sub"], fill=(*pal["primary"], 235), anchor="mm")

        # Progress bar
        total_f = max(1, ctx["total_frames"])
        prog = clamp((f_idx - 1) / float(total_f))
        bar_x0, bar_x1 = int(W * 0.11), int(W * 0.89)
        bar_y = int(H * (0.865 if H > W else 0.91))
        fx_draw.rounded_rectangle((bar_x0, bar_y, bar_x1, bar_y + 7), radius=4, fill=(255, 255, 255, 55))
        fill_x = bar_x0 + int((bar_x1 - bar_x0) * prog)
        fx_draw.rounded_rectangle((bar_x0, bar_y, max(bar_x0 + 6, fill_x), bar_y + 7), radius=4, fill=(*pal["primary"], 230))

        canvas = Image.alpha_composite(canvas, fx_layer)

    # 3) Active Lyrics / Captions Rendering (Heavy Kinetic Word Animation)
    lines = ctx["lines"]
    active_idx = None
    for idx_l, ln in enumerate(lines):
        if (ln["start_s"] - 0.14) <= t <= (ln["end_s"] + 0.16):
            active_idx = idx_l
            break

    if active_idx is not None:
        ln = lines[active_idx]
        t_in = clamp((t - (ln["start_s"] - 0.14)) / 0.18)
        t_out = clamp(((ln["end_s"] + 0.16) - t) / 0.16)
        line_alpha = min(ease_out_cubic(t_in), ease_out_cubic(t_out))

        txt_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        glow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        tdraw = ImageDraw.Draw(txt_layer)
        gdraw = ImageDraw.Draw(glow_layer)

        max_line_w = int(W * (0.86 if H > W else 0.78))
        space_w = int(ctx["font_size"] * 0.48)
        rows = _wrap_words(tdraw, ln["words"], max_line_w, space_w)
        row_gap = int(ctx["font_size"] * 1.32)
        total_h = len(rows) * row_gap

        if mode == "captions":
            base_y = int(H * (0.76 if H > W else 0.80)) - total_h // 2
        else:
            # Dynamic vertical enter/exit float for heavy lyrics
            enter_dy = (1.0 - ease_out_back(t_in)) * 55.0
            exit_dy = (1.0 - ease_out_cubic(t_out)) * -42.0
            enter_dx = ((active_idx % 3) - 1) * (1.0 - ease_out_cubic(t_in)) * 65.0
            base_y = int(H * (0.48 if H > W else 0.50) - total_h // 2 + enter_dy + exit_dy - 10.0 * bass_v)

        for r_i, row in enumerate(rows):
            row_w = sum(item[2] for item in row) + space_w * max(0, len(row) - 1)
            cur_x = (W - row_w) // 2 + (0 if mode == "captions" else int(enter_dx))
            row_cy = base_y + r_i * row_gap + row_gap // 2

            for w_obj, fnt, ww, wh, bx, by in row:
                ws, we = float(w_obj["start_s"]), float(w_obj["end_s"])
                is_active = ws <= t <= we
                is_sung = t > we
                emph = bool(w_obj.get("emphasis"))

                # Word-level kinetic spring overshoot
                w_pop = 1.0
                w_dy = 0.0
                if t >= ws - 0.03:
                    w_prog = clamp((t - (ws - 0.03)) / 0.16)
                    w_pop = 0.72 + 0.28 * ease_out_back(w_prog)
                    if is_active:
                        w_pop *= (1.14 if emph else 1.09) + 0.06 * bass_v
                        w_dy = -10.0 * math.sin(clamp((t - ws) / max(0.08, we - ws)) * math.pi)
                else:
                    w_pop = 0.94

                cx = cur_x + ww // 2
                cy = int(row_cy + w_dy)

                if is_active:
                    fill_col = pal["secondary"] if (emph and mode == "lyrics") else pal["primary"]
                    glow_col = fill_col
                    alpha = int(255 * line_alpha)
                elif is_sung:
                    fill_col = pal["text_main"]
                    glow_col = pal["primary"]
                    alpha = int(245 * line_alpha)
                else:
                    fill_col = pal["text_dim"]
                    glow_col = None
                    alpha = int(165 * line_alpha)

                # Render individual word cleanly on small patch when scaled != 1.0
                pad = 32
                pw, ph = ww + pad * 2, wh + pad * 2
                patch = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                pdraw = ImageDraw.Draw(patch)
                tx, ty = pad - bx, pad - by

                # 3D extruded shadow
                pdraw.text((tx + 5, ty + 6), w_obj["word"], font=fnt, fill=(0, 0, 0, int(alpha * 0.85)), stroke_width=4, stroke_fill=(0, 0, 0, alpha))
                # Main crisp text with outline
                pdraw.text((tx, ty), w_obj["word"], font=fnt, fill=(*fill_col, alpha), stroke_width=3, stroke_fill=(8, 12, 22, alpha))

                if abs(w_pop - 1.0) > 0.015:
                    sw = max(2, int(round(pw * w_pop)))
                    sh = max(2, int(round(ph * w_pop)))
                    patch = patch.resize((sw, sh), Image.Resampling.BICUBIC)
                else:
                    sw, sh = pw, ph

                px = cx - sw // 2
                py = cy - sh // 2
                txt_layer.alpha_composite(patch, (px, py))

                # Glow halo + active laser underline
                if glow_col is not None:
                    g_alpha = int((195 if is_active else 85) * line_alpha)
                    gdraw.text((cx - ww // 2 - bx, cy - wh // 2 - by), w_obj["word"], font=fnt,
                               fill=(*glow_col, g_alpha), stroke_width=6, stroke_fill=(*glow_col, g_alpha))
                    if is_active:
                        ul_y = cy + wh // 2 + 12
                        ul_w = int((ww + 16) * clamp((t - ws) / max(0.08, we - ws) + 0.25))
                        gdraw.rounded_rectangle((cx - ul_w // 2, ul_y, cx + ul_w // 2, ul_y + 7),
                                                radius=4, fill=(*glow_col, int(235 * line_alpha)))
                        tdraw.rounded_rectangle((cx - ul_w // 2, ul_y, cx + ul_w // 2, ul_y + 5),
                                                radius=3, fill=(255, 255, 255, int(245 * line_alpha)))

                cur_x += ww + space_w

        # Fast glow blur + composite (+ subtle 3D skew on aggressive line entrances)
        glow_blur = glow_layer.filter(ImageFilter.GaussianBlur(radius=15 if mode == "lyrics" else 8))
        line_shots = ctx.get("line_shots") or []
        lshot = line_shots[active_idx % len(line_shots)] if line_shots else "perspective_swing"
        if mode == "lyrics" and t_in < 0.99 and lshot in ("perspective_swing", "dutch_slam"):
            skew = (1.0 - ease_out_cubic(t_in)) * (0.14 if active_idx % 2 == 0 else -0.14)
            txt_layer = txt_layer.transform((W, H), Image.Transform.AFFINE, (1.0, skew, -skew * H * 0.45, 0.0, 1.0, 0.0), resample=Image.Resampling.BILINEAR)
            glow_blur = glow_blur.transform((W, H), Image.Transform.AFFINE, (1.0, skew, -skew * H * 0.45, 0.0, 1.0, 0.0), resample=Image.Resampling.BILINEAR)
        canvas = Image.alpha_composite(canvas, glow_blur)
        canvas = Image.alpha_composite(canvas, txt_layer)

    # 4) Cinematic Director finishing pass: Vignette + Cinema Letterbox Bars
    if ctx.get("vignette_img") is not None:
        canvas = Image.alpha_composite(canvas, ctx["vignette_img"])
    if ctx.get("cinema_bars"):
        bar_h = int(H * (0.036 if H > W else 0.075))
        cdraw = ImageDraw.Draw(canvas)
        cdraw.rectangle((0, 0, W, bar_h), fill=(0, 0, 0, 255))
        cdraw.rectangle((0, H - bar_h, W, H), fill=(0, 0, 0, 255))

    return canvas.convert("RGB").tobytes()


def main():
    p = argparse.ArgumentParser(description="Render heavy kinetic animated lyrics or story captions.")
    p.add_argument("--mode", default="lyrics", choices=["lyrics", "captions"])
    p.add_argument("--theme", default="neon_cyber", choices=list(THEME_PALETTES.keys()))
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"])
    p.add_argument("--bg-frames", default="", help="Directory containing Blender BG frame_*.png")
    p.add_argument("--envelope", default="", help="audio_envelope.json (required for lyrics mode)")
    p.add_argument("--director", default="", help="Optional director_plan.json for heavy cinema FX")
    p.add_argument("--lyrics", required=True, help="lyrics_synced.json or edge_beats.json")
    p.add_argument("--title", default="")
    p.add_argument("--artist", default="")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--total-frames", type=int, default=0)
    p.add_argument("--frame-start", type=int, default=1)
    p.add_argument("--frame-end", type=int, default=0)
    p.add_argument("--out-mp4", default="", help="Stream directly to MP4 clip (recommended)")
    p.add_argument("--out-dir", default="", help="Or write frame_XXXX.png into directory")
    p.add_argument("--workers", type=int, default=0, help="Parallel worker processes (0=auto)")
    args = p.parse_args()

    if not args.out_mp4 and not args.out_dir:
        raise RuntimeError("Specify --out-mp4 or --out-dir")

    W, H = (1920, 1080) if args.aspect == "16:9" else (1080, 1920)
    bg_paths = sorted(glob.glob(os.path.join(args.bg_frames, "frame_*.png"))) if args.bg_frames else []

    with open(args.lyrics, "r", encoding="utf-8") as fh:
        raw_lyr = json.load(fh)

    if args.mode == "captions" and "lines" not in raw_lyr:
        lines = convert_beats_to_caption_lines(raw_lyr)
        dur_s = float(raw_lyr.get("total_duration_s") or 10.0)
    else:
        lines = raw_lyr.get("lines") or []
        dur_s = float(raw_lyr.get("duration_s") or 10.0)

    env = {}
    if args.envelope and os.path.exists(args.envelope):
        with open(args.envelope, "r", encoding="utf-8") as fh:
            env = json.load(fh)
        dur_s = float(env.get("duration_s") or dur_s)

    director = {}
    if args.director and os.path.exists(args.director):
        with open(args.director, "r", encoding="utf-8") as fh:
            director = json.load(fh)

    total_frames = args.total_frames or int(env.get("total_frames") or math.ceil(dur_s * args.fps))
    f_start = max(1, args.frame_start)
    f_end = min(total_frames, args.frame_end if args.frame_end and args.frame_end > 0 else total_frames)

    font_size = 90 if args.mode == "lyrics" else 60
    if args.aspect == "16:9":
        font_size = int(font_size * 1.06)

    beat_hit = env.get("beat_hit") or []
    ctx = {
        "mode": args.mode,
        "width": W,
        "height": H,
        "fps": args.fps,
        "total_frames": total_frames,
        "palette": THEME_PALETTES[args.theme],
        "bg_paths": bg_paths,
        "lines": lines,
        "rms": env.get("rms") or [],
        "bass": env.get("bass") or [],
        "mid": env.get("mid") or [],
        "high": env.get("high") or [],
        "beat_hit": beat_hit,
        "peaks": detect_beat_peaks(beat_hit) if beat_hit else [],
        "dutch_deg": director.get("dutch_deg") or [],
        "rgb_split_px": director.get("rgb_split_px") or [],
        "flare": director.get("flare") or [],
        "section": director.get("section") or [],
        "line_shots": director.get("line_shots") or [],
        "cinema_bars": bool(director.get("cinema_bars", args.mode == "lyrics")),
        "vignette": float(director.get("vignette", 0.42)),
        "particles": build_particles(42),
        "title": args.title,
        "artist": args.artist,
        "latin_path": find_font(LATIN_FONT_CANDIDATES),
        "dev_path": find_font(DEVANAGARI_FONT_CANDIDATES),
        "font_size": font_size,
        "hud_size": 30,
    }

    frame_indices = list(range(f_start, f_end + 1))
    n_workers = args.workers if args.workers > 0 else min(4, os.cpu_count() or 2)

    ffmpeg_proc = None
    if args.out_mp4:
        if not shutil.which("ffmpeg"):
            raise RuntimeError("ffmpeg not found on PATH")
        os.makedirs(os.path.dirname(os.path.abspath(args.out_mp4)), exist_ok=True)
        ffmpeg_proc = subprocess.Popen(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "rawvideo", "-vcodec", "rawvideo",
                "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(args.fps),
                "-i", "-",
                "-c:v", "libx264", "-preset", "fast", "-crf", "17",
                "-pix_fmt", "yuv420p", args.out_mp4,
            ],
            stdin=subprocess.PIPE,
        )
    else:
        os.makedirs(args.out_dir, exist_ok=True)

    print(f"Rendering kinetic {args.mode}: frames {f_start}..{f_end} ({len(frame_indices)}f) @ {W}x{H} ({n_workers} workers)")
    if n_workers > 1 and len(frame_indices) >= 8:
        with ProcessPoolExecutor(max_workers=n_workers, initializer=_init_worker, initargs=(ctx,)) as ex:
            for f_idx, raw_bytes in zip(frame_indices, ex.map(_render_frame, frame_indices, chunksize=4)):
                if ffmpeg_proc:
                    ffmpeg_proc.stdin.write(raw_bytes)
                else:
                    Image.frombytes("RGB", (W, H), raw_bytes).save(os.path.join(args.out_dir, f"frame_{f_idx:04d}.png"))
    else:
        _init_worker(ctx)
        for f_idx in frame_indices:
            raw_bytes = _render_frame(f_idx)
            if ffmpeg_proc:
                ffmpeg_proc.stdin.write(raw_bytes)
            else:
                Image.frombytes("RGB", (W, H), raw_bytes).save(os.path.join(args.out_dir, f"frame_{f_idx:04d}.png"))

    if ffmpeg_proc:
        ffmpeg_proc.stdin.close()
        rc = ffmpeg_proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed with exit code {rc}")
        print(f"Saved kinetic chunk MP4: {args.out_mp4}")
    else:
        print(f"Saved kinetic PNGs into: {args.out_dir}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
