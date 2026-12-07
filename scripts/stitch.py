"""Stitch verified PNG frames and the scene WAVs into out/video.mp4.

python3 scripts/stitch.py --frames public/out --total 2508 --audio public/audio --out out/video.mp4

Exit codes: 0 clean, 2 frames missing or duplicated, 3 assembly failed.
"""

import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="public/out")
    ap.add_argument("--total", type=int, required=True)
    ap.add_argument("--audio", default="public/audio")
    ap.add_argument("--manifest", default="manifest.json")
    ap.add_argument("--out", default="out/video.mp4")
    ap.add_argument("--fps", type=int, default=60)
    args = ap.parse_args()

    verify = subprocess.run(
        [sys.executable, os.path.join(os.path.dirname(__file__), "verify_frames.py"),
         "--dir", args.frames, "--total", str(args.total)]
    )
    if verify.returncode != 0:
        return 2

    with open(args.manifest, encoding="utf-8") as fh:
        manifest = json.load(fh)

    # one audio track per scene, concatenated in manifest order
    audio_parts = []
    for scene in manifest["scenes"]:
        wav = os.path.join(args.audio, f"{scene['id']}.wav")
        if not os.path.exists(wav):
            print(f"missing audio {wav}")
            return 3
        audio_parts.append(wav)

    tmpdir = tempfile.mkdtemp(prefix="stitch-")
    concat_list = os.path.join(tmpdir, "audio.txt")
    with open(concat_list, "w", encoding="utf-8") as fh:
        for wav in audio_parts:
            fh.write(f"file '{os.path.abspath(wav)}'\n")
    merged = os.path.join(tmpdir, "narration.wav")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                        "-i", concat_list, "-c", "copy", merged])
    if r.returncode != 0:
        print("audio concat failed")
        return 3

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-framerate", str(args.fps),
        "-start_number", "0",
        "-i", os.path.join(args.frames, "frame_%06d.png"),
        "-i", merged,
        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        args.out,
    ]
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print("assembly failed")
        return 3

    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
