"""Closes the window rack's corner joints and removes the rear mid-span uprights.

    blender -b blend/main-scene.blend \
            --python scripts/objects/fix_rack_joints.py \
            -- --out blend/main-scene.out.tmp.blend [--dry]

Already applied to `blend/main-scene.blend`; run it on a copy to reproduce or re-check.

Run after `refine_window_rack.py`, on a copy that sits in `blend/`. Never writes over its
input: `--out` is required. Prints a joint report for the state it was given (BEFORE) and the
state it produces (AFTER), in millimetres.

MEASURED, NOT ASSUMED
---------------------
Before this pass, with the slab ends at x -2900 / 450 / 2200 / 2950, y -1790..-1490 and the
floor (Diorama_Base, ray-cast) at z 800.0:
  * every post was centred on its slab end, so it stood 17.5 mm proud of the slab in x, and
    every cleat (30 mm wide, centred) stood 15 mm proud; depth was already flush,
  * post tops ended exactly on the top slab's underside (z 3300) and post bottoms exactly on the
    floor (z 800): zero overlap, so the 3 mm chamfers on both sides opened a 6 mm V-groove,
  * the chamfered cleat top and end edges opened the same groove against the slab and posts,
  * the under-shelf LED strips stopped 2.5 mm short of each post's inner face,
  * two slim rear uprights stood between the products at x -1770 / -470.

What it builds, replacing the old posts and cleats inside Merged_Mehul_Diorama_Root so no node
is added or renamed and no draw call is added:
  * four front and four rear corner posts, 35 mm square, outer faces flush with the slab end and
    with the slab front / rear edges, running from FLOOR_EMBED below the floor to TOP_EMBED into
    the top slab; only the vertical edges are chamfered, the embedded ends are left square,
  * a cleat under the bottom and middle slab at each column, as wide as the post so every face
    stays coplanar with it, seated into the slab underside and into both posts; only its two
    free bottom edges are chamfered,
  * the LED strips trimmed to the posts' inner faces, with LED_EMBED of overlap so no seam shows.
Slab objects and the slab pieces of the merged mesh are not touched, so every slab bounding box
is unchanged. Every face is set flat so the exporter splits normals and the chamfers stay crisp.

Idempotent: posts and cleats are found by size and rebuilt from the measured slab edges, and the
LED strips are set to absolute positions.
"""
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

SHELF, LED = "Mat_Storefront_Shelf", "Mat_UnderShelf_LED"
MERGED, LED_OBJECT, BASE = "Merged_Mehul_Diorama_Root", "Slab_Left_Bottom_LED", "Diorama_Base"
RUN_SLABS = {"left": "Slab_Left_Middle", "right": "Slab_Right_Middle"}
TIER_SLABS = ("Slab_Left_Bottom", "Slab_Left_Middle")

CHAMFER = 0.003
POST = 0.035
CLEAT_HEIGHT = 0.014
FLOOR_EMBED = 0.002
TOP_EMBED = 0.004
CLEAT_EMBED = 0.002
SLAB_EMBED = 0.004
LED_EMBED = 0.001
EPS = 1e-9


def parse_args():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" not in args:
        raise SystemExit("--out <path.blend> is required")
    return args[args.index("--out") + 1], "--dry" in args


def world_bbox(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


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
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


def floor_height(xy):
    base = bpy.data.objects[BASE]
    inverse = base.matrix_world.inverted()
    origin = inverse @ Vector((xy[0], xy[1], 1.0))
    direction = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    hit, location, _normal, _index = base.ray_cast(origin, direction)
    if not hit:
        raise SystemExit(f"no floor under {xy}")
    return (base.matrix_world @ location).z


def classify(group, shelf, led):
    lo, hi = extent(group)
    size = hi - lo
    material = group[0].material_index
    if material == led:
        return "led"
    if material != shelf:
        return None
    if size.z > 2.0 and abs(size.x - POST) < 0.002 and abs(size.y - POST) < 0.002:
        return "post"
    if 0.012 <= size.z <= 0.020 and 0.028 <= size.x <= 0.037 and 0.2 <= size.y <= 0.32:
        return "cleat"
    if abs(size.z - 0.025) < 0.001 and size.x > 0.5:
        return "slab"
    return None


def slot(obj, name):
    return [m.name if m else None for m in obj.data.materials].index(name)


def add_box(bm, lo, hi, material, free_edges):
    centre, size = (lo + hi) / 2, hi - lo
    cube = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(centre) @ Matrix.Diagonal(Vector((*size, 1.0))))
    edges = {e for v in cube["verts"] for e in v.link_edges}
    for face in {f for v in cube["verts"] for f in v.link_faces}:
        face.material_index = material
    picked = [e for e in edges if free_edges(e.verts[0].co, e.verts[1].co, lo, hi)]
    if picked:
        bmesh.ops.bevel(bm, geom=picked, offset=CHAMFER, offset_type="OFFSET", segments=1, profile=0.5,
                        affect="EDGES", clamp_overlap=True, loop_slide=True)


def vertical(a, b, _lo, _hi):
    return abs(a.x - b.x) < EPS and abs(a.y - b.y) < EPS


def bottom_long(a, b, lo, _hi):
    return abs(a.x - b.x) < EPS and abs(a.z - b.z) < EPS and abs(a.z - lo.z) < EPS


def layout():
    runs = {}
    for key, name in RUN_SLABS.items():
        lo, hi = world_bbox(bpy.data.objects[name])
        runs[key] = (lo, hi)
    columns = []
    for lo, hi in runs.values():
        columns += [(lo.x, 1.0), (hi.x, -1.0)]
    front, rear = runs["left"][0].y, runs["left"][1].y
    tiers = sorted(world_bbox(bpy.data.objects[n])[0].z for n in TIER_SLABS)
    return runs, columns, front, rear, tiers


def column_range(edge, direction):
    inner = edge + direction * POST
    return min(edge, inner), max(edge, inner)


def report(label, bm, obj, runs, columns, front, rear, tiers, top_under, floor):
    shelf, led = slot(obj, SHELF), slot(obj, LED)
    print(f"REPORT {label}")
    mid = 0
    for group in islands(list(bm.faces)):
        kind = classify(group, shelf, led)
        lo, hi = extent(group)
        centre = (lo.x + hi.x) / 2
        edge, direction = min(columns, key=lambda c: abs(c[0] - centre))
        if kind == "post":
            if abs(centre - (edge + direction * POST / 2)) > 0.02 and abs(centre - edge) > 0.02:
                mid += 1
                print("  post  MID-SPAN x %.1f..%.1f" % (lo.x * 1000, hi.x * 1000))
                continue
            proud = (edge - lo.x if direction > 0 else hi.x - edge) * 1000
            depth = (lo.y - front if lo.y - front < rear - hi.y else rear - hi.y) * 1000
            print("  post  x %8.1f..%8.1f  proud of slab end %+6.1f  y flush off %+5.1f  top into slab %+5.1f  bottom into floor %+5.1f"
                  % (lo.x * 1000, hi.x * 1000, proud, depth, (hi.z - top_under) * 1000, (floor - lo.z) * 1000))
        elif kind == "cleat":
            proud = (edge - lo.x if direction > 0 else hi.x - edge) * 1000
            tier = min(tiers, key=lambda t: abs(t - hi.z))
            print("  cleat x %8.1f..%8.1f  proud of slab end %+6.1f  y %.1f..%.1f  z %.1f..%.1f  into slab %+5.1f"
                  % (lo.x * 1000, hi.x * 1000, proud, lo.y * 1000, hi.y * 1000, lo.z * 1000, hi.z * 1000, (hi.z - tier) * 1000))
        elif kind == "led":
            run = runs["left"] if centre < (runs["left"][1].x + runs["right"][0].x) / 2 else runs["right"]
            start_gap = (lo.x - (run[0].x + POST)) * 1000
            end_gap = ((run[1].x - POST) - hi.x) * 1000
            print("  led   x %8.1f..%8.1f  z %.1f..%.1f  gap to post faces: start %+5.1f  end %+5.1f"
                  % (lo.x * 1000, hi.x * 1000, lo.z * 1000, hi.z * 1000, start_gap, end_gap))
    print(f"  mid-span posts: {mid}")


def trim_led(bm, led, runs):
    split = (runs["left"][1].x + runs["right"][0].x) / 2
    for group in islands(list(bm.faces)):
        if group[0].material_index != led:
            continue
        lo, hi = extent(group)
        centre = (lo.x + hi.x) / 2
        run = runs["left"] if centre < split else runs["right"]
        start, end = run[0].x + POST - LED_EMBED, run[1].x - POST + LED_EMBED
        for v in {v for f in group for v in f.verts}:
            v.co.x = start if v.co.x < centre else end


def main():
    out, dry = parse_args()
    runs, columns, front, rear, tiers = layout()
    merged = bpy.data.objects[MERGED]
    bm = bmesh.new()
    bm.from_mesh(merged.data)
    bm.transform(merged.matrix_world)
    shelf, led = slot(merged, SHELF), slot(merged, LED)
    groups = islands(list(bm.faces))
    slabs = [g for g in groups if classify(g, shelf, led) == "slab"]
    top_under = max(extent(g)[0].z for g in slabs)
    floor = floor_height((columns[0][0], front))
    args = (runs, columns, front, rear, tiers, top_under, floor)
    print("SLAB EDGES x", [round(c[0] * 1000, 1) for c in columns], "y", round(front * 1000, 1), round(rear * 1000, 1),
          "tiers", [round(t * 1000, 1) for t in tiers], "top underside", round(top_under * 1000, 1), "floor", round(floor * 1000, 1))
    report("BEFORE", bm, merged, *args)

    stale = [f for g in groups if classify(g, shelf, led) in ("post", "cleat") for f in g]
    bmesh.ops.delete(bm, geom=stale, context="FACES")

    z0, z1 = floor - FLOOR_EMBED, top_under + TOP_EMBED
    for edge, direction in columns:
        x0, x1 = column_range(edge, direction)
        for y0, y1 in ((front, front + POST), (rear - POST, rear)):
            add_box(bm, Vector((x0, y0, z0)), Vector((x1, y1, z1)), shelf, vertical)
        for tier in tiers:
            add_box(bm, Vector((x0, front + POST - CLEAT_EMBED, tier - CLEAT_HEIGHT)),
                    Vector((x1, rear - POST + CLEAT_EMBED, tier + SLAB_EMBED)), shelf, bottom_long)
    trim_led(bm, led, runs)
    for face in bm.faces:
        face.smooth = False
    report("AFTER", bm, merged, *args)
    print("TRIS merged", sum(len(f.verts) - 2 for f in bm.faces))
    if not dry:
        bm.transform(merged.matrix_world.inverted())
        bm.to_mesh(merged.data)
        merged.data.update()
    bm.free()

    led_obj = bpy.data.objects[LED_OBJECT]
    bm = bmesh.new()
    bm.from_mesh(led_obj.data)
    bm.transform(led_obj.matrix_world)
    trim_led(bm, slot(led_obj, LED), runs)
    lo, hi = extent(list(bm.faces))
    print("LED OBJECT", LED_OBJECT, "x %.1f..%.1f" % (lo.x * 1000, hi.x * 1000))
    if not dry:
        bm.transform(led_obj.matrix_world.inverted())
        bm.to_mesh(led_obj.data)
        led_obj.data.update()
        bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
        print("SAVED", out)
    bm.free()


main()
