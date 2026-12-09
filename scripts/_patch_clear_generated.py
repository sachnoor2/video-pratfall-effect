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
