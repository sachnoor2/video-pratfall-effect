"""Measure the processed WAVs and write src/manifest.json. Never type a duration.

python3 scripts/build_manifest.py --audio public/audio --narration narration.json --out src/manifest.json

For each scene: frames = round((seconds + pad) * fps). totalFrames is the sum.
"""

import argparse
import json
import os
import subprocess


def probe_seconds(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", default="public/audio")
    ap.add_argument("--narration", default="narration.json")
    ap.add_argument("--out", default="manifest.json")
    ap.add_argument("--engine", default="piper")
    ap.add_argument("--voice", default="hi_IN-pratham-medium")
    args = ap.parse_args()

    with open(args.narration, encoding="utf-8") as fh:
        narration = json.load(fh)

    fps = narration["fps"]
    pad = narration["pad"]
    min_seconds = narration.get("minSeconds", 0.0)

    scenes = []
    total = 0
    for scene in narration["scenes"]:
        wav = os.path.join(args.audio, f"{scene['id']}.wav")
        if not os.path.exists(wav):
            raise SystemExit(f"missing audio: {wav}")
        seconds = probe_seconds(wav)
        seconds = max(seconds, min_seconds)
        frames = round((seconds + pad) * fps)
        total += frames
        scenes.append({
            "id": scene["id"],
            "seconds": round(seconds, 3),
            "frames": frames,
            "caption": scene.get("caption", ""),
        })
        print(f"{scene['id']}: {seconds:.3f}s + {pad}s pad -> {frames} frames")

    manifest = {
        "fps": fps,
        "pad": pad,
        "engine": args.engine,
        "voice": args.voice,
        "totalFrames": total,
        "scenes": scenes,
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    print(f"wrote {args.out}: totalFrames={total} ({total / fps:.2f}s measured)")


if __name__ == "__main__":
    main()
