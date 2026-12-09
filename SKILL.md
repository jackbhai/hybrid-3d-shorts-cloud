---
name: hybrid-3d-explainer-shorts
description: >-
  Create viral vertical (9:16) 3D engineering and visual-storytelling YouTube Shorts
  combining a photorealistic handheld-object hook with a synchronized Blender 3D
  mechanical cutaway story, fast cloned/energetic narration, and a 3D animated
  Subscribe outro. Use when the user asks to create a 3D explainer Short, viral
  science/engineering reel, "how it works" cutaway animation, or hybrid real-photo
  plus Blender storytelling video.
---

# Hybrid 3D Explainer Shorts Builder

Build high-retention `1080×1920` (`30 fps`) explainer Shorts modeled on top viral engineering channels:
1. **Beat 1 (`Real Hook`):** Photorealistic `9:16` photo of a real person holding the actual object + slow Ken Burns push-in + cyan X-ray scanner beam wipe.
2. **Beats 2–4 (`Visual Blender Story`):** Seamless transition into a blue blueprint-grid Blender 3D cutaway showing the complete physical mechanism and story step-by-step (animated trigger/hand, internal moving parts, fluid/spark/light payoff) synced frame-for-frame to audio timestamps.
3. **Beat 5 (`3D Subscribe Outro`):** Matching blueprint-stage `EXPLAINER`-style branded medallion, nameplate, cursor click, golden shockwave, `SUBSCRIBED`, ringing bell, and SFX + CTA voiceover.

---

## Prerequisites Check

Run [check_env.sh](./scripts/check_env.sh) first to verify local tools (`blender`, `ffmpeg`, `ffprobe`, and Python audio dependencies):

```bash
bash "<skill_dir>/scripts/check_env.sh"
```

If Blender `eevee` rendering or MLX audio fails inside a restricted sandbox with `No Metal device available`, re-run GPU-bound Blender/MLX commands outside the GPU sandbox (with user permission).

---

## Step-by-Step Workflow

### 1. Gather Brief & Channel Branding
Confirm (or read from the project config):
- **Topic / Mystery Hook:** Everyday object or engineering secret (`e.g., How Lighter Sparks Without Battery?`).
- **Brand Name & Tagline:** For diegetic 3D nameplate + animated Subscribe outro (`default CTA language: Hindi/English`).
- **Narration & Voice Reference (optional):** `5–10s` dry WAV sample if cloning the creator's voice via `mlx-community/chatterbox-multilingual-v3`, plus desired pace (`atempo=1.15–1.20` for snappy Shorts retention).
- **Channel Logo (optional):** `1:1` PNG for the outro medallion (if omitted, [render_subscribe_outro.py](./scripts/render_subscribe_outro.py) procedurally builds a 3D chrome/gold gear-play emblem).

### 2. Write the 4-Beat Visual Story Script
Read [storytelling_formula.md](./references/storytelling_formula.md) and draft a tight **20–27s** 4-beat script (`plus 3.53s outro = ~24–31s total`):
- **Beat 1 (`Hook`):** Everyday question pointing at the real object held in hand.
- **Beat 2 (`Trigger / Action`):** What happens first inside when the user presses/inserts/turns it.
- **Beat 3 (`Macro Core Mechanism`):** Tight macro revealing exact geometry, alignment, or energy conversion.
- **Beat 4 (`Payoff`):** Dramatic functional outcome (`ignition, unlock, snap, area proof`).

Save the script config JSON using [sample_beats.json](./examples/sample_beats.json) as your template.

### 3. Generate Audio First & Extract Exact Cut Frames
Generate audio **before** animating Blender so every camera cut and keyframe matches speech syllable-for-frame!
Run [synthesize_voice.py](./scripts/synthesize_voice.py):

```bash
python "<skill_dir>/scripts/synthesize_voice.py" \
  --config path/to/short_config.json \
  --out-dir path/to/voice_out \
  --ref-audio path/to/voice_ref.wav
```

- Outputs `<name>_voice.wav`, `<name>_voice_with_outro.wav` (`48000 Hz` mastered), and `<name>_beats.json` containing exact `main_frames`, `outro_frames` (`106`), `total_frames`, and `cuts: [1, c2, c3, c4]`.
- Always **listen** to `<name>_voice_with_outro.wav` (`read_file` on audio) before proceeding to verify crisp pronunciation and energetic speed.

### 4. Generate & Verify the Real Opening Photo Hook
Invoke the `image-generator` subagent (or user-provided photo) for a **vertical `9:16` (`1080×1920`) photorealistic portrait** of a person clearly holding the real object in foreground focus with natural lighting, accurate 5-finger anatomy, and **zero text/watermarks**.
- Inspect the generated image (`read_file`) to confirm clean framing and hand anatomy.
- Normalize to exact `1080×1920` PNG:
  ```bash
  ffmpeg -y -i raw_hook.jpg -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" -frames:v 1 real_hook.png
  ```

### 5. Build, Preview, & Render Blender 5.x Scene + 3D Outro
Follow [blender_templates.md](./references/blender_templates.md) strictly so geometry, materials, and camera choreography stay bug-free:
1. Map `real_hook.png` onto an unlit `ShaderNodeEmission` (`Strength = 1.0`) `9:16` plane in Beat 1 (`frames 1..c2-1`) with slow Ken Burns push-in and a glowing cyan `XRayScannerBar` sweeping down across the object right before `c2`.
2. Switch cleanly at frame `c2` to the procedural **BlueprintGrid** studio stage + cutaway 3D model, animated stylized thumb/tool if needed, exact kinematic mechanism (`zero floating gaps or Z-fighting`), dynamic helical springs, glowing LED status bars, and diegetic 3D Brand Nameplate.
3. **Mandatory Preview Gate:** Render 5 still previews (`hook`, `scanner`, `shot2`, `shot3`, `shot4`) with `--preview-only --samples 16`, inspect **every PNG** (`read_file`), and fix any clipping, AgX color washout (`clamp bright emissions to 2.0–4.5`), or framing cutoff before full rendering.
4. Render the full `main_frames` PNG sequence (`frame_0001.png` .. `frame_NNNN.png`).
5. Render (or reuse cached) `106`-frame animated 3D Subscribe outro using [render_subscribe_outro.py](./scripts/render_subscribe_outro.py):
   ```bash
   blender --background --python-exit-code 1 --python "<skill_dir>/scripts/render_subscribe_outro.py" -- \
     --out-dir path/to/outro_render \
     --brand "YOUR BRAND" \
     --tagline "3D MECHANICS" \
     --cta "SUBSCRIBE NOW" \
     --done-label "SUBSCRIBED" \
     --logo path/to/logo.png \
     --samples 16
   ```

### 6. Mux, Verify Metadata, & Watch End-to-End
Run [mux_short.sh](./scripts/mux_short.sh):

```bash
bash "<skill_dir>/scripts/mux_short.sh" \
  path/to/main_render/frames \
  path/to/outro_render/frames \
  path/to/voice_out/<name>_voice_with_outro.wav \
  path/to/<name>_final.mp4
```

- Verify `ffprobe` prints `1080x1920`, `30 fps`, `yuv420p`, `48000 Hz`, and exact frame count `main_frames + 106`.
- Watch and listen to `<name>_final.mp4` via `read_file` end-to-end before delivering, and write a companion `<name>_upload.md` with YouTube Title, Description, Hashtags, and Pinned Comment.
