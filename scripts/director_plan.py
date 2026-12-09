#!/usr/bin/env python3
"""
director_plan.py — Heavy Cinematic Director Brain for Song & Story modes.

Generates `director_plan.json` containing:
  - Per-section intensity curves (`intro`, `verse`, `drop`, `climax`)
  - Per-frame camera roll (Dutch tilt), zoom surge, flare & RGB-split triggers
  - Varied cinematic camera shot choreography per scene / lyric line:
      * dutch_angle_push
      * epic_crane_rise
      * dramatic_orbit
      * whip_pan_cut
      * crash_zoom_drop
  - Color grade preset & cinema letterbox config
"""

import argparse
import json
import math
import os
import sys

SONG_GRADES = {
    "neon_cyber": "cyber_teal_magenta",
    "gold_cinema": "royal_gold_noir",
    "blueprint_3d": "blueprint_lab",
    "fire_pulse": "crimson_thriller",
}

STORY_SHOT_CYCLE = [
    "dutch_angle_push",
    "epic_crane_rise",
    "dramatic_orbit",
    "whip_pan_cut",
    "crash_zoom_drop",
]

LYRIC_SHOT_CYCLE = [
    "perspective_swing",
    "crash_pop",
    "dutch_slam",
    "split_wave",
]


def plan_song(env, lyrics, style="auto", theme="neon_cyber"):
    fps = int(env.get("fps", 30))
    total_frames = int(env["total_frames"])
    rms = env.get("rms") or [0.4] * total_frames
    bass = env.get("bass") or [0.4] * total_frames
    hit = env.get("beat_hit") or [0.0] * total_frames

    # Classify energy per 1.5s window to locate Drops vs Verses
    win = max(10, int(round(fps * 1.5)))
    scores = []
    for f in range(total_frames):
        lo, hi = max(0, f - win // 2), min(total_frames, f + win // 2)
        avg_e = sum(0.55 * rms[i] + 0.45 * bass[i] for i in range(lo, hi)) / float(max(1, hi - lo))
        scores.append(avg_e)

    sorted_s = sorted(scores)
    drop_thresh = sorted_s[int(len(sorted_s) * 0.68)] if sorted_s else 0.6
    calm_thresh = sorted_s[int(len(sorted_s) * 0.25)] if sorted_s else 0.3

    mult = {"aggressive": 1.35, "epic_cinema": 1.15, "chill_aesthetic": 0.65}.get(style, 1.0)

    section_per_frame = []
    dutch_deg = []
    rgb_split = []
    flare_level = []

    for f in range(total_frames):
        sc = scores[f]
        hv = float(hit[f])
        bv = float(bass[f])
        if sc >= drop_thresh or hv >= 0.72:
            sec = "drop"
        elif sc <= calm_thresh and f < int(total_frames * 0.20):
            sec = "intro"
        else:
            sec = "verse"
        section_per_frame.append(sec)

        # Subtle rhythmic Dutch roll during drops, calm level during intro
        t = f / float(fps)
        roll_amp = (4.2 if sec == "drop" else (1.8 if sec == "verse" else 0.6)) * mult
        dutch_deg.append(round(math.sin(t * (1.8 if sec == "drop" else 0.7)) * roll_amp, 2))

        # Chromatic RGB split & anamorphic flare trigger on strong hits
        split_px = 0.0
        if hv >= 0.64:
            split_px = round(min(10.0, (hv - 0.55) * 18.0 * mult * (1.25 if sec == "drop" else 0.75)), 2)
        rgb_split.append(split_px)

        fl = 0.0
        if hv >= 0.56 or (sec == "drop" and bv >= 0.78):
            fl = round(min(1.0, max(hv * 0.9, bv * 0.65) * mult), 3)
        flare_level.append(fl)

    line_shots = []
    for idx, _ in enumerate(lyrics.get("lines") or []):
        line_shots.append(LYRIC_SHOT_CYCLE[idx % len(LYRIC_SHOT_CYCLE)])

    return {
        "mode": "song",
        "director_style": style,
        "grade": SONG_GRADES.get(theme, "cyber_teal_magenta"),
        "cinema_bars": True,
        "film_grain": 0.045,
        "vignette": 0.42,
        "fps": fps,
        "total_frames": total_frames,
        "section": section_per_frame,
        "dutch_deg": dutch_deg,
        "rgb_split_px": rgb_split,
        "flare": flare_level,
        "line_shots": line_shots,
    }


def plan_story(cfg, edge, meta):
    fps = int(edge.get("fps", 30))
    cuts = [int(c) for c in (edge.get("cuts_frames") or meta.get("cuts") or [1])]
    total_frames = int(meta.get("main_frames") or round(float(edge["total_duration_s"]) * fps))
    scenes_cfg = cfg.get("scenes") or [{"narration": b} for b in (cfg.get("beats") or [])]

    shots = []
    for idx, sc in enumerate(scenes_cfg):
        s0 = cuts[idx]
        s1 = (cuts[idx + 1] - 1) if (idx + 1) < len(cuts) else total_frames
        shot_type = sc.get("camera_motion") or STORY_SHOT_CYCLE[idx % len(STORY_SHOT_CYCLE)]
        if shot_type in ("push_in", "pull_out", "pan_left", "pan_right"):
            # Upgrade basic names to heavy director motions when automatic
            if not sc.get("camera_motion"):
                shot_type = STORY_SHOT_CYCLE[idx % len(STORY_SHOT_CYCLE)]
        is_climax = idx >= max(1, len(scenes_cfg) - 2)
        dutch_start = -4.5 if (idx % 2 == 0) else 4.5
        dutch_end = 1.5 if is_climax else (-1.5 if idx % 2 == 0 else 1.5)
        shots.append({
            "scene": idx + 1,
            "start_frame": s0,
            "end_frame": max(s0 + 1, s1),
            "shot_type": shot_type,
            "dutch_start_deg": dutch_start if shot_type in ("dutch_angle_push", "whip_pan_cut") else 0.0,
            "dutch_end_deg": dutch_end if shot_type in ("dutch_angle_push", "whip_pan_cut") else 0.0,
            "flare_at_start": 0.85 if idx > 0 else 0.45,
        })

    return {
        "mode": "story",
        "director_style": cfg.get("director_style", "epic_cinema"),
        "grade": SONG_GRADES.get(cfg.get("theme", "cosmos"), "blockbuster_teal_orange"),
        "cinema_bars": bool(cfg.get("cinema_bars", True)),
        "film_grain": 0.04,
        "vignette": 0.45,
        "fps": fps,
        "total_frames": total_frames,
        "shots": shots,
    }


def main():
    p = argparse.ArgumentParser(description="Build Heavy Cinematic Director plan JSON.")
    p.add_argument("--mode", required=True, choices=["song", "story"])
    p.add_argument("--out", required=True, help="Output director_plan.json")
    p.add_argument("--envelope", default="", help="Song audio_envelope.json")
    p.add_argument("--lyrics", default="", help="Song lyrics_synced.json")
    p.add_argument("--config", default="", help="Story config.json")
    p.add_argument("--beats", default="", help="Story edge_beats.json")
    p.add_argument("--meta", default="", help="Story <name>_beats.json")
    p.add_argument("--style", default="auto")
    p.add_argument("--theme", default="neon_cyber")
    args = p.parse_args()

    if args.mode == "song":
        env = json.load(open(args.envelope, "r", encoding="utf-8"))
        lyr = json.load(open(args.lyrics, "r", encoding="utf-8")) if (args.lyrics and os.path.exists(args.lyrics)) else {"lines": []}
        plan = plan_song(env, lyr, style=args.style, theme=args.theme)
    else:
        cfg = json.load(open(args.config, "r", encoding="utf-8"))
        edge = json.load(open(args.beats, "r", encoding="utf-8"))
        meta = json.load(open(args.meta, "r", encoding="utf-8")) if (args.meta and os.path.exists(args.meta)) else {}
        plan = plan_story(cfg, edge, meta)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(plan, fh)
    print(f"Director plan ready ({args.mode}, grade={plan['grade']}) -> {args.out}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
