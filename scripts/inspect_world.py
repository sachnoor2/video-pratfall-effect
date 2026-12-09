"""Print the facts a still cannot show: where each camera stands, where it looks,
what it hits first, and where the character actually is.

blender -b scenes/world.blend -P scripts/inspect_world.py

Runs on the runner only. No render, no writes.
"""

import json
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES = (60, 240, 500, 1150, 1500, 1900, 2450)
GRID = ((0.0, 0.0), (-0.5, 0.5), (0.5, 0.5), (-0.5, -0.5), (0.5, -0.5))
WIDTH, HEIGHT = 1080, 1920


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

    depsgraph = bpy.context.evaluated_depsgraph_get()

    for frame in FRAMES:
        shot = next((s for s in shots if s["start_frame"] <= frame <= s["end_frame"]), None)
        if shot is None:
            print(f"[inspect] frame {frame}: no shot", flush=True)
            continue
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        cam = bpy.data.objects.get(shot["start_camera"])
        if cam is None:
            print(f"[inspect] frame {frame}: camera missing", flush=True)
            continue

        matrix = cam.matrix_world
        loc = matrix.translation
        quat = matrix.to_quaternion()
        forward = quat @ Vector((0.0, 0.0, -1.0))
        right = quat @ Vector((1.0, 0.0, 0.0))
        up = quat @ Vector((0.0, 1.0, 0.0))
        lens = cam.data.lens
        tan_v = 18.0 / lens
        tan_h = tan_v * (WIDTH / HEIGHT)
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

        for sx, sy in GRID:
            ray = (forward + right * (tan_h * sx) + up * (tan_v * sy)).normalized()
            hit, hit_loc, _normal, _index, hit_obj, _matrix = scene.ray_cast(
                depsgraph, loc, ray)
            if hit:
                dist = (hit_loc - loc).length
                print(f"[inspect]   ray {sx:+.1f},{sy:+.1f} -> {hit_obj.name} at {dist:.2f} m",
                      flush=True)
            else:
                print(f"[inspect]   ray {sx:+.1f},{sy:+.1f} -> nothing", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
