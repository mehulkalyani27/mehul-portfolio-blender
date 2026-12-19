"""Refines the window display rack: chamfered edges, rear uprights, lit top slabs.

    blender -b blend/main-scene.blend \
            --python scripts/objects/refine_window_rack.py \
            -- --out blend/main-scene.out.tmp.blend [--dry]

Already applied to `blend/main-scene.blend`; run it on a copy to reproduce or re-check.

Run after `fix_street_lights.py`, on a copy that sits in `blend/`. Never writes over its
input: `--out` is required.

MEASURED, NOT ASSUMED
---------------------
The rack is three slab levels per run (tops at z 1.425, 2.375, 3.325) held by four 35 mm
posts at the FRONT corners (x -2.90, 0.45, 2.20, 2.95) and 30 x 260 x 14 mm cleats under the
slab ends that stop 40 mm short of the 0.30 m deep slab's rear edge. Nothing holds the rear
or the 3.35 m span. Slab_Left_Bottom, Slab_Left_Middle and Slab_Right_Middle are their own
nodes; every other piece of the rack (posts, cleats, the other three slabs and three of the
four under-shelf strips) is one mesh, Merged_Mehul_Diorama_Root.

What it does, all inside those existing nodes so no node is added or renamed and no draw call
is added (the merged mesh already carries both materials):
  * extends the cleats to the slab's rear edge,
  * chamfers slabs, posts and cleats by CHAMFER and sets every rack face flat, so the glTF
    exporter splits normals and the chamfers read as crisp facets rather than a gradient,
  * adds rear corner uprights matching the front posts, floor to top slab, leaving the front
    open; fix_rack_joints.py then reseats every post and cleat flush and must run after this,
  * adds an under-shelf strip below each top slab, on the same Mat_UnderShelf_LED the other
    strips use, so the runtime's existing emissive grouping lights them with the rest.
Chamfering insets only the edges, so every bounding box is unchanged. The merged mesh sits at
an offset origin, so it is edited in world space and converted back on write.

Idempotent: what it adds carries the `p4_rack` face tag and is deleted and rebuilt on a
re-run; the chamfer and the cleat extension are applied once, guarded by a flag on the mesh.
"""
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

SHELF, LED = "Mat_Storefront_Shelf", "Mat_UnderShelf_LED"
MERGED = "Merged_Mehul_Diorama_Root"
SLABS = ("Slab_Left_Bottom", "Slab_Left_Middle", "Slab_Right_Middle")
TAG, FLAG = "p4_rack", "p4_rack_chamfered"

CHAMFER = 0.003
POST = 0.035
REAR = (-1.525, -1.49)
FLOOR_Z, TOP_Z = 0.80, 3.30
MID_X = ()
LED_RUNS = ((-2.880, 0.430), (2.220, 2.930))
LED_Y, LED_Z = (-1.510, -1.500), (3.296, 3.300)
CLEAT_SIZE = (0.03, 0.26, 0.014)
POST_SIZE = (0.035, 0.035, 2.5)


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


def extent(group):
    pts = [v.co for f in group for v in f.verts]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def slot(obj, name):
    return [m.name if m else None for m in obj.data.materials].index(name)


def near(size, target, tol=0.004):
    return all(abs(a - b) <= tol for a, b in zip(size, target))


def chamfer(bm, faces):
    edges = list({e for f in faces for e in f.edges})
    bmesh.ops.bevel(bm, geom=edges, offset=CHAMFER, offset_type="OFFSET", segments=1, profile=0.5,
                    affect="EDGES", clamp_overlap=True, loop_slide=True)


def add_box(bm, lo, hi, material, tag):
    centre, size = (lo + hi) / 2, hi - lo
    matrix = Matrix.Translation(centre) @ Matrix.Diagonal(Vector((*size, 1.0)))
    cube = bmesh.ops.create_cube(bm, size=1.0, matrix=matrix)
    faces = {f for v in cube["verts"] for f in v.link_faces}
    for face in faces:
        face.material_index = material
        face[tag] = 1
    return faces


def finish(bm, tag):
    for group in islands(list(bm.faces)):
        if any(f[tag] for f in group):
            for f in group:
                f[tag] = 1
    for face in bm.faces:
        face.smooth = False


def do_slab(obj, dry):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    before = len(bm.faces)
    lo0, hi0 = extent(list(bm.faces))
    if not me.get(FLAG):
        chamfer(bm, list(bm.faces))
        me[FLAG] = 1
    for face in bm.faces:
        face.smooth = False
    lo1, hi1 = extent(list(bm.faces))
    same = (lo0 - lo1).length < 1e-6 and (hi0 - hi1).length < 1e-6
    tris = sum(len(f.verts) - 2 for f in bm.faces)
    if not dry:
        bm.to_mesh(me)
        me.update()
    bm.free()
    return {"faces_before": before, "tris": tris, "bbox_unchanged": same}


def do_merged(obj, dry):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(obj.matrix_world)
    tag = bm.faces.layers.int.get(TAG) or bm.faces.layers.int.new(TAG)
    shelf, led = slot(obj, SHELF), slot(obj, LED)
    stale = [f for f in bm.faces if f[tag]]
    if stale:
        bmesh.ops.delete(bm, geom=stale, context="FACES")
    lo0, hi0 = extent(list(bm.faces))
    tris0 = sum(len(f.verts) - 2 for f in bm.faces)

    groups = [g for g in islands(list(bm.faces)) if g[0].material_index == shelf]
    cleats = [g for g in groups if near(extent(g)[1] - extent(g)[0], CLEAT_SIZE)]
    posts = [g for g in groups if near(extent(g)[1] - extent(g)[0], POST_SIZE)]
    if len(posts) != 4:
        raise SystemExit(f"expected 4 front posts, found {len(posts)}")
    post_x = sorted((extent(g)[0].x + extent(g)[1].x) / 2 for g in posts)
    extended = 0
    if not me.get(FLAG):
        for group in cleats:
            lo, hi = extent(group)
            for v in {v for f in group for v in f.verts}:
                if abs(v.co.y - hi.y) < 1e-6:
                    v.co.y = REAR[1]
            extended += 1
        chamfer(bm, [f for g in groups for f in g])
        me[FLAG] = 1

    uprights = set()
    for x in (*post_x, *MID_X):
        uprights |= add_box(bm, Vector((x - POST / 2, REAR[0], FLOOR_Z)), Vector((x + POST / 2, REAR[1], TOP_Z)), shelf, tag)
    posts_added = len(post_x) + len(MID_X)
    chamfer(bm, list(uprights))
    for x0, x1 in LED_RUNS:
        add_box(bm, Vector((x0, LED_Y[0], LED_Z[0])), Vector((x1, LED_Y[1], LED_Z[1])), led, tag)
    finish(bm, tag)
    lo1, hi1 = extent(list(bm.faces))
    same = (lo0 - lo1).length < 1e-6 and (hi0 - hi1).length < 1e-6
    tris1 = sum(len(f.verts) - 2 for f in bm.faces)
    if not dry:
        bm.transform(obj.matrix_world.inverted())
        bm.to_mesh(me)
        me.update()
    bm.free()
    return {"tris_before": tris0, "tris_after": tris1, "cleats_extended": extended,
            "uprights_added": posts_added, "led_strips_added": len(LED_RUNS), "bbox_unchanged": same,
            "front_post_x": [round(x, 4) for x in post_x]}


out, dry = parse_args()
for name in SLABS:
    print("RESULT", name, do_slab(bpy.data.objects[name], dry))
print("RESULT", MERGED, do_merged(bpy.data.objects[MERGED], dry))
if not dry:
    bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
    print("SAVED", out)
