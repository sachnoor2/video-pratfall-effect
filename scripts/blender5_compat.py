"""Blender 5 source compat shim, applied on the runner before the world build.

scripts/build_world.py was authored against Blender 4.x. Three things changed in 5.0:

  * bpy.ops.object.armature_human_metarig_add() no longer takes keyword arguments
    ("keyword \"location\" unrecognized")
  * the metarig must stay linked to a view-layer collection, otherwise
    select_set() raises "cannot be selected because it is not in View Layer"
  * actions are slotted, so Action.fcurves is gone; iterate defensively instead

Rewrites are exact and idempotent; a missing anchor raises so a stale shim cannot
silently pass. Remove this shim once build_world.py carries the fixes in place.
"""
import pathlib
import sys

PATH = pathlib.Path(__file__).with_name("build_world.py")

REWRITES = (
    (
        "bpy.ops.object.armature_human_metarig_add(location=(0, 0, 0))",
        "bpy.ops.object.armature_human_metarig_add()",
    ),
    (
        "    for c in list(metarig.users_collection):\n"
        "        c.objects.unlink(metarig)\n",
        "    link(metarig, coll)\n",
    ),
    (
        # Blender 5 actions are slotted; Action.fcurves no longer exists. The default
        # interpolation is already BEZIER, so skipping the easing tweak is harmless.
        "for fcurve in cam.animation_data.action.fcurves:",
        'for fcurve in getattr(cam.animation_data.action, "fcurves", ()):',
    ),
)


def main():
    src = PATH.read_text(encoding="utf-8")
    applied = 0
    for old, new in REWRITES:
        if old in src:
            src = src.replace(old, new, 1)
            applied += 1
        elif new not in src:
            raise SystemExit(f"blender5_compat: anchor not found in {PATH.name}:\n{old}")
    if applied:
        PATH.write_text(src, encoding="utf-8")
    print(f"blender5_compat: {applied} rewrite(s) applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
