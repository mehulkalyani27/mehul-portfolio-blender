"""Phase 4 weight pass: fewer triangles and draw calls in the storefront export.

    blender -b blend/main-scene.blend \
            --python scripts/objects/lighten_storefront.py \
            -- --out blend/main-scene.out.tmp.blend --keep keep-names.json

Already applied to `blend/main-scene.blend`; run it on a copy to reproduce or re-check.

Never writes over its input: `--out` is required. `--keep` is a JSON list of
object names the web build addresses; none of them is merged, renamed or moved.
Idempotent: re-running on its own output changes nothing further.

WHAT IT DOES, AND THE MEASUREMENT BEHIND EACH STEP
--------------------------------------------------
The glTF export runs with `export_apply=False`, so modifiers are NOT exported.
Every count below is the un-modified mesh, which is what the GLB carries — the
Bevel modifiers on the AC condensers add triangles in the viewport only.

1. Remove the empty track-light rail, its five anchors and the two `Rig_*`
   empties. The spotlights they carried are gone; the rail is a 5.8 m bar with
   nothing hanging from it.
2. Text. 35 text objects export as 71,584 triangles, almost half the scene,
   because `resolution_u` is 12 on lettering that is 0.2-0.3 mm deep and read at
   a few pixels. Shelf labels and price tags drop to 3, the vending screen
   copy, which is read close up, to 6.
3. Decimate the three hardware fixtures that dominate what is left
   (EV charger, NFC reader, solar inverter) to a fixed triangle target, so a
   re-run finds them at target and leaves them alone. Material slots are kept;
   the pass aborts if one loses every face.
4. Join static meshes that share a parent and a collection. Skipped: anything
   the web build names, anything animated, carrying custom properties or
   parenting another object, and anything with a translucent material (those
   sort per object and must stay separate). Bevel modifiers are dropped from
   the joined parts, which changes nothing in the export.
"""
import json
import re
import sys

import bpy

RAIL = re.compile(r"^(Track_Light_Rail|Track_Rail_Anchor_\d+|Rig_Storefront_TrackLights|Rig_Awning_Downlights)$")
ORPHAN_MATERIALS = re.compile(r"^Mat_TrackLight_")
PROTECTED_PREFIX = re.compile(
    r"^(Storefront_|VM_|Vending_|Scr_|ESL_|Skateboard|Hero_|SignBoard|Sign_|Brand_|Solar_Street|Inverter_|Floor_|Interior_LED|AC_Fan|Roof_Solar)|_Imported$"
)
DECIMATE_TARGET = {"Wall_EVCharger": 7000, "VM_NFC_Reader": 2900, "Back_SolarInverter": 3000}
TEXT_RESOLUTION_SCREEN = 6
TEXT_RESOLUTION_LABEL = 3


def parse_args():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" not in args:
        raise SystemExit("--out <path.blend> is required")
    keep = json.load(open(args[args.index("--keep") + 1])) if "--keep" in args else []
    return args[args.index("--out") + 1], set(keep)


def export_stats():
    triangles = draws = 0
    for obj in bpy.data.objects:
        if obj.type not in ("MESH", "FONT"):
            continue
        mesh = obj.to_mesh()
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        draws += len({p.material_index for p in mesh.polygons})
        obj.to_mesh_clear()
    return {"objects": len(bpy.data.objects), "triangles": triangles, "draws": draws}


def triangles_by_slot(obj):
    mesh = obj.to_mesh()
    mesh.calc_loop_triangles()
    counts = {}
    for tri in mesh.loop_triangles:
        counts[tri.material_index] = counts.get(tri.material_index, 0) + 1
    obj.to_mesh_clear()
    return counts


def remove_rail():
    targets = [o for o in bpy.data.objects if RAIL.match(o.name)]
    for obj in targets:
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0:
            bpy.data.meshes.remove(data)
    for material in list(bpy.data.materials):
        if ORPHAN_MATERIALS.match(material.name) and material.users == 0:
            bpy.data.materials.remove(material)
    return len(targets)


def lower_text_resolution():
    changed = 0
    for obj in bpy.data.objects:
        if obj.type != "FONT":
            continue
        target = TEXT_RESOLUTION_SCREEN if obj.name.startswith("Scr_") else TEXT_RESOLUTION_LABEL
        if obj.data.resolution_u > target:
            obj.data.resolution_u = target
            changed += 1
    return changed


def decimate(obj, target):
    before = triangles_by_slot(obj)
    total = sum(before.values())
    if total <= target * 1.05:
        return total, total
    ratio = target / total
    modifier = obj.modifiers.new("P4_Decimate", "DECIMATE")
    modifier.ratio = ratio
    modifier.use_collapse_triangulate = True
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    baked = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph)
    obj.modifiers.remove(modifier)
    old = obj.data
    name = old.name
    old.name = name + ".p4old"
    obj.data = baked
    baked.name = name
    if old.users == 0:
        bpy.data.meshes.remove(old)
    after = triangles_by_slot(obj)
    lost = [slot for slot in before if after.get(slot, 0) == 0]
    if lost:
        raise SystemExit(f"{obj.name}: decimation emptied material slots {lost}")
    return sum(before.values()), sum(after.values())


def clear_material(material):
    if material is None:
        return False
    if getattr(material, "surface_render_method", "DITHERED") == "BLENDED":
        return False
    principled = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if material.node_tree else None
    if principled is None:
        return True
    alpha = principled.inputs.get("Alpha")
    transmission = principled.inputs.get("Transmission Weight")
    if alpha is not None and (alpha.is_linked or alpha.default_value < 1.0):
        return False
    if transmission is not None and (transmission.is_linked or transmission.default_value > 0.0):
        return False
    return True


def mergeable(obj, keep):
    if obj.type != "MESH" or obj.children or obj.keys() and any(not k.startswith("_") for k in obj.keys()):
        return False
    if obj.name in keep or PROTECTED_PREFIX.search(obj.name) or obj.hide_viewport or obj.hide_render:
        return False
    if obj.animation_data and (obj.animation_data.action or obj.animation_data.nla_tracks):
        return False
    if obj.parent and obj.parent.type != "EMPTY":
        return False
    if obj.data.shape_keys or not obj.users_collection:
        return False
    materials = [slot.material for slot in obj.material_slots]
    return bool(materials) and all(clear_material(m) for m in materials)


def merge_static(keep):
    groups = {}
    for obj in bpy.data.objects:
        if mergeable(obj, keep):
            key = (obj.parent.name if obj.parent else None, obj.users_collection[0].name)
            groups.setdefault(key, []).append(obj)
    merged = []
    for (parent, collection), members in sorted(groups.items(), key=lambda kv: str(kv[0])):
        if len(members) < 2:
            continue
        members.sort(key=lambda o: o.name)
        for obj in members:
            obj.modifiers.clear()
        lead = members[0]
        with bpy.context.temp_override(active_object=lead, object=lead, selected_objects=members, selected_editable_objects=members):
            bpy.ops.object.join()
        lead.name = f"Merged_{collection}_{parent or 'Root'}"
        lead.data.name = lead.name
        merged.append((lead.name, len(members)))
    return merged


out, keep = parse_args()
before = export_stats()
removed = remove_rail()
text = lower_text_resolution()
decimated = {name: decimate(bpy.data.objects[name], target) for name, target in DECIMATE_TARGET.items() if name in bpy.data.objects}
merged = merge_static(keep)
after = export_stats()

print("REMOVED_RAIL_OBJECTS", removed)
print("TEXT_OBJECTS_LOWERED", text)
print("DECIMATED", decimated)
print("MERGED", merged)
print("STATS before", before)
print("STATS after ", after)

bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
print("SAVED", out)
