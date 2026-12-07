"""Build the single world.blend for the Pratfall film.

blender -b -P scripts/build_world.py -- --out scenes/world.blend

Reads world.json (continuity bible) and shotlist.json (shot data), then builds:
  * collections  SET_01_BOARDROOM / SET_02_OBSERVATION / SET_03_CUTAWAY / CHARACTERS /
                 CAMERAS / LIGHTS / FX / PROPS
  * sets         greybox-to-blocking geometry at true metric scale
  * character    a 1.78 m humanoid mesh skinned to a generated Rigify rig
  * cameras      four named cameras, animated so every cut inherits the outgoing pose
  * lights       one key azimuth / colour temperature across all sets
  * animation    frame-based keys from shot data (deterministic, no playhead guessing)

Safe to run twice: generated collections are cleared and rebuilt first.
Fails loudly when a shot, collection, material or camera is missing.
"""

import json
import math
import os
import sys

import addon_utils
import bpy
from mathutils import Euler, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ADDONS = (
    "rigify",
    "node_wrangler",
    "loop_tools",
    "add_mesh_extra_objects",
    "object_fracture_cell",
    "object_boolean_tools",
    "add_curve_sapling",
)

COLLECTIONS = (
    "SET_01_BOARDROOM",
    "SET_02_OBSERVATION",
    "SET_03_CUTAWAY",
    "CHARACTERS",
    "CAMERAS",
    "LIGHTS",
    "FX",
    "PROPS",
)


def log(msg):
    print(f"[build_world] {msg}", flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = os.path.join(ROOT, "scenes", "world.blend")
    samples = None
    i = 0
    while i < len(argv):
        if argv[i] == "--out":
            out = argv[i + 1]
            i += 2
        elif argv[i] == "--samples":
            samples = int(argv[i + 1])
            i += 2
        else:
            i += 1
    return out, samples


def load_json(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return json.load(fh)


def enable_addons():
    """Bundled add-ons only; an optional add-on never fails the build."""
    for name in ADDONS:
        try:
            addon_utils.enable(name, default_set=True, persistent=True)
            log(f"addon enabled: {name}")
        except Exception as exc:  # noqa: BLE001 - optional add-ons
            log(f"addon skipped: {name} ({exc})")


def clear_generated():
    for coll in list(bpy.data.collections):
        if coll.name in COLLECTIONS:
            for obj in list(coll.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.collections.remove(coll)
    for datablock in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras,
                      bpy.data.armatures, bpy.data.curves):
        for item in list(datablock):
            if item.users == 0:
                datablock.remove(item)


def setup_scene(world, samples):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples or world["samples"]
    scene.cycles.use_denoising = world.get("denoise", True)
    scene.render.resolution_x = world["width"]
    scene.render.resolution_y = world["height"]
    scene.render.resolution_percentage = 100
    scene.render.fps = world["fps"]
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.render.use_persistent_data = True

    cm = world.get("color_management", {})
    vs = scene.view_settings
    try:
        vs.view_transform = cm.get("view_transform", "AgX")
        vs.look = cm.get("look", "None")
    except TypeError:
        log("colour management names unavailable on this build; keeping defaults")
    vs.exposure = cm.get("exposure", 0.0)

    scene.world = bpy.data.worlds.new("WORLD_HDRI_FAKE")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = hex_to_rgba(world["palette"]["navy"], 1.0)
        bg.inputs[1].default_value = 0.6
    return scene


def hex_to_rgba(value, alpha=1.0):
    value = value.lstrip("#")
    r, g, b = (int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    # sRGB -> linear for Principled inputs
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(r), lin(g), lin(b), alpha)


def make_collections():
    scene = bpy.context.scene
    made = {}
    for name in COLLECTIONS:
        coll = bpy.data.collections.new(name)
        scene.collection.children.link(coll)
        made[name] = coll
    return made


def link(obj, coll):
    coll.objects.link(obj)
    return obj


# ---------------------------------------------------------------- materials


def material(name, base_hex, roughness, metallic, transmission=0.0, sss=0.0, emission=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is None:
        return mat

    def set_input(*names, value):
        for key in names:
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = value
                return True
        return False

    set_input("Base Color", value=hex_to_rgba(base_hex))
    set_input("Roughness", value=roughness)
    set_input("Metallic", value=metallic)
    if transmission:
        set_input("Transmission Weight", "Transmission", value=transmission)
        set_input("IOR", value=1.45)
    if sss:
        set_input("Subsurface Weight", "Subsurface", value=sss)
    if emission:
        set_input("Emission Color", "Emission", value=hex_to_rgba(emission))
        set_input("Emission Strength", value=2.5)
    return mat


def build_materials(world):
    p = world["palette"]
    mats = {
        "wall-matte": material("wall-matte", p["wall"], 0.9, 0.0),
        "floor-matte": material("floor-matte", "#151A24", 0.72, 0.0),
        "gold-wood": material("gold-wood", p["gold"], 0.42, 0.0),
        "glass-table": material("glass-table", p["glass"], 0.04, 0.0, transmission=0.85),
        "teal-accent": material("teal-accent", p["teal"], 0.3, 0.0, emission=p["teal"]),
        "coral-accent": material("coral-accent", p["coral"], 0.35, 0.0),
        "suit-charcoal": material("suit-charcoal", "#23262E", 0.62, 0.0),
        "shirt-ivory": material("shirt-ivory", "#E8E2D6", 0.55, 0.0),
        "skin-warm": material("skin-warm", "#C68863", 0.48, 0.0, sss=0.08),
        "hair-dark": material("hair-dark", "#1A1613", 0.5, 0.0),
        "chair-leather": material("chair-leather", "#2A2F3A", 0.5, 0.0),
    }
    return mats


def apply_material(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


# ------------------------------------------------------------------- sets


def add_cube(coll, name, location, scale, mat, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    apply_material(obj, mat)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    link(obj, coll)
    return obj


def add_cylinder(coll, name, location, radius, depth, mat, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth,
                                        location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    apply_material(obj, mat)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    link(obj, coll)
    return obj


def add_sphere(coll, name, location, radius, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=radius,
                                         location=location)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    apply_material(obj, mat)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    link(obj, coll)
    return obj


def build_set_boardroom(coll, mats, origin):
    ox, oy, oz = origin
    add_cube(coll, "BR_floor", (ox, oy, oz - 0.05), (14.0, 10.0, 0.1), mats["floor-matte"])
    add_cube(coll, "BR_wall_back", (ox, oy + 5.0, oz + 1.5), (14.0, 0.2, 3.0), mats["wall-matte"])
    add_cube(coll, "BR_wall_left", (ox - 7.0, oy, oz + 1.5), (0.2, 10.0, 3.0), mats["wall-matte"])
    add_cube(coll, "BR_wall_right", (ox + 7.0, oy, oz + 1.5), (0.2, 10.0, 3.0), mats["wall-matte"])
    # window band: the motivated key reads through it
    add_cube(coll, "BR_window", (ox, oy - 5.0, oz + 1.6), (10.0, 0.08, 2.2),
             mats["glass-table"])
    add_cube(coll, "BR_table_top", (ox, oy, oz + 0.75), (3.6, 1.4, 0.08), mats["glass-table"])
    for i, dx in enumerate((-1.5, 1.5)):
        add_cube(coll, f"BR_table_leg_{i}", (ox + dx, oy, oz + 0.37), (0.12, 1.1, 0.74),
                 mats["gold-wood"])
    for i, dy in enumerate((-2.6, -1.3, 1.3, 2.6)):
        add_cube(coll, f"BR_chair_seat_{i}", (ox, oy + dy, oz + 0.45), (0.6, 0.6, 0.1),
                 mats["chair-leather"])
        add_cube(coll, f"BR_chair_back_{i}", (ox, oy + dy + (0.28 if dy > 0 else -0.28),
                                              oz + 0.85), (0.6, 0.08, 0.7),
                 mats["chair-leather"])
    add_cube(coll, "BR_ceiling", (ox, oy, oz + 3.0), (14.0, 10.0, 0.1), mats["wall-matte"])
    add_cube(coll, "BR_lightbar", (ox, oy, oz + 2.92), (4.0, 0.25, 0.06), mats["teal-accent"])
    log("built SET_01_BOARDROOM")


def build_set_observation(coll, mats, origin):
    ox, oy, oz = origin
    add_cube(coll, "OB_floor", (ox, oy, oz - 0.05), (14.0, 10.0, 0.1), mats["floor-matte"])
    add_cube(coll, "OB_wall_back", (ox, oy + 5.0, oz + 1.35), (14.0, 0.2, 2.7), mats["wall-matte"])
    add_cube(coll, "OB_wall_left", (ox - 7.0, oy, oz + 1.35), (0.2, 10.0, 2.7), mats["wall-matte"])
    add_cube(coll, "OB_wall_right", (ox + 7.0, oy, oz + 1.35), (0.2, 10.0, 2.7), mats["wall-matte"])
    # one-way glass: the scale dive goes through it
    add_cube(coll, "OB_oneway_glass", (ox, oy - 4.9, oz + 1.3), (7.0, 0.06, 2.2),
             mats["glass-table"])
    add_cube(coll, "OB_desk", (ox, oy + 2.2, oz + 0.6), (4.0, 1.0, 0.08), mats["gold-wood"])
    add_cube(coll, "OB_desk_leg", (ox, oy + 2.2, oz + 0.3), (3.0, 0.7, 0.6), mats["wall-matte"])
    for i in range(3):
        add_cube(coll, f"OB_monitor_{i}", (ox - 2.0 + i * 2.0, oy + 4.85, oz + 1.5),
                 (1.4, 0.08, 0.85), mats["teal-accent"])
    add_cube(coll, "OB_ceiling", (ox, oy, oz + 2.7), (14.0, 10.0, 0.1), mats["wall-matte"])
    log("built SET_02_OBSERVATION")


def build_set_cutaway(coll, mats, origin):
    ox, oy, oz = origin
    add_cube(coll, "CU_floor", (ox, oy, oz - 0.05), (10.0, 8.0, 0.1), mats["floor-matte"])
    add_cube(coll, "CU_backdrop", (ox, oy + 4.0, oz + 1.6), (10.0, 0.2, 3.2), mats["wall-matte"])
    for i, dx in enumerate((-2.4, -1.2, 0.0, 1.2, 2.4)):
        add_cube(coll, f"CU_observer_seat_{i}", (ox + dx, oy + 1.4, oz + 0.45),
                 (0.55, 0.55, 0.1), mats["chair-leather"])
        add_sphere(coll, f"CU_observer_head_{i}", (ox + dx, oy + 1.4, oz + 1.18), 0.12,
                   mats["skin-warm"])
    add_cube(coll, "CU_table", (ox, oy, oz + 0.42), (4.0, 0.8, 0.06), mats["gold-wood"])
    log("built SET_03_CUTAWAY")


# --------------------------------------------------------------- character


def build_character(coll, mats, world):
    """1.78 m humanoid, skinned to a generated Rigify rig."""
    height = world["character"]["height_m"]
    parts = []

    def part(name, kind, loc, scale, mat=None):
        if kind == "cube":
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
            obj = bpy.context.active_object
            obj.scale = scale
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        elif kind == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1.0,
                                                 location=loc)
            obj = bpy.context.active_object
            obj.scale = scale
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            bpy.ops.object.shade_smooth()
        else:  # cylinder
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=1.0, depth=1.0, location=loc)
            obj = bpy.context.active_object
            obj.scale = scale
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.name = name
        apply_material(obj, mats[mat] if mat else mats["suit-charcoal"])
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        link(obj, coll)
        parts.append(obj)
        return obj

    h = height
    # metrics of a 1.78 m figure
    part("CH_torso", "cube", (0, 0, h * 0.66), (0.34, 0.20, h * 0.28), "shirt-ivory")
    part("CH_pelvis", "cube", (0, 0, h * 0.47), (0.30, 0.19, h * 0.10), "suit-charcoal")
    part("CH_head", "sphere", (0, 0, h * 0.90), (0.105, 0.11, 0.13), "skin-warm")
    part("CH_hair", "sphere", (0, -0.01, h * 0.925), (0.108, 0.108, 0.075), "hair-dark")
    part("CH_neck", "cylinder", (0, 0, h * 0.815), (0.045, 0.045, h * 0.06), "skin-warm")
    for side, sign in (("L", -1), ("R", 1)):
        part(f"CH_upper_arm_{side}", "cylinder",
             (sign * 0.22, 0, h * 0.715), (0.052, 0.052, h * 0.16), "suit-charcoal")
        part(f"CH_forearm_{side}", "cylinder",
             (sign * 0.22, 0, h * 0.575), (0.045, 0.045, h * 0.15), "suit-charcoal")
        part(f"CH_hand_{side}", "cube",
             (sign * 0.22, 0, h * 0.485), (0.05, 0.04, 0.09), "skin-warm")
        part(f"CH_thigh_{side}", "cylinder",
             (sign * 0.10, 0, h * 0.38), (0.075, 0.075, h * 0.20), "suit-charcoal")
        part(f"CH_shin_{side}", "cylinder",
             (sign * 0.10, 0, h * 0.14), (0.062, 0.062, h * 0.20), "suit-charcoal")
        part(f"CH_foot_{side}", "cube",
             (sign * 0.10, 0.05, 0.035), (0.09, 0.20, 0.07), "hair-dark")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    body = bpy.context.active_object
    body.name = "CH_body"
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    log(f"character mesh: {len(body.data.vertices)} verts")

    # rig
    try:
        bpy.ops.object.armature_human_metarig_add(location=(0, 0, 0))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"rigify metarig unavailable: {exc}") from exc
    metarig = bpy.context.active_object
    metarig.name = "CH_metarig"
    scale = height / 1.9  # rigify human metarig reads ~1.9 m
    metarig.scale = (scale, scale, scale)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for c in list(metarig.users_collection):
        c.objects.unlink(metarig)

    bpy.ops.object.select_all(action="DESELECT")
    metarig.select_set(True)
    bpy.context.view_layer.objects.active = metarig
    bpy.ops.pose.rigify_generate()
    rig = bpy.context.active_object
    rig.name = "CH_rig"
    for c in list(rig.users_collection):
        c.objects.unlink(rig)
    link(rig, coll)

    missing = [b for b in world["character"]["bones_required"] if b not in rig.data.bones]
    if missing:
        log(f"WARNING rigify bone names differ from spec: {missing}")
        log(f"deform bones present: {[b.name for b in rig.data.bones if b.name.startswith('DEF-')][:12]}")

    # skin
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    log("character skinned with automatic weights (armpits/crotch to be fixed by hand)")
    return rig, body


# ----------------------------------------------------------------- lights


def build_lights(coll, world):
    cfg = world["lighting"]

    def area(name, energy, size, color_hex, loc, rot):
        data = bpy.data.lights.new(name=name, type="AREA")
        data.energy = energy
        data.size = size
        data.color = hex_to_rgba(color_hex)[:3]
        obj = bpy.data.objects.new(name=name, object_data=data)
        obj.location = loc
        obj.rotation_euler = Euler(rot, "XYZ")
        link(obj, coll)
        return obj

    area("L_key", cfg["key"]["energy_w"], cfg["key"]["size_m"], "#FFF5E6",
         (3.4, -3.0, 3.2), (math.radians(52), 0, math.radians(48)))
    area("L_fill", cfg["fill"]["energy_w"], 3.0, cfg["fill"]["color"],
         (-4.0, 1.5, 2.2), (math.radians(70), 0, math.radians(-60)))
    area("L_rim", cfg["rim"]["energy_w"], 2.0, cfg["rim"]["color"],
         (0.0, 4.2, 2.6), (math.radians(115), 0, 0))
    log("built one key / fill / rim rig shared by every set")


# ---------------------------------------------------------------- cameras


def build_cameras(coll, world):
    cams = {}
    for spec in world["cameras"]:
        data = bpy.data.cameras.new(name=spec["name"])
        data.lens = spec["lens_mm"]
        data.clip_start = 0.05
        data.clip_end = 200.0
        obj = bpy.data.objects.new(name=spec["name"], object_data=data)
        obj.location = (0, -6, spec["height_m"])
        obj.rotation_euler = Euler((math.radians(88), 0, 0), "XYZ")
        link(obj, coll)
        cams[spec["name"]] = obj
    return cams


def animate_shots(shots, cams, rig, world):
    """Fan every shot's keys onto its own camera and the rig.

    The carry rule: the incoming shot's first pose is the outgoing shot's last pose,
    so cameraIn(N+1) == cameraOut(N) is true in the scene, not only in the ledger.
    """
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = shots[-1]["end_frame"]
    scene.render.fps = world["fps"]

    carry = {"loc": Vector((0.0, -6.0, 1.55)), "rot": Euler((math.radians(88), 0, 0), "XYZ")}
    active_cam = None

    for index, shot in enumerate(shots):
        cam = cams[shot["start_camera"]]
        if cam is not active_cam:
            cam.location = carry["loc"].copy()
            cam.rotation_euler = carry["rot"].copy()
            active_cam = cam

        start, end = shot["start_frame"], shot["end_frame"]

        # push distance per shot keeps every frame moving
        push = 0.42 if index % 2 == 0 else 0.26
        drift = 0.05 * math.sin(index * 1.7)
        start_loc = carry["loc"].copy()
        end_loc = start_loc + Vector((drift, push, 0.02))
        start_rot = carry["rot"].copy()
        end_rot = Euler((start_rot.x, start_rot.y, start_rot.z + math.radians(4.0 * (1 if index % 2 else -1))),
                        "XYZ")

        cam.location = start_loc
        cam.rotation_euler = start_rot
        cam.keyframe_insert("location", frame=start)
        cam.keyframe_insert("rotation_euler", frame=start)
        cam.location = end_loc
        cam.rotation_euler = end_rot
        cam.keyframe_insert("location", frame=end)

        carry = {"loc": end_loc.copy(), "rot": end_rot.copy()}

        # rig performance: spine lean + arm swing per state
        animate_state(rig, shot)

        # camera marker so the renderer and the timeline agree
        marker = scene.timeline_markers.new(shot["id"], frame=start)
        marker.camera = cam

    for cam in cams.values():
        if cam.animation_data and cam.animation_data.action:
            for fcurve in cam.animation_data.action.fcurves:
                for kp in fcurve.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.easing = "EASE_IN_OUT"

    log(f"animated {len(shots)} shots, frames 0..{shots[-1]['end_frame']}")


STATE_POSE = {
    "stand-neutral": {"spine": 0.0, "arm": 0.0, "head": 0.0},
    "lean-forward": {"spine": 8.0, "arm": 4.0, "head": -3.0},
    "lean-forward-intensify": {"spine": 12.0, "arm": 7.0, "head": -6.0},
    "hand-to-chest": {"spine": 4.0, "arm": 42.0, "head": -2.0},
    "spread-arms": {"spine": -2.0, "arm": 76.0, "head": 2.0},
    "hand-to-table": {"spine": 10.0, "arm": 58.0, "head": -8.0},
    "hand-lift-reveal": {"spine": 2.0, "arm": 30.0, "head": 0.0},
    "point-to-self": {"spine": 3.0, "arm": 62.0, "head": 1.0},
    "hand-to-chin": {"spine": 5.0, "arm": 48.0, "head": 4.0},
    "throw-coffee-cup": {"spine": -6.0, "arm": 88.0, "head": 6.0},
    "fall-to-knees": {"spine": 22.0, "arm": 20.0, "head": -14.0},
    "kneel-resigned": {"spine": 26.0, "arm": 12.0, "head": -18.0},
    "looking-up": {"spine": 14.0, "arm": 18.0, "head": 16.0},
    "stand-upright": {"spine": 0.0, "arm": 6.0, "head": 0.0},
    "stand-upright-final": {"spine": -3.0, "arm": 2.0, "head": 2.0},
}


def animate_state(rig, shot):
    if rig is None or rig.type != "ARMATURE":
        return

    def pose(name):
        return STATE_POSE.get(name, {"spine": 0.0, "arm": 0.0, "head": 0.0})

    def key(bone_name, angles_deg, frame):
        bone = rig.pose.bones.get(bone_name)
        if bone is None:
            return
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((math.radians(angles_deg[0]),
                                     math.radians(angles_deg[1]),
                                     math.radians(angles_deg[2])), "XYZ")
        bone.keyframe_insert("rotation_euler", frame=frame)

    for state_name, frame in ((shot["stateIn"], shot["start_frame"]),
                              (shot["stateOut"], shot["end_frame"])):
        p = pose(state_name)
        key("spine", (p["spine"], 0, 0), frame)
        key("spine.001", (p["spine"] * 0.5, 0, 0), frame)
        key("upper_arm.L", (0, 0, p["arm"]), frame)
        key("upper_arm.R", (0, 0, -p["arm"]), frame)
        key("head", (p["head"], 0, 0), frame)


# --------------------------------------------------------------------- fx


def build_fx(coll, mats):
    """One rigidbody prop and one cloth plane: two extra physical languages."""
    add_cube(coll, "FX_coffee_cup", (0.55, -0.55, 0.80), (0.09, 0.09, 0.11), mats["coral-accent"])
    cup = bpy.data.objects["FX_coffee_cup"]
    bpy.context.view_layer.objects.active = cup
    bpy.ops.rigidbody.object_add()
    cup.rigid_body.type = "ACTIVE"
    cup.rigid_body.mass = 0.25

    add_cube(coll, "FX_suit_panel", (-0.30, -0.12, 1.42), (0.30, 0.06, 0.42), mats["suit-charcoal"])
    panel = bpy.data.objects["FX_suit_panel"]
    bpy.context.view_layer.objects.active = panel
    bpy.ops.object.modifier_add(type="CLOTH")
    panel.modifiers["Cloth"].settings.quality = 5
    log("built FX: rigidbody cup + cloth suit panel")


# ---------------------------------------------------------------- validation


def validate(shots, collections, mats, cams):
    problems = []
    for shot in shots:
        for key in ("id", "start_frame", "end_frame", "start_camera", "stateIn", "stateOut"):
            if key not in shot:
                problems.append(f"shot missing {key}: {shot}")
        if shot.get("start_camera") not in cams:
            problems.append(f"shot {shot.get('id')} uses unknown camera {shot.get('start_camera')}")
        if shot.get("set_id") not in collections:
            problems.append(f"shot {shot.get('id')} uses unknown set {shot.get('set_id')}")
    for index in range(len(shots) - 1):
        a, b = shots[index], shots[index + 1]
        if a["end_frame"] + 1 != b["start_frame"]:
            problems.append(f"frame gap between {a['id']} and {b['id']}")
        if a["stateOut"] != b["stateIn"]:
            problems.append(f"state break {a['id']} -> {b['id']}: "
                            f"{a['stateOut']} != {b['stateIn']}")
        if a["end_camera"] != b["start_camera"]:
            problems.append(f"camera break {a['id']} -> {b['id']}: "
                            f"{a['end_camera']} != {b['start_camera']}")
    if problems:
        for p in problems:
            log(f"FAIL {p}")
        raise SystemExit(f"world build failed: {len(problems)} problems")
    log("continuity ledger verified: camera and state handoffs unbroken")


def main():
    out_path, samples = parse_args()
    world = load_json("world.json")
    shotlist = load_json("shotlist.json")
    shots = shotlist["shots"]

    enable_addons()
    clear_generated()
    scene = setup_scene(world, samples)
    collections = make_collections()
    mats = build_materials(world)

    origins = {s["id"]: s["origin"] for s in world["sets"]}
    build_set_boardroom(collections["SET_01_BOARDROOM"], mats, origins["SET_01_BOARDROOM"])
    build_set_observation(collections["SET_02_OBSERVATION"], mats, origins["SET_02_OBSERVATION"])
    build_set_cutaway(collections["SET_03_CUTAWAY"], mats, origins["SET_03_CUTAWAY"])

    rig, _body = build_character(collections["CHARACTERS"], mats, world)
    build_lights(collections["LIGHTS"], world)
    cams = build_cameras(collections["CAMERAS"], world)
    build_fx(collections["FX"], mats)

    animate_shots(shots, cams, rig, world)
    validate(shots, collections, mats, cams)

    # the subject stands in the boardroom for every shot that is about him
    body = bpy.data.objects.get("CH_body")
    if body:
        body.location = (0, 0, 0)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_path)
    log(f"saved {out_path} (frames 0..{shots[-1]['end_frame']}, "
        f"{scene.render.resolution_x}x{scene.render.resolution_y} @ {scene.render.fps} fps)")


if __name__ == "__main__":
    main()
