# Hybrid 3D Cloud Studio — Heavy Cinema Explainer, Story & Song Videos ☁️🎬

**100% Cloud-Based Blender 5.x + Heavy Cinematic Director + Kinetic Lyrics + Edge-TTS + Faster-Whisper Studio** running on **20-way parallel GitHub Actions** (`0% phone RAM`).

Upgraded from [pandeymynk/hybrid-3d-explainer-shorts](https://github.com/pandeymynk/hybrid-3d-explainer-shorts) for **1 to 8 daily videos** (up to 1 minute+ each) across **3 complete modes**:

1. **Explainer Shorts (`shorts/<slug>/` -> `render-short.yml`)**
   - Photorealistic `9:16` opening hook + cyan X-ray scanner + Blender 5.0.1 cutaway mechanism + 3D Subscribe outro (with spoken CTA) + `60fps` motion boost.
2. **Heavy Cinema Story Videos (`stories/<slug>/` -> `render-song-story.yml`)**
   - Multi-scene 3D dioramas (`cosmos`, `temple_gold`, `cyber_city`, `forge_fire`, `blueprint`) or AI artwork scenes with 3D dust/beams + **Heavy Cinematic Director** camera choreography (`dutch_angle_push`, `epic_crane_rise`, `dramatic_orbit`, `whip_pan_cut`, `crash_zoom_drop`) + ambient cinema soundbed & transition booms (`generate_story_tts.py`) + word-by-word animated captions + cinema letterbox & vignette + 3D Subscribe outro.
3. **Heavy Kinetic Song Music Videos (`songs/<slug>/` -> `render-song-story.yml`)**
   - Drop ANY song file (`.mp3`/`.wav`/`.m4a`) -> automatic BPM/bass/drop detection (`analyze_song.py`) + `faster-whisper` / `.lrc` / `.txt` word-level lyrics sync (`sync_lyrics.py`) + **Heavy Director Plan** (`director_plan.py`) + Blender 5.x 3D Reactor Stage (`render_song_3d_bg.py`) + **60fps native** heavy kinetic lyrics with active-word laser underlines, 3D tilt, bass RGB split, anamorphic lens flares, shockwaves, 36-band spectrum, and bokeh (`render_kinetic_lyrics.py`).
4. **Daily Batch Queue (`batch-queue.yml`)**
   - Queue up to **8 Song + Story videos** (`projects: "song1,story1,song2..."`) in one click — runs sequentially giving ALL `20` cloud runners to each video (~4–10 mins per 1-minute video) with live `ntfy` phone notifications.

---

## Quick Start

### Song Mode (Just Give Song File)
```bash
python scripts/new_song.py --slug my_track \
  --audio /path/to/song.mp3 \
  --title "MY SONG" --artist "ARTIST NAME" \
  --theme neon_cyber --aspect 9:16 --max-sec 60 --director-style aggressive
```

### Story Mode (From Story Idea)
```bash
python scripts/new_story.py --slug cosmic_mystery \
  --topic "Secret of Black Holes" --lang hi --theme cosmos --aspect 9:16 \
  --scene "PART 1|Narration 1...|cosmos|dutch_angle_push" \
  --scene "PART 2|Narration 2...|forge_fire|epic_crane_rise" \
  --scene "PART 3|Narration 3...|temple_gold|dramatic_orbit" \
  --cta "Aisi aur kahaniyon ke liye subscribe karein!"
```

### Batch Queue (1 to 8 Videos/Day)
In GitHub **Actions -> Batch Queue (Up to 8 Daily Videos) -> Run workflow**, enter comma-separated slugs (e.g. `my_track,cosmic_mystery`) and download each `.mp4` from Artifacts or via `ntfy` alerts.

---

## License

MIT (`LICENSE`)
