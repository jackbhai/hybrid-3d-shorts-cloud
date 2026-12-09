#!/usr/bin/env python3
"""
new_song.py — Scaffold a Song Music Video project inside songs/<slug>/.

Just point `--audio` at any mp3/wav/m4a file (optional `--lyrics` .lrc/.txt),
commit & push — GitHub Actions analyzes beats, transcribes/syncs word-by-word
lyrics, renders a 3D Blender stage + heavy kinetic lyrics, and outputs an MP4.
"""

import argparse
import json
import os
import shutil
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    p = argparse.ArgumentParser(description="Scaffold a Song Mode music video project.")
    p.add_argument("--slug", required=True, help="Folder name under songs/")
    p.add_argument("--audio", required=True, help="Path to song audio file (.mp3/.wav/.m4a)")
    p.add_argument("--lyrics", default="", help="Optional .lrc or .txt lyrics file")
    p.add_argument("--title", default="", help="Song title shown in top HUD")
    p.add_argument("--artist", default="", help="Artist name shown under title")
    p.add_argument("--lang", default="auto", help="Language hint for Whisper (auto, hi, en, pa)")
    p.add_argument("--theme", default="neon_cyber",
                   choices=["neon_cyber", "gold_cinema", "blueprint_3d", "fire_pulse"])
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"])
    p.add_argument("--fps", type=int, default=60, choices=[30, 60])
    p.add_argument("--max-sec", type=float, default=60.0, help="Trim length in seconds (60 for 1-min Short, 0=full song)")
    p.add_argument("--director-style", default="auto", choices=["auto", "aggressive", "epic_cinema", "chill_aesthetic"])
    p.add_argument("--full-3d", action="store_true",
                   help="Render every frame individually in Blender instead of fast 3D loop")
    args = p.parse_args()

    if not os.path.exists(args.audio):
        print(f"ERROR: audio file not found: {args.audio}", file=sys.stderr)
        sys.exit(1)

    slug = args.slug.strip().replace(" ", "_")
    dest = os.path.join(REPO_ROOT, "songs", slug)
    os.makedirs(dest, exist_ok=True)

    ext = os.path.splitext(args.audio)[1].lower() or ".mp3"
    audio_name = f"audio{ext}"
    shutil.copyfile(args.audio, os.path.join(dest, audio_name))

    lyrics_name = ""
    if args.lyrics:
        if not os.path.exists(args.lyrics):
            print(f"ERROR: lyrics file not found: {args.lyrics}", file=sys.stderr)
            sys.exit(1)
        lext = os.path.splitext(args.lyrics)[1].lower() or ".txt"
        lyrics_name = f"lyrics{lext}"
        shutil.copyfile(args.lyrics, os.path.join(dest, lyrics_name))

    cfg = {
        "mode": "song",
        "name": slug,
        "title": args.title or slug.replace("_", " ").title(),
        "artist": args.artist,
        "audio": audio_name,
        "lyrics": lyrics_name,
        "lang_code": args.lang,
        "theme": args.theme,
        "aspect": args.aspect,
        "fps": args.fps,
        "max_sec": args.max_sec,
        "director_style": args.director_style,
        "full_3d": bool(args.full_3d),
        "loop_frames": 180,
    }
    with open(os.path.join(dest, "config.json"), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)

    print(f"Created songs/{slug}/")
    print(f"  - config.json (theme={args.theme}, aspect={args.aspect}, fps={args.fps})")
    print(f"  - {audio_name}")
    if lyrics_name:
        print(f"  - {lyrics_name}")
    else:
        print("  - (no lyrics file — GitHub cloud will auto-transcribe word-by-word!)")
    print("\nNext: git add . && git commit -m 'new song: " + slug + "' && git push")
    print("Then in GitHub Actions: Run workflow -> mode: song, project: " + slug)


if __name__ == "__main__":
    main()
