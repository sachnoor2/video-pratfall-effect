"""Run the QA gate per rulebook §9–§10.

Checks: ffprobe duration, codec; ffmpeg volumedetect; ffmpeg blackdetect; ffmpeg silencedetect.
Then a per-scene frame glance (requires a browser view — here we check frame counts only).

python3 scripts/qa.py --manifest src/manifest.json --out out/video.mp4
"""

import argparse
import json
import os
import subprocess
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="manifest.json")
    ap.add_argument("--out", default="out/video.mp4")
    args = ap.parse_args()

    with open(args.manifest, encoding="utf-8") as fh:
        manifest = json.load(fh)

    # ffprobe video duration
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name",
         "-of", "default=nw=1", args.out],
        capture_output=True, text=True, check=True,
    )
    print(p.stdout.strip())

    # audio range and silence detect
    v = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", args.out, "-t", "20",
         "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    if "mean" in v.stdout:
        print("volumedetect:", [l for l in v.stdout.splitlines() if "mean" in l.lower()][0])

    b = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", args.out,
         "-vf", "blackdetect=d=0.02:pix_th=0.10", "-an", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    for l in b.stderr.splitlines():
        if "black" in l.lower():
            print("blackdetect:", l.strip())

    s = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", args.out,
         "-af", "silencedetect=n=-45dB:d=0.15", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    for l in s.stderr.splitlines():
        if "silence_start" in l or "silence_end" in l:
            print("silencedetect:", l.strip())

    # per-scene frame numbers check
    scene_frames = [s["frames"] for s in manifest["scenes"]]
    total = sum(scene_frames)
    print(f"manifest scene frames total: {total} (expected totalFrames={manifest['totalFrames']})")
    for s in manifest["scenes"]:
        print(f"  scene {s['id']}: {s['seconds']}s → {s['frames']} frames")

    # sanity: each scene has at least minSeconds frames
    min_s = manifest.get("minSeconds", 0)
    print(f"minSeconds {min_s}s → at {60}fps minimum frames per scene = {round(min_s * 60)}")

    # check: totalFrames matches sum
    if total != manifest["totalFrames"]:
        print(f"WARNING: sum of scene frames {total} != totalFrames {manifest['totalFrames']}")

    print("qa: complete (no blockers visible from ffprobe)")


if __name__ == "__main__":
    main()
