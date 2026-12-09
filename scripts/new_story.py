#!/usr/bin/env python3
"""
new_story.py — Scaffold a multi-scene 3D Story Video inside stories/<slug>/.

Usage:
    python scripts/new_story.py \
        --slug samudra_manthan \
        --topic "Story of Samudra Manthan" \
        --lang hi \
        --theme cosmos \
        --scene "Scene 1|Narration text...|cosmos|push_in" \
        --scene "Scene 2|Narration text...|forge_fire|orbit" \
        --cta "Aisi aur kahaniyon ke liye subscribe karein!"
"""

import argparse
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    p = argparse.ArgumentParser(description="Scaffold a multi-scene 3D Story video project.")
    p.add_argument("--slug", required=True)
    p.add_argument("--topic", required=True)
    p.add_argument("--lang", default="hi")
    p.add_argument("--theme", default="cosmos",
                   choices=["cosmos", "blueprint", "forge_fire", "cyber_city", "temple_gold"])
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"])
    p.add_argument("--scene", action="append", required=True,
                   help="Format: 'Title|Narration|preset|camera_motion' (Title/preset/motion optional)")
    p.add_argument("--cta", default="ऐसी ही कहानियों के लिए सब्सक्राइब करें!")
    p.add_argument("--brand-name", default="PRANSHU FILMS")
    p.add_argument("--brand-tagline", default="3D STORIES")
    p.add_argument("--director-style", default="epic_cinema", choices=["epic_cinema", "aggressive", "chill_aesthetic"])
    p.add_argument("--no-captions", action="store_true")
    p.add_argument("--no-outro", action="store_true")
    args = p.parse_args()

    slug = args.slug.strip().replace(" ", "_")
    dest = os.path.join(REPO_ROOT, "stories", slug)
    if os.path.exists(dest):
        print(f"ERROR: stories/{slug} already exists.", file=sys.stderr)
        sys.exit(1)
    os.makedirs(dest, exist_ok=True)

    scenes = []
    for i, raw in enumerate(args.scene):
        parts = [x.strip() for x in raw.split("|")]
        if len(parts) == 1:
            title, narr, preset, motion = f"PART {i + 1}", parts[0], args.theme, "push_in"
        elif len(parts) == 2:
            title, narr, preset, motion = parts[0], parts[1], args.theme, "push_in"
        elif len(parts) == 3:
            title, narr, preset, motion = parts[0], parts[1], parts[2] or args.theme, "push_in"
        else:
            title, narr, preset, motion = parts[0], parts[1], parts[2] or args.theme, parts[3] or "push_in"
        scenes.append({
            "id": i + 1,
            "title": title,
            "narration": narr,
            "preset": preset,
            "camera_motion": motion,
            "image": "",
        })

    cfg = {
        "mode": "story",
        "name": slug,
        "topic": args.topic,
        "lang_code": args.lang,
        "theme": args.theme,
        "aspect": args.aspect,
        "director_style": args.director_style,
        "cinema_bars": True,
        "captions": not args.no_captions,
        "include_outro": not args.no_outro,
        "brand": {
            "name": args.brand_name,
            "tagline": args.brand_tagline,
            "cta": "SUBSCRIBE NOW",
            "done_label": "SUBSCRIBED",
        },
        "scenes": scenes,
        "cta_line": args.cta,
    }
    with open(os.path.join(dest, "config.json"), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)

    print(f"Created stories/{slug}/config.json ({len(scenes)} scenes)")
    print("Optional: add scene_01.png .. scene_NN.png inside stories/" + slug + "/ and set 'image' in config.json.")
    print("Next: git add . && git commit -m 'new story: " + slug + "' && git push")
    print("Then in GitHub Actions: Run workflow -> mode: story, project: " + slug)


if __name__ == "__main__":
    main()
