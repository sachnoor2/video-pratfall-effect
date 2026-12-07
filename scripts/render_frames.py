"""Render absolute, contiguous PNG frames from the single world.blend.

blender -b scenes/world.blend -P scripts/render_frames.py -- --start 0 --end 311

Frames land in public/out/frame_######.png and never restart per shot, so a gap is
detectable. The camera for each frame comes from shotlist.json, not from a guess.
"""

import json
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def log(msg):
    print(f"[render_frames] {msg}", flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = {"start": None, "end": None, "out": os.path.join(ROOT, "public", "out"),
            "percent": 100, "samples": None}
    i = 0
    while i < len(argv):
        key = argv[i].lstrip("-")
        if key in ("start", "end", "samples", "percent"):
            args[key] = int(argv[i + 1])
            i += 2
        elif key == "out":
            args["out"] = argv[i + 1]
            i += 2
        else:
            i += 1
    if args["start"] is None or args["end"] is None:
        raise SystemExit("--start and --end are required")
    return args


def load(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return json.load(fh)


def camera_for(frame, shots):
    for shot in shots:
        if shot["start_frame"] <= frame <= shot["end_frame"]:
            return shot["start_camera"]
    raise SystemExit(f"frame {frame} is outside every shot in shotlist.json")


def main():
    args = parse_args()
    world = load("world.json")
    shots = load("shotlist.json")["shots"]

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args["samples"] or world["samples"]
    scene.cycles.use_denoising = world.get("denoise", True)
    scene.render.resolution_x = world["width"]
    scene.render.resolution_y = world["height"]
    scene.render.resolution_percentage = args["percent"]
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = os.path.join(args["out"], "frame_")
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    scene.render.use_overwrite = False
    scene.render.use_placeholder = False

    os.makedirs(args["out"], exist_ok=True)

    for frame in range(args["start"], args["end"] + 1):
        scene.frame_set(frame)
        cam_name = camera_for(frame, shots)
        cam = bpy.data.objects.get(cam_name)
        if cam is None:
            raise SystemExit(f"camera object missing: {cam_name}")
        scene.camera = cam
        scene.render.filepath = os.path.join(args["out"], f"frame_{frame:06d}.png")
        bpy.ops.render.render(write_still=True)
        if frame % 10 == 0:
            log(f"frame {frame} written")

    log(f"range {args['start']}..{args['end']} complete")


if __name__ == "__main__":
    main()
