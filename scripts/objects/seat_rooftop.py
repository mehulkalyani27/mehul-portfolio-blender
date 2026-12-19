"""Seats the rooftop solar array and satellite dish onto the roof slab.

    blender -b blend/main-scene.blend \
            --python scripts/objects/seat_rooftop.py \
            -- --out blend/main-scene.out.tmp.blend [--dry]

Already applied to `blend/main-scene.blend`; run it on a copy to reproduce or re-check.

Run on a copy that sits in `blend/`. Never writes over its input: `--out` is required.

MEASURED, NOT ASSUMED
---------------------
The roof slab is flat: a ray cast down onto Shop_Structure returns z 5.2275 under every part of
both assemblies. The solar array's four panel frames all bottom out at z 5.2900 (62.5 mm clear)
and its two long Mat_PV_Rail rails at 5.3000 (72.5 mm), so the feet are level with each other and
the gap is a real vertical one, not a tilt or a dark pad. The dish's base pad bottoms out at
5.3000 (72.5 mm). Nothing in the web code moves either node.

Each assembly is dropped as one rigid body, so tilt, strut seating, UVs and every node name are
untouched, until its lowest vertex sits EMBED below the roof surface; that buries the edge and
removes the grazing-angle slit. The rails sit 10 mm higher than the frames' low edge, so their
bottom vertices are then extended down to the same depth, leaving no foot floating. Only the two
5.35 m long rails count as feet: Mat_PV_Rail also covers small plates and the larger struts, which
stand on the rails and are left alone. The rail
tops, and with them the clamps and struts seated on them, do not move relative to the array.

Idempotent: the drop is computed from the assembly's current lowest vertex, so a re-run finds it
already at depth and moves nothing.
"""
import sys

import bmesh
import bpy
from mathutils import Vector

ROOF = "Shop_Structure"
ASSEMBLIES = ("Roof_SolarArray", "Rooftop_Dish")
RAIL, RAIL_MIN_LENGTH = "Mat_PV_Rail", 1.0
EMBED = 0.002


def parse_args():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" not in args:
        raise SystemExit("--out <path.blend> is required")
    return args[args.index("--out") + 1], "--dry" in args


def islands(faces):
    remaining, groups = set(faces), []
    while remaining:
        stack, group = [remaining.pop()], []
        while stack:
            face = stack.pop()
            group.append(face)
            for edge in face.edges:
                for other in edge.link_faces:
                    if other in remaining:
                        remaining.discard(other)
                        stack.append(other)
        groups.append(group)
    return groups


def roof_height(xy):
    roof = bpy.data.objects[ROOF]
    origin = roof.matrix_world.inverted() @ Vector((xy[0], xy[1], 20.0))
    direction = (roof.matrix_world.inverted().to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    hit, location, _normal, _index = roof.ray_cast(origin, direction)
    if not hit:
        raise SystemExit(f"no roof under {xy}")
    return (roof.matrix_world @ location).z


def seat(name, dry):
    obj = bpy.data.objects[name]
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(obj.matrix_world)
    mats = [m.name if m else None for m in me.materials]

    low = min(bm.verts, key=lambda v: v.co.z)
    roof = roof_height((low.co.x, low.co.y))
    target = roof - EMBED
    before_gap = (low.co.z - roof) * 1000
    drop = target - low.co.z
    if abs(drop) > 1e-9:
        bmesh.ops.translate(bm, verts=list(bm.verts), vec=Vector((0.0, 0.0, drop)))

    extended = 0
    for group in islands(list(bm.faces)):
        if mats[group[0].material_index] != RAIL or len(group) != 6:
            continue
        verts = {v for f in group for v in f.verts}
        if max(v.co.x for v in verts) - min(v.co.x for v in verts) < RAIL_MIN_LENGTH:
            continue
        bottom = min(v.co.z for v in verts)
        if bottom > target + 1e-6:
            for v in verts:
                if abs(v.co.z - bottom) < 1e-6:
                    v.co.z = target
            extended += 1

    low_after = min(v.co.z for v in bm.verts)
    report = {"roof_z": round(roof, 4), "gap_before_mm": round(before_gap, 1), "dropped_mm": round(drop * 1000, 1),
              "rails_extended": extended, "lowest_after_mm_vs_roof": round((low_after - roof) * 1000, 2)}
    if not dry:
        bm.transform(obj.matrix_world.inverted())
        bm.to_mesh(me)
        me.update()
    bm.free()
    return report


out, dry = parse_args()
for name in ASSEMBLIES:
    print("RESULT", name, seat(name, dry))
if not dry:
    bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
    print("SAVED", out)
