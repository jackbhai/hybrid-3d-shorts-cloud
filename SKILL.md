---
name: hybrid-3d-shorts-cloud
description: >-
  Cloud-based 3D explainer Shorts, multi-scene heavy-director 3D story videos,
  and ultra-fast 60fps heavy-animated kinetic lyrics music videos rendered via
  20-way parallel GitHub Actions (Blender 5.0.1 + Edge-TTS + Faster-Whisper +
  Pillow/FFmpeg), including a daily 1-8 video batch queue. Use when the user
  wants to create a 3D explainer Short, a full story video from an idea, or a
  heavy-animated lyrics music video from an audio song file.
---

# Hybrid 3D Cloud Studio (Heavy Director Edition)

Build high-retention `1080×1920` (or `1920×1080`) `60fps` videos with **zero phone RAM strain** via 20-way parallel GitHub Actions.

## 3 Supported Modes + Batch Queue

### 1. Explainer Mode (`shorts/<slug>/` -> `.github/workflows/render-short.yml`)
- Scaffold with `scripts/new_project.py`.
- Generate a photorealistic `9:16` opening hook photo using `image-generator`, normalize to `1080×1920` PNG (`real_hook.png`).
- Verify `scene.py` keeps `HookPlane` upright (`rotation_euler.x = math.radians(90)`), `BlueprintFloor` horizontal, smooth shading, `SOLIDIFY` wall thickness, `--export-blend`, `use_raytracing = False`, and `use_motion_blur = False`.

### 2. Heavy Director Story Mode (`stories/<slug>/` -> `.github/workflows/render-song-story.yml`)
- Scaffold via `scripts/new_story.py`.
- `scripts/generate_story_tts.py`: Edge-TTS narration + `WordBoundary` timings + cinematic ambient drone + scene-cut whoosh/sub-boom SFX + spoken CTA.
- `scripts/director_plan.py`: assigns per-scene camera choreography (`dutch_angle_push`, `epic_crane_rise`, `dramatic_orbit`, `whip_pan_cut`, `crash_zoom_drop`).
- `scripts/render_story_scene.py`: heavy 3D dioramas (`cosmos`, `temple_gold`, `cyber_city`, `forge_fire`, `blueprint`) or AI scene art with 3D particles/light shafts (`--export-blend` + `20` parallel runners).
- `scripts/render_kinetic_lyrics.py --mode captions`: word-by-word kinetic captions + cinema letterbox + vignette + 3D outro.

### 3. Heavy Director Song Music Video Mode (`songs/<slug>/` -> `.github/workflows/render-song-story.yml`)
- Scaffold via `scripts/new_song.py` (`--max-sec 60` for 1-minute Shorts/Reels, `0` for full song, `--fps 60` native).
- Cloud runs `analyze_song.py` -> `sync_lyrics.py` (`.lrc`, `.txt`, or auto `faster-whisper`) -> `director_plan.py` (Intro/Verse/Drop energy curves + Dutch tilt + RGB split + lens flare triggers) -> `render_song_3d_bg.py` (3D reactor stage) -> `render_kinetic_lyrics.py` (20-way 60fps MP4 streaming).

### 4. Daily Batch Queue (`.github/workflows/batch-queue.yml`)
- Accepts 1–8 comma-separated `songs/` or `stories/` slugs and renders each sequentially using all 20 parallel cloud runners per video.
