#!/usr/bin/env python3
"""
new_project.py — Scaffold a new explainer-Short project in seconds.

Creates shorts/<slug>/ with:
  * config.json   — same schema as shorts/sample_click_pen/config.json
  * scene.py      — copy of the sample scene.py (swap build_model() per topic)
  * real_hook.png — copy of the sample placeholder hook (replace with a real
                    1080x1920 photo of the object before the final render)

Usage:
    python scripts/new_project.py \
        --slug ceiling_fan \
        --topic "How a ceiling fan regulator controls speed" \
        --lang hi \
        --beat "Beat 1 hook line" --beat "Beat 2 line" \
        --beat "Beat 3 line" --beat "Beat 4 line" \
        --cta "Subscribe for more 3D science!"

Brand defaults match the sample project; override with --brand-name etc.
After scaffolding: edit scene.py's build_model() for the new object, replace
real_hook.png, commit + push — GitHub Actions renders the video in the cloud.
"""

import argparse
import json
import os
import shutil
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(REPO_ROOT, "shorts", "sample_click_pen")


def main():
    p = argparse.ArgumentParser(description="Scaffold a new hybrid 3D explainer Short project.")
    p.add_argument("--slug", required=True, help="Folder name under shorts/ (e.g. ceiling_fan)")
    p.add_argument("--topic", required=True, help="Topic / title of the Short")
    p.add_argument("--lang", default="hi", help="Language code for Edge TTS (default: hi)")
    p.add_argument("--beat", action="append", required=True,
                   help="One narration beat line. Repeat exactly 4 times.")
    p.add_argument("--cta", default="", help="CTA line spoken/shown at the end")
    p.add_argument("--voice", default="", help="Optional Edge-TTS voice override")
    p.add_argument("--brand-name", default="PRANSHU FILMS")
    p.add_argument("--brand-tagline", default="3D SCIENCE")
    p.add_argument("--brand-cta", default="SUBSCRIBE NOW")
    p.add_argument("--brand-done-label", default="SUBSCRIBED")
    args = p.parse_args()

    if len(args.beat) != 4:
        print(f"ERROR: exactly 4 --beat lines required, got {len(args.beat)}.", file=sys.stderr)
        sys.exit(1)

    slug = args.slug.strip().replace(" ", "_")
    dest = os.path.join(REPO_ROOT, "shorts", slug)
    if os.path.exists(dest):
        print(f"ERROR: shorts/{slug} already exists — pick another slug.", file=sys.stderr)
        sys.exit(1)
    if not os.path.isdir(SAMPLE_DIR):
        print(f"ERROR: sample project not found at {SAMPLE_DIR}", file=sys.stderr)
        sys.exit(1)

    os.makedirs(dest)

    cfg = {
        "name": slug,
        "topic": args.topic,
        "lang_code": args.lang,
        "brand": {
            "name": args.brand_name,
            "tagline": args.brand_tagline,
            "cta": args.brand_cta,
            "done_label": args.brand_done_label,
        },
        "beats": args.beat,
        "cta_line": args.cta,
    }
    if args.voice:
        cfg["voice"] = args.voice

    with open(os.path.join(dest, "config.json"), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)

    shutil.copyfile(os.path.join(SAMPLE_DIR, "scene.py"), os.path.join(dest, "scene.py"))
    shutil.copyfile(os.path.join(SAMPLE_DIR, "real_hook.png"), os.path.join(dest, "real_hook.png"))

    print(f"Created shorts/{slug}/")
    print("  - config.json   (topic, lang, 4 beats, brand, CTA)")
    print("  - scene.py      (copied from sample — edit build_model() for the new object)")
    print("  - real_hook.png (placeholder — replace with a real 1080x1920 photo)")
    print("\nNext steps:")
    print(f"  1. Edit shorts/{slug}/scene.py -> build_model() for this topic's mechanism.")
    print(f"  2. Replace shorts/{slug}/real_hook.png with a real vertical photo of the object.")
    print(f"  3. Add a row to shorts/QUEUE.md with status 'pending'.")
    print("  4. git add . && git commit -m 'new short: " + slug + "' && git push")
    print("     -> GitHub Actions renders it; download the MP4 from the run's Artifacts.")


if __name__ == "__main__":
    main()
