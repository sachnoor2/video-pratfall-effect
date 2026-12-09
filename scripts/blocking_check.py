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
