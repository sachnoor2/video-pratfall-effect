"""Stitch verified PNG frames and the scene WAVs into out/video.mp4.

python3 scripts/stitch.py --total 1974 --frames public/out --audio public/audio --out out/video.mp4

Every scene is resampled into one common format and padded to the exact
duration the manifest allotted it. Assembling the WAVs with `concat -c copy`
instead lets a header mismatch shorten the joined track, and `-shortest` then
silently drops the tail of the render.

Exit codes: 0 clean, 2 frames missing or duplicated, 3 assembly failed.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

SAMPLE_RATE = 48000


def ffprobe_seconds(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        return None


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

    fps = args.fps
    total_seconds = args.total / fps

    scenes = []
    for scene in manifest["scenes"]:
        wav = os.path.join(args.audio, f"{scene['id']}.wav")
        if not os.path.exists(wav):
            print(f"missing audio {wav}")
            return 3
        scenes.append((os.path.abspath(wav), scene["frames"] / fps))

    tmpdir = tempfile.mkdtemp(prefix="stitch-")
    merged = os.path.join(tmpdir, "narration.wav")

    cmd = ["ffmpeg", "-y", "-v", "error"]
    for wav, _ in scenes:
        cmd += ["-i", wav]

    chain = [
        f"[{i}:a]aresample={SAMPLE_RATE},"
        f"aformat=sample_fmts=s16:channel_layouts=mono,"
        f"apad=whole_dur={dur:.6f}[a{i}]"
        for i, (_, dur) in enumerate(scenes)
    ]
    labels = "".join(f"[a{i}]" for i in range(len(scenes)))
    graph = ";".join(chain) + ";" + labels + f"concat=n={len(scenes)}:v=0:a=1[out]"
    cmd += ["-filter_complex", graph, "-map", "[out]", "-c:a", "pcm_s16le", merged]

    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("audio assembly failed")
        print(r.stderr.strip()[-2000:])
        return 3

    audio_seconds = ffprobe_seconds(merged)
    if audio_seconds is None:
        print("could not measure assembled audio")
        return 3
    print(f"narration: {audio_seconds:.3f}s for {total_seconds:.3f}s of picture")

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-framerate", str(fps),
        "-start_number", "0",
        "-i", os.path.join(args.frames, "frame_%06d.png"),
        "-i", merged,
        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-t", f"{total_seconds:.6f}",
        args.out,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("assembly failed")
        print(r.stderr.strip()[-2000:])
        return 3

    measured = ffprobe_seconds(args.out)
    print(f"wrote {args.out}: {measured:.3f}s" if measured else f"wrote {args.out}")
    if measured is not None and abs(measured - total_seconds) > 0.05:
        print(f"duration mismatch: expected {total_seconds:.3f}s, got {measured:.3f}s")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
