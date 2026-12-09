"""Generate Hinglish narration WAVs with the free Piper Pratham model on the GitHub runner.

Runs strictly on GitHub Actions (ubuntu-latest): nothing here runs on the user's
local machine or phone. Piper Pratham is a free downloadable model (no credits).

    python3 scripts/generate_voice.py --model models/hi_IN-pratham-medium.onnx --out public/audio

Writes one processed WAV per scene in narration.json: public/audio/<scene-id>.wav.
Speed is locked: narration.json lengthScale must be 1.0 or slower.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Pitch -2 semitones by resampling (atempo restores duration) + the documented chain.
FILTER = (
    "asetrate=48000*0.8908987,atempo=1.122462,"
    "highpass=f=55,"
    "equalizer=f=160:w=1.0:g=3,"
    "equalizer=f=3300:w=1.4:g=-2.5,"
    "treble=g=-3:f=6500,"
    "acompressor=threshold=0.1:ratio=3:attack=10:release=200:makeup=1.5,"
    "asoftclip=type=tanh:threshold=0.85,"
    "aecho=0.9:0.85:41|73:0.13|0.09,"
    "loudnorm=I=-18:TP=-1.5:LRA=11"
)


PRODUCTION_VOICE = "hi_IN-pratham-medium"
MIN_LENGTH_SCALE = 1.0  # never speak faster than 1x; slower is allowed


def run_piper(model, text, out_wav, length_scale):
    """Synthesise with Piper at the given length scale (1.0 = 1x)."""
    for cmd in (
        ["piper", "--model", model, "--length_scale", f"{length_scale:.2f}",
         "--output_file", out_wav],
        ["python3", "-m", "piper", "--model", model, "--length_scale", f"{length_scale:.2f}",
         "--output_file", out_wav],
    ):
        try:
            r = subprocess.run(cmd, input=text, text=True, capture_output=True)
        except FileNotFoundError:
            continue
        if r.returncode == 0 and os.path.exists(out_wav) and os.path.getsize(out_wav) > 0:
            return
    raise SystemExit(f"piper synthesis failed for text: {text[:40]!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.path.join(ROOT, "models", "hi_IN-pratham-medium.onnx"))
    ap.add_argument("--narration", default=os.path.join(ROOT, "narration.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "public", "audio"))
    args = ap.parse_args()

    # Only the free Pratham Hindi medium model is allowed for production.
    model_name = os.path.basename(args.model)
    if model_name != f"{PRODUCTION_VOICE}.onnx":
        raise SystemExit(
            f"voice must be {PRODUCTION_VOICE}.onnx, got {model_name!r}"
        )

    with open(args.narration, encoding="utf-8") as fh:
        narration = json.load(fh)

    length_scale = float(narration.get("lengthScale", 1.0))
    if length_scale < MIN_LENGTH_SCALE:
        raise SystemExit(
            f"lengthScale {length_scale} is faster than 1x; production narration is 1x "
            f"or slower (>= {MIN_LENGTH_SCALE})"
        )
    print(f"voice={PRODUCTION_VOICE} length_scale={length_scale:.2f} (1.0 = 1x)")

    os.makedirs(args.out, exist_ok=True)

    for scene in narration["scenes"]:
        sid = scene["id"]
        text = scene["text"]
        raw = os.path.join(tempfile.gettempdir(), f"{sid}.raw.wav")
        processed = os.path.join(args.out, f"{sid}.wav")
        run_piper(args.model, text, raw, length_scale)
        proc = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", raw, "-af", FILTER, processed],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise SystemExit(
                f"ffmpeg filter chain failed for {sid} (exit {proc.returncode}):\n"
                f"filter={FILTER}\n{proc.stderr}"
            )
        print(f"generated {processed}")


if __name__ == "__main__":
    sys.exit(main())
