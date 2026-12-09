"""Print the facts a still cannot show: where each camera stands, where it looks,
and where the character actually is.

blender -b scenes/world.blend -P scripts/inspect_world.py

Runs on the runner only. No render, no writes.
"""

import json
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES = (60, 240, 500, 1150, 1500, 1900, 2450)


def load(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return json.load(fh)


def main():
    shots = load("shotlist.json")["shots"]
    scene = bpy.context.scene

    body = bpy.data.objects.get("CH_body")
    rig = bpy.data.objects.get("CH_rig")
    if body is None or rig is None:
        print("[inspect] FAIL character objects missing", flush=True)
        return 1

    for coll in bpy.data.collections:
        print(f"[inspect] collection {coll.name}: {len(coll.objects)} objects", flush=True)
    print(f"[inspect] body verts={len(body.data.vertices)} groups={len(body.vertex_groups)} "
          f"modifiers={[m.type for m in body.modifiers]}", flush=True)

    for frame in FRAMES:
        shot = next((s for s in shots if s["start_frame"] <= frame <= s["end_frame"]), None)
        if shot is None:
            print(f"[inspect] frame {frame}: no shot", flush=True)
            continue
        scene.frame_set(frame)
        cam = bpy.data.objects.get(shot["start_camera"])
        if cam is None:
            print(f"[inspect] frame {frame}: camera missing", flush=True)
            continue
        loc = cam.matrix_world.translation
        forward = cam.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
        aim = loc + forward * 3.0
        corners = [body.matrix_world @ Vector(c) for c in body.bound_box]
        lo, hi = corners[0].copy(), corners[0].copy()
        for c in corners[1:]:
            lo = Vector((min(lo[i], c[i]) for i in range(3)))
            hi = Vector((max(hi[i], c[i]) for i in range(3)))
        print(f"[inspect] frame {frame} shot={shot['id']} set={shot['set_id']} "
              f"cam={shot['start_camera']} cam_at=({loc.x:.2f},{loc.y:.2f},{loc.z:.2f}) "
              f"aim3m=({aim.x:.2f},{aim.y:.2f},{aim.z:.2f}) "
              f"body_x=({lo.x:.2f}..{hi.x:.2f}) body_y=({lo.y:.2f}..{hi.y:.2f}) "
              f"body_z=({lo.z:.2f}..{hi.z:.2f})", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
