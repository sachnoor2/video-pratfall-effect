"""Build the single world.blend for the Pratfall film.

blender -b --python-exit-code 1 -P scripts/build_world.py -- --out scenes/world.blend

What this file guarantees, because the first cut failed on all three:

  * SETS   three dressed rooms at 0 m / 20 m / 40 m: boardroom, observation lab,
           crowd room. Floors, walls, ceiling, window glow, furniture, props.
  * PERSON one 1.80 m character built from solid parts, skinned 1.0 to a hand
           built armature whose bone names come from world.json. No automatic
           weights, so the skin can never silently fail.
  * CAMERA every shot gets a camera placed INSIDE its own set, aimed at the
           character's chest or face. The film is never shot through a wall.

The character stands at the anchor of the shot's set, so the person is in frame
for every shot of the film.
"""

import json
import math
import os
import sys

import bpy
from mathutils import Euler, Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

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

# Where the character stands in each set, in world metres. Feet on Z = 0.
# Each room is 14 x 10 m, so the origins must be at least 14 m apart. At 8 m
# apart the rooms cut through each other and other walls stood inside the shots.
SET_ANCHOR = {
    "SET_01_BOARDROOM": Vector((0.0, 0.0, 0.0)),
    "SET_02_OBSERVATION": Vector((20.0, 0.0, 0.0)),
    "SET_03_CUTAWAY": Vector((40.0, 0.0, 0.0)),
}

# One camera language for every set: position and aim are offsets from the
# character anchor, so a camera always looks at the person from inside the room.
CAMERA_RIG = {
    "cam-wide": {"lens": 30, "loc": (0.30, 3.40, 1.60), "aim": (0.0, 0.0, 1.15)},
    "cam-action": {"lens": 45, "loc": (0.95, 2.10, 1.50), "aim": (0.0, 0.0, 1.10)},
    "cam-macro": {"lens": 85, "loc": (0.35, 1.30, 1.62), "aim": (0.0, 0.0, 1.66)},
    "cam-pov": {"lens": 26, "loc": (-1.90, 2.90, 1.72), "aim": (0.0, 0.0, 1.15)},
}

# name -> (rotation in degrees per bone, root drop in metres)
POSES = {
    "stand-neutral": ({}, 0.0),
    "lean-forward": ({"DEF-spine": (10, 0, 0), "DEF-chest": (6, 0, 0), "DEF-head": (-4, 0, 0)}, 0.0),
    "lean-forward-intensify": ({"DEF-spine": (16, 0, 0), "DEF-chest": (9, 0, 0),
                                "DEF-head": (-8, 0, 0)}, 0.0),
    "hand-to-chest": ({"DEF-spine": (4, 0, 0), "DEF-upper_arm.R": (-72, 0, 14),
                       "DEF-forearm.R": (-68, 0, 0), "DEF-head": (-2, 0, 0)}, 0.0),
    "spread-arms": ({"DEF-upper_arm.L": (0, 0, -58), "DEF-upper_arm.R": (0, 0, 58),
                     "DEF-forearm.L": (-18, 0, 0), "DEF-forearm.R": (-18, 0, 0),
                     "DEF-head": (2, 0, 0)}, 0.0),
    "hand-to-table": ({"DEF-spine": (14, 0, 0), "DEF-upper_arm.R": (-58, 0, 10),
                       "DEF-forearm.R": (-30, 0, 0), "DEF-head": (-10, 0, 0)}, 0.0),
    "hand-lift-reveal": ({"DEF-spine": (2, 0, 0), "DEF-upper_arm.R": (-40, 0, 0),
                          "DEF-forearm.R": (-55, 0, 0)}, 0.0),
    "point-to-self": ({"DEF-upper_arm.L": (-52, 0, 20), "DEF-forearm.L": (-78, 0, 0),
                       "DEF-head": (2, 0, 0)}, 0.0),
    "hand-to-chin": ({"DEF-spine": (5, 0, 0), "DEF-upper_arm.R": (-48, 0, 24),
                      "DEF-forearm.R": (-92, 0, 0), "DEF-head": (5, 0, 0)}, 0.0),
    "throw-coffee-cup": ({"DEF-spine": (-8, 0, 0), "DEF-upper_arm.R": (-92, 0, 18),
                          "DEF-forearm.R": (-14, 0, 0), "DEF-head": (8, 0, 0)}, 0.0),
    "fall-to-knees": ({"DEF-spine": (18, 0, 0), "DEF-chest": (10, 0, 0),
                       "DEF-thigh.L": (-52, 0, 0), "DEF-thigh.R": (-52, 0, 0),
                       "DEF-shin.L": (92, 0, 0), "DEF-shin.R": (92, 0, 0),
                       "DEF-upper_arm.L": (-28, 0, -18), "DEF-upper_arm.R": (-28, 0, 18),
                       "DEF-head": (-14, 0, 0)}, -0.34),
    "kneel-resigned": ({"DEF-spine": (24, 0, 0), "DEF-chest": (12, 0, 0),
                        "DEF-thigh.L": (-58, 0, 0), "DEF-thigh.R": (-58, 0, 0),
                        "DEF-shin.L": (98, 0, 0), "DEF-shin.R": (98, 0, 0),
                        "DEF-upper_arm.L": (-14, 0, -14), "DEF-upper_arm.R": (-14, 0, 14),
                        "DEF-head": (-22, 0, 0)}, -0.38),
    "looking-up": ({"DEF-spine": (10, 0, 0), "DEF-chest": (5, 0, 0),
                    "DEF-thigh.L": (-44, 0, 0), "DEF-thigh.R": (-44, 0, 0),
                    "DEF-shin.L": (78, 0, 0), "DEF-shin.R": (78, 0, 0),
                    "DEF-head": (18, 0, 0)}, -0.26),
    "stand-upright": ({"DEF-upper_arm.L": (0, 0, -10), "DEF-upper_arm.R": (0, 0, 10)}, 0.0),
    "stand-upright-final": ({"DEF-spine": (-3, 0, 0), "DEF-head": (3, 0, 0),
                             "DEF-upper_arm.L": (0, 0, -4),
                             "DEF-upper_arm.R": (0, 0, 4)}, 0.0),
}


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


def clear_generated():
    # The startup file ships a default cube, lamp and camera. They sit on the
    # world origin, which is where SET_01 and the actor stand, so they would
    # block every boardroom shot. Wipe every object, then rebuild.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for datablock in (bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                      bpy.data.cameras, bpy.data.armatures, bpy.data.curves):
        for item in list(datablock):
            if item.users == 0:
                datablock.remove(item)


def hex_to_rgba(value, alpha=1.0):
    value = value.lstrip("#")
    r, g, b = (int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (lin(r), lin(g), lin(b), alpha)


def setup_scene(world, samples):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples or world["samples"]
    scene.cycles.use_adaptive_sampling = True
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
        bg.inputs[1].default_value = 0.5
    return scene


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


def move_to(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    link(obj, coll)
    return obj


# ---------------------------------------------------------------- materials


def material(name, base_hex, roughness, metallic, transmission=0.0, sss=0.0, emission=None,
             emission_strength=2.5):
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
    if sss:
        set_input("Subsurface Weight", "Subsurface", value=sss)
    if emission:
        set_input("Emission Color", "Emission", value=hex_to_rgba(emission))
        set_input("Emission Strength", value=emission_strength)
    return mat


def build_materials(world):
    p = world["palette"]
    return {
        "wall-matte": material("wall-matte", p["wall"], 0.9, 0.0),
        "floor-matte": material("floor-matte", "#151A24", 0.62, 0.0),
        "gold-wood": material("gold-wood", p["gold"], 0.42, 0.0),
        "glass-table": material("glass-table", p["glass"], 0.10, 0.0),
        "teal-accent": material("teal-accent", p["teal"], 0.3, 0.0),
        "coral-accent": material("coral-accent", p["coral"], 0.35, 0.0),
        "suit-charcoal": material("suit-charcoal", "#2A2E38", 0.6, 0.0),
        "shirt-ivory": material("shirt-ivory", "#E8E2D6", 0.5, 0.0),
        "shirt-soft": material("shirt-soft", "#B9C6D6", 0.55, 0.0),
        "skin-warm": material("skin-warm", "#C68863", 0.45, 0.0, sss=0.06),
        "hair-dark": material("hair-dark", "#17120F", 0.5, 0.0),
        "chair-leather": material("chair-leather", "#343B49", 0.5, 0.0),
        "screen-glow": material("screen-glow", "#0A3B3A", 0.25, 0.0, emission=p["teal"]),
        "window-glow": material("window-glow", "#2B3A55", 0.2, 0.0, emission="#8FD8E8",
                                emission_strength=1.1),
        "lamp-warm": material("lamp-warm", "#3A2A12", 0.3, 0.0, emission=p["gold"]),
        "plant-leaf": material("plant-leaf", "#2F6B4F", 0.6, 0.0),
    }


def apply_material(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


# ------------------------------------------------------------------ shapes


def add_cube(coll, name, location, scale, mat, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    apply_material(obj, mat)
    move_to(obj, coll)
    return obj


def add_cylinder(coll, name, location, radius, depth, mat, rotation=(0, 0, 0), verts=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth,
                                        location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    apply_material(obj, mat)
    move_to(obj, coll)
    return obj


def add_sphere(coll, name, location, radius, mat, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, radius=radius,
                                         location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.object.shade_smooth()
    apply_material(obj, mat)
    move_to(obj, coll)
    return obj


# -------------------------------------------------------------------- sets


def build_shell(coll, mats, o, tag, width=14.0, depth=10.0, height=3.0):
    """Floor, four walls, ceiling and a lit window band. Same shell, dressed per set."""
    cx, cy = o.x, o.y
    add_cube(coll, f"{tag}_floor", (cx, cy, -0.05), (width, depth, 0.1), mats["floor-matte"])
    add_cube(coll, f"{tag}_ceiling", (cx, cy, height + 0.05), (width, depth, 0.1), mats["wall-matte"])
    add_cube(coll, f"{tag}_wall_back", (cx, cy + depth / 2, height / 2),
             (width, 0.2, height), mats["wall-matte"])
    add_cube(coll, f"{tag}_wall_left", (cx - width / 2, cy, height / 2),
             (0.2, depth, height), mats["wall-matte"])
    add_cube(coll, f"{tag}_wall_right", (cx + width / 2, cy, height / 2),
             (0.2, depth, height), mats["wall-matte"])
    # the front wall is the light source: a solid wall with a bright window band
    add_cube(coll, f"{tag}_wall_front", (cx, cy - depth / 2, height / 2),
             (width, 0.2, height), mats["wall-matte"])
    add_cube(coll, f"{tag}_window", (cx, cy - depth / 2 + 0.16, 1.75),
             (width * 0.72, 0.06, 1.9), mats["window-glow"])
    for i in range(4):
        add_cube(coll, f"{tag}_mullion_{i}", (cx - width * 0.27 + i * width * 0.18,
                                             cy - depth / 2 + 0.10, 1.75),
                 (0.06, 0.08, 1.9), mats["wall-matte"])
    add_cube(coll, f"{tag}_lightbar", (cx, cy, height - 0.08), (width * 0.45, 0.24, 0.06),
             mats["lamp-warm"])


def build_set_boardroom(coll, mats, o):
    build_shell(coll, mats, o, "BR")
    # glass boardroom table to the camera's left, with two chairs
    add_cube(coll, "BR_table_top", (o.x - 3.2, o.y - 0.4, 0.74), (2.6, 1.1, 0.08),
             mats["glass-table"])
    for i, dx in enumerate((-1.0, 1.0)):
        add_cube(coll, f"BR_table_leg_{i}", (o.x - 3.2 + dx, o.y - 0.4, 0.35),
                 (0.10, 0.9, 0.70), mats["gold-wood"])
    for i, dy in enumerate((-1.15, 0.35)):
        add_cube(coll, f"BR_chair_seat_{i}", (o.x - 4.6, o.y + dy, 0.46), (0.58, 0.58, 0.10),
                 mats["chair-leather"])
        add_cube(coll, f"BR_chair_back_{i}", (o.x - 4.9, o.y + dy, 0.86), (0.10, 0.58, 0.70),
                 mats["chair-leather"])
    # coffee cup on a small side pedestal: the prop the film keeps pointing at
    add_cube(coll, "BR_pedestal", (o.x + 1.35, o.y - 0.15, 0.48), (0.42, 0.42, 0.96),
             mats["gold-wood"])
    add_cylinder(coll, "BR_coffee_cup", (o.x + 1.35, o.y - 0.15, 1.02), 0.055, 0.12,
                 mats["shirt-ivory"])
    add_cube(coll, "BR_coffee_spill", (o.x + 1.35, o.y - 0.15, 0.965), (0.24, 0.24, 0.012),
             mats["coral-accent"])
    # plant in the corner, so the near wall is not empty
    add_cylinder(coll, "BR_plant_pot", (o.x + 4.2, o.y - 3.0, 0.26), 0.24, 0.52,
                 mats["coral-accent"])
    for i, dz in enumerate((0.80, 1.05, 1.28)):
        add_sphere(coll, f"BR_plant_leaf_{i}", (o.x + 4.2, o.y - 3.0, dz), 0.34 - i * 0.05,
                   mats["plant-leaf"])
    for i, dy in enumerate((-2.2, -0.6)):
        add_cube(coll, f"BR_wall_panel_{i}", (o.x - 6.85, o.y + dy, 1.6), (0.06, 1.1, 0.9),
                 mats["teal-accent"])
    log("built SET_01_BOARDROOM: room, window band, glass table, chairs, cup, plant")


def build_set_observation(coll, mats, o):
    build_shell(coll, mats, o, "OB")
    # control desk and three glowing screens on the left wall
    add_cube(coll, "OB_desk_top", (o.x - 3.7, o.y - 0.6, 0.74), (2.6, 1.1, 0.08),
             mats["gold-wood"])
    add_cube(coll, "OB_desk_panel", (o.x - 3.7, o.y - 0.6, 0.36), (2.4, 0.9, 0.70),
             mats["wall-matte"])
    for i, dy in enumerate((-1.9, -0.6, 0.7)):
        add_cube(coll, f"OB_monitor_{i}", (o.x - 5.9, o.y + dy, 1.62), (0.10, 1.05, 0.62),
                 mats["screen-glow"])
        add_cube(coll, f"OB_monitor_arm_{i}", (o.x - 5.9, o.y + dy, 1.05), (0.07, 0.07, 0.52),
                 mats["wall-matte"])
    # equipment rack on the right, cables along the ceiling
    for i in range(3):
        add_cube(coll, f"OB_rack_{i}", (o.x + 3.6, o.y - 1.4, 0.40 + i * 0.62),
                 (1.0, 0.9, 0.58), mats["chair-leather"])
        add_cube(coll, f"OB_rack_led_{i}", (o.x + 3.05, o.y - 1.4, 0.58 + i * 0.62),
                 (0.03, 0.30, 0.04), mats["teal-accent"])
    add_cube(coll, "OB_cable_trough", (o.x, o.y - 4.6, 2.85), (12.0, 0.12, 0.10),
             mats["wall-matte"])
    add_cube(coll, "OB_oneway_band", (o.x, o.y - 4.72, 2.05), (8.6, 0.06, 0.16),
             mats["teal-accent"])
    log("built SET_02_OBSERVATION: room, desk, three screens, rack, one-way band")


def build_set_cutaway(coll, mats, o):
    build_shell(coll, mats, o, "CU")
    # five seated observers behind the subject: they watch him, so their faces
    # point at the camera and the crowd reads as a crowd
    for i, dx in enumerate((-2.4, -1.2, 0.0, 1.2, 2.4)):
        add_cube(coll, f"CU_seat_{i}", (o.x + dx, o.y - 1.9, 0.44), (0.56, 0.56, 0.10),
                 mats["chair-leather"])
        add_cube(coll, f"CU_seat_back_{i}", (o.x + dx, o.y - 2.18, 0.86),
                 (0.56, 0.10, 0.74), mats["chair-leather"])
        add_cube(coll, f"CU_torso_{i}", (o.x + dx, o.y - 1.9, 0.86), (0.36, 0.24, 0.56),
                 mats["chair-leather"])
        add_sphere(coll, f"CU_head_{i}", (o.x + dx, o.y - 1.9, 1.28), 0.105, mats["skin-warm"],
                   scale=(1.0, 0.95, 1.12))
        add_sphere(coll, f"CU_hair_{i}", (o.x + dx, o.y - 1.98, 1.33), 0.105, mats["hair-dark"],
                   scale=(1.0, 0.9, 0.8))
    add_cube(coll, "CU_low_table", (o.x + 1.9, o.y - 0.7, 0.40), (1.5, 0.9, 0.06),
             mats["gold-wood"])
    add_cylinder(coll, "CU_table_leg", (o.x + 1.9, o.y - 0.7, 0.20), 0.12, 0.40,
                 mats["gold-wood"])
    for i, dx in enumerate((-5.0, -2.5, 0.0, 2.5, 5.0)):
        add_cube(coll, f"CU_floor_strip_{i}", (o.x + dx, o.y - 1.9, 0.012),
                 (1.9, 0.10, 0.02), mats["lamp-warm"])
    log("built SET_03_CUTAWAY: room, five seated observers, low table, floor strips")


# ---------------------------------------------------------------- character

BONES = [
    # name, head, tail, parent
    ("DEF-root", (0.0, 0.0, 0.02), (0.0, 0.0, 0.22), None),
    ("DEF-hips", (0.0, 0.0, 0.95), (0.0, 0.0, 1.10), "DEF-root"),
    ("DEF-spine", (0.0, 0.0, 1.10), (0.0, 0.0, 1.45), "DEF-hips"),
    ("DEF-chest", (0.0, 0.0, 1.45), (0.0, 0.0, 1.58), "DEF-spine"),
    ("DEF-neck", (0.0, 0.0, 1.58), (0.0, 0.0, 1.66), "DEF-chest"),
    ("DEF-head", (0.0, 0.0, 1.66), (0.0, 0.0, 1.86), "DEF-neck"),
]
for _side, _sx in (("L", -1.0), ("R", 1.0)):
    BONES += [
        (f"DEF-upper_arm.{_side}", (_sx * 0.235, 0.0, 1.50), (_sx * 0.235, 0.0, 1.20), "DEF-chest"),
        (f"DEF-forearm.{_side}", (_sx * 0.235, 0.0, 1.20), (_sx * 0.235, 0.0, 0.92),
         f"DEF-upper_arm.{_side}"),
        (f"DEF-hand.{_side}", (_sx * 0.235, 0.0, 0.92), (_sx * 0.235, 0.0, 0.80),
         f"DEF-forearm.{_side}"),
        (f"DEF-thigh.{_side}", (_sx * 0.105, 0.0, 0.95), (_sx * 0.105, 0.0, 0.52), "DEF-hips"),
        (f"DEF-shin.{_side}", (_sx * 0.105, 0.0, 0.52), (_sx * 0.105, 0.0, 0.08),
         f"DEF-thigh.{_side}"),
        (f"DEF-foot.{_side}", (_sx * 0.105, 0.0, 0.08), (_sx * 0.105, 0.20, 0.04),
         f"DEF-shin.{_side}"),
    ]


def build_armature(coll, anchor):
    arm = bpy.data.armatures.new("CH_armature")
    rig = bpy.data.objects.new("CH_rig", arm)
    rig.location = anchor
    link(rig, coll)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    made = {}
    for name, head, tail, parent in BONES:
        bone = arm.edit_bones.new(name)
        bone.head = Vector(head)
        bone.tail = Vector(tail)
        bone.use_deform = True
        made[name] = bone
    for name, _h, _t, parent in BONES:
        if parent:
            made[name].parent = made[parent]
            made[name].use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)
    log(f"character rig: {len(arm.bones)} bones, anchor {tuple(round(v, 2) for v in anchor)}")
    return rig


def build_character(coll, mats, rig):
    """1.80 m body from solid parts, each part skinned 1.0 to one bone."""
    parts = []

    def part(name, kind, loc, scale, mat, bone):
        if kind == "cube":
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
        elif kind == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, radius=1.0,
                                                 location=loc)
        else:
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=1.0, depth=1.0,
                                                location=loc)
        obj = bpy.context.active_object
        obj.name = name
        if isinstance(scale, (int, float)):
            scale = (scale, scale, scale)  # a single size means a uniform ball
        obj.scale = scale
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        if kind == "sphere":
            bpy.ops.object.shade_smooth()
        apply_material(obj, mats[mat])
        group = obj.vertex_groups.new(name=bone)
        group.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
        move_to(obj, coll)
        parts.append(obj)
        return obj

    # torso and head, facing +Y
    part("CH_chest", "cube", (0, 0, 1.34), (0.36, 0.21, 0.42), "shirt-soft", "DEF-chest")
    part("CH_belly", "cube", (0, 0, 1.12), (0.31, 0.19, 0.26), "shirt-soft", "DEF-spine")
    part("CH_hips", "cube", (0, 0, 0.96), (0.34, 0.22, 0.20), "suit-charcoal", "DEF-hips")
    part("CH_shoulder_L", "sphere", (-0.20, 0, 1.47), 0.085, "shirt-soft", "DEF-chest")
    part("CH_shoulder_R", "sphere", (0.20, 0, 1.47), 0.085, "shirt-soft", "DEF-chest")
    part("CH_neck", "cylinder", (0, 0, 1.61), (0.045, 0.045, 0.09), "skin-warm", "DEF-neck")
    part("CH_head", "sphere", (0, 0, 1.72), 0.105, "skin-warm", "DEF-head")
    part("CH_face_scale", "sphere", (0, 0.012, 1.715), (0.102, 0.098, 0.118),
         "skin-warm", "DEF-head")
    part("CH_hair", "sphere", (0, -0.012, 1.765), (0.108, 0.104, 0.072),
         "hair-dark", "DEF-head")
    part("CH_nose", "cube", (0, 0.098, 1.705), (0.028, 0.045, 0.048), "skin-warm", "DEF-head")
    for i, sx in enumerate((-1, 1)):
        part(f"CH_eye_{i}", "sphere", (sx * 0.040, 0.092, 1.735), 0.017,
             "hair-dark", "DEF-head")
    for side, sx in (("L", -1.0), ("R", 1.0)):
        part(f"CH_upper_arm_{side}", "cylinder", (sx * 0.235, 0, 1.35),
             (0.058, 0.058, 0.30), "suit-charcoal", f"DEF-upper_arm.{side}")
        part(f"CH_forearm_{side}", "cylinder", (sx * 0.235, 0, 1.05),
             (0.049, 0.049, 0.28), "suit-charcoal", f"DEF-forearm.{side}")
        part(f"CH_hand_{side}", "cube", (sx * 0.235, 0, 0.87),
             (0.052, 0.040, 0.11), "skin-warm", f"DEF-hand.{side}")
        part(f"CH_thigh_{side}", "cylinder", (sx * 0.105, 0, 0.74),
             (0.082, 0.082, 0.42), "suit-charcoal", f"DEF-thigh.{side}")
        part(f"CH_shin_{side}", "cylinder", (sx * 0.105, 0, 0.30),
             (0.066, 0.066, 0.44), "suit-charcoal", f"DEF-shin.{side}")
        part(f"CH_shoe_{side}", "cube", (sx * 0.105, 0.06, 0.045),
             (0.10, 0.26, 0.09), "hair-dark", f"DEF-foot.{side}")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    body = bpy.context.active_object
    body.name = "CH_body"
    # bake the part offsets into the mesh, then sit the body on the rig origin
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    body.location = (0.0, 0.0, 0.0)

    mod = body.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    body.parent = rig
    body.matrix_parent_inverse = Matrix.Identity(4)
    body.location = (0.0, 0.0, 0.0)
    body.rotation_euler = (0.0, 0.0, 0.0)

    missing = [g.name for g in body.vertex_groups if g.name not in rig.data.bones]
    if missing:
        raise SystemExit(f"character weights point at no bone: {missing}")
    log(f"character: {len(body.data.vertices)} verts, {len(body.vertex_groups)} bone groups")
    return body


def key_pose(rig, pose_name, frame):
    bones, root_drop = POSES.get(pose_name, ({}, 0.0))
    for bone_name, angles in bones.items():
        bone = rig.pose.bones.get(bone_name)
        if bone is None:
            raise SystemExit(f"pose {pose_name} points at no bone: {bone_name}")
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((math.radians(angles[0]), math.radians(angles[1]),
                                     math.radians(angles[2])), "XYZ")
        bone.keyframe_insert("rotation_euler", frame=frame)
    root = rig.pose.bones.get("DEF-root")
    if root is not None:
        root.location = (0.0, 0.0, root_drop)
        root.keyframe_insert("location", frame=frame)


# ------------------------------------------------------------------- lights


def build_lights(coll, world, anchors):
    cfg = world["lighting"]

    def area(name, energy, size, color_hex, loc, aim):
        data = bpy.data.lights.new(name=name, type="AREA")
        data.energy = energy
        data.size = size
        data.color = hex_to_rgba(color_hex)[:3]
        obj = bpy.data.objects.new(name=name, object_data=data)
        obj.location = loc
        # aim the lamp at the person instead of guessing Euler angles
        obj.rotation_euler = (aim - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return link(obj, coll)

    for set_id, o in anchors.items():
        tag = set_id.split("_")[1]
        aim = o + Vector((0.0, 0.0, 1.15))
        area(f"L_{tag}_key", 900.0, cfg["key"]["size_m"], "#FFF5E6",
             (o.x + 3.0, o.y + 2.4, 2.9), aim)
        area(f"L_{tag}_fill", 120.0, 3.0, cfg["fill"]["color"],
             (o.x - 4.0, o.y + 1.4, 2.2), aim)
        area(f"L_{tag}_rim", 420.0, 2.0, cfg["rim"]["color"],
             (o.x - 1.2, o.y - 3.4, 2.5), aim)
    log("built one key / fill / rim language in each of the three sets")


# ------------------------------------------------------------------ cameras


def camera_transform(anchor, name):
    spec = CAMERA_RIG[name]
    loc = anchor + Vector(spec["loc"])
    aim = anchor + Vector(spec["aim"])
    rot = (aim - loc).to_track_quat("-Z", "Y").to_euler()
    return loc, rot


def build_cameras(coll, world, anchors):
    cams = {}
    for spec in world["cameras"]:
        name = spec["name"]
        data = bpy.data.cameras.new(name=name)
        data.lens = CAMERA_RIG[name]["lens"]
        data.clip_start = 0.05
        data.clip_end = 200.0
        obj = bpy.data.objects.new(name=name, object_data=data)
        loc, rot = camera_transform(anchors["SET_01_BOARDROOM"], name)
        obj.location = loc
        obj.rotation_euler = rot
        cams[name] = link(obj, coll)
    return cams


def animate_shots(shots, cams, rig, world):
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = shots[-1]["end_frame"] + 1
    scene.render.fps = world["fps"]

    for index, shot in enumerate(shots):
        set_id = shot.get("set_id")
        anchor = SET_ANCHOR[set_id]
        start, end = shot["start_frame"], shot["end_frame"]

        # the character stands in this shot's set; a set change is a hard cut
        rig.location = anchor
        rig.keyframe_insert("location", frame=start)
        rig.keyframe_insert("location", frame=end)

        # camera: always the framing built for this camera in this set, then a
        # short dolly toward the person. The aim never leaves the subject.
        cam_name = shot["start_camera"]
        cam = cams[cam_name]
        loc0, rot0 = camera_transform(anchor, cam_name)
        aim = anchor + Vector(CAMERA_RIG[cam_name]["aim"])
        step = (aim - loc0).normalized() * (0.22 if index % 2 == 0 else 0.14)
        sway = Vector((0.03 * math.cos(index * 1.1), 0.0, 0.02 * math.sin(index * 0.9)))
        locA = loc0 + sway
        locB = loc0 + step + sway
        cam.location = locA
        cam.rotation_euler = rot0
        cam.keyframe_insert("location", frame=start)
        cam.keyframe_insert("rotation_euler", frame=start)
        cam.location = locB
        cam.rotation_euler = rot0
        cam.keyframe_insert("location", frame=end)
        cam.keyframe_insert("rotation_euler", frame=end)

        # the ending camera must hold its own framing, so the next shot starts there
        end_cam = cams[shot["end_camera"]]
        if end_cam is not cam:
            eloc, erot = camera_transform(anchor, shot["end_camera"])
            end_cam.location = eloc
            end_cam.rotation_euler = erot
            end_cam.keyframe_insert("location", frame=end)
            end_cam.keyframe_insert("rotation_euler", frame=end)

        # performance
        key_pose(rig, shot["stateIn"], start)
        key_pose(rig, shot["stateOut"], end)

        marker = scene.timeline_markers.new(shot["id"], frame=start)
        marker.camera = cam

    log(f"animated {len(shots)} shots, frames 0..{shots[-1]['end_frame']}")


# ---------------------------------------------------------------- validation


def validate(shots, collections, cams):
    problems = []
    for shot in shots:
        for key in ("id", "start_frame", "end_frame", "start_camera", "stateIn", "stateOut"):
            if key not in shot:
                problems.append(f"shot missing {key}: {shot}")
        if shot.get("start_camera") not in cams:
            problems.append(f"shot {shot.get('id')} uses unknown camera {shot.get('start_camera')}")
        if shot.get("set_id") not in SET_ANCHOR:
            problems.append(f"shot {shot.get('id')} uses unknown set {shot.get('set_id')}")
        for state in (shot.get("stateIn"), shot.get("stateOut")):
            if state not in POSES:
                problems.append(f"shot {shot.get('id')} uses unknown pose {state}")
    for index in range(len(shots) - 1):
        a, b = shots[index], shots[index + 1]
        if a["end_frame"] + 1 != b["start_frame"]:
            problems.append(f"frame gap between {a['id']} and {b['id']}")
        if a["stateOut"] != b["stateIn"]:
            problems.append(f"state break {a['id']} -> {b['id']}: "
                            f"{a['stateOut']} != {b['stateIn']}")
        if a["set_id"] == b["set_id"] and a["end_camera"] != b["start_camera"]:
            problems.append(f"camera break {a['id']} -> {b['id']}: "
                            f"{a['end_camera']} != {b['start_camera']}")
    for name in COLLECTIONS:
        if name not in collections:
            problems.append(f"collection missing: {name}")
    if problems:
        for p in problems:
            log(f"FAIL {p}")
        raise SystemExit(f"world build failed: {len(problems)} continuity problems")
    log("ledger verified: contiguous frames, unbroken poses, cameras hand off inside a set")


def ground_posed_mesh(body, scene, frame):
    """Measure the *deformed* body and drop it so the soles touch Z = 0.

    Local vertices can read Z = 0 and the armature still lift the puppet, so
    the check must run on the evaluated mesh with the pose applied.
    """
    scene.frame_set(frame)
    deps = bpy.context.evaluated_depsgraph_get()
    evaluated = body.evaluated_get(deps)
    mesh = evaluated.to_mesh()
    matrix = body.matrix_world
    min_z = min((matrix @ v.co).z for v in mesh.vertices)
    evaluated.to_mesh_clear()
    if abs(min_z) > 1e-4:
        for v in body.data.vertices:
            v.co.z -= min_z
        log(f"feet grounded: posed mesh lifted {-min_z:+.3f} m, dropped it back to Z = 0")
    else:
        log("feet grounded: posed mesh already touches Z = 0")
    scene.frame_set(scene.frame_start)


def build_fx(coll, mats):
    """Two physical props that sit in the boardroom for the spill beat."""
    add_cube(coll, "FX_coffee_puddle", (-0.6, 0.5, 0.008), (0.5, 0.4, 0.016),
             mats["coral-accent"])
    add_cube(coll, "FX_clipboard", (1.35, -0.15, 1.10), (0.24, 0.02, 0.32),
             mats["shirt-ivory"])


def main():
    out_path, samples = parse_args()
    world = load_json("world.json")
    shots = load_json("shotlist.json")["shots"]

    clear_generated()
    scene = setup_scene(world, samples)
    collections = make_collections()
    mats = build_materials(world)

    build_set_boardroom(collections["SET_01_BOARDROOM"], mats, SET_ANCHOR["SET_01_BOARDROOM"])
    build_set_observation(collections["SET_02_OBSERVATION"], mats, SET_ANCHOR["SET_02_OBSERVATION"])
    build_set_cutaway(collections["SET_03_CUTAWAY"], mats, SET_ANCHOR["SET_03_CUTAWAY"])

    rig = build_armature(collections["CHARACTERS"], SET_ANCHOR["SET_01_BOARDROOM"])
    body = build_character(collections["CHARACTERS"], mats, rig)
    build_lights(collections["LIGHTS"], world, SET_ANCHOR)
    cams = build_cameras(collections["CAMERAS"], world, SET_ANCHOR)
    build_fx(collections["FX"], mats)

    animate_shots(shots, cams, rig, world)
    validate(shots, collections, cams)
    ground_posed_mesh(body, scene, shots[0]["start_frame"])

    sets_used = sorted({s["set_id"] for s in shots})
    log(f"person and set in frame for every shot; sets used: {sets_used}")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_path)
    log(f"saved {out_path} (frames 0..{shots[-1]['end_frame']}, "
        f"{scene.render.resolution_x}x{scene.render.resolution_y} @ {scene.render.fps} fps, "
        f"{scene.cycles.samples} samples)")


if __name__ == "__main__":
    main()
