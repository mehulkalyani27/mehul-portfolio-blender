"""Rebuilds the two street-light arms as mirrored, inline cantilevers and squares up the panels.

    blender -b blend/main-scene.blend \
            --python scripts/objects/fix_street_lights.py \
            -- --out blend/main-scene.out.tmp.blend [--dry]

Already applied to `blend/main-scene.blend`; run it on a copy to reproduce or re-check.

Run after `fix_solar_panels.py`, on a copy that sits in `blend/`. Never writes over its
input: `--out` is required. Idempotent: everything it adds carries the `p4_street` face
tag and is rebuilt from the pole position, so a re-run replaces it and moves nothing else.

MEASURED, NOT ASSUMED
---------------------
Each light is one mesh at an identity transform: a 0.055 m pole to z 3.86, a 0.02 m cap
to 4.04 under a 20 degree tilted panel, and an arm built from two 0.025 m cylinders, one
rising 67 degrees to z 4.06 and one dropping 15 degrees, ending in a flat 0.36 x 0.19 x
0.06 m head at z 3.85 with a 0.30 x 0.15 m lens. Both arms already run inward and
forward, so neither points "outward" to the edge; they are 15 degrees apart rather than
mirrored (left -40, right -125 from +X, where the Floor_Text_Name lies at about -95).
The panel's nearest edge sits 0.24 m inboard of the head in plan, so the head cannot
reach it at any height; only the first 0.3 m of the arm passes under the panel, where
its underside is at z 4.07 or more.

The old arm and head are replaced by a collar on the pole, one arm sweeping up at
ARM_ELEVATION and a head that continues the arm's own axis (a slip-fitter, no elbow), so the
head pitch is the arm elevation by construction.

Symmetry is measured about the facade centreline: Facade_Storefront, Facade_Glass,
Awning_Front, Marquee_Frame and Forecourt_Barrier_Wall all centre on x = 0.000, and the two
poles already stand at x = -/+4.300, y = -4.200 with identical 0.16 m bases, so no pole moves.
The arms run along +X (left) and -X (right): the right assembly is the left one turned 180
degrees about Z, which is a pure rotation (no negative scale), so winding and normals stay.
A turn cannot mirror a panel, so the glass tilt is set explicitly: the left panel faces
-130 degrees from +X (front and outward) and the right one was facing +145 (back, toward the
shop). The three islands above each pole (cap, frame, cell slab) are rotated about the pole
axis until the right panel faces the mirror heading, -50. A rigid turn leaves UVs untouched.
"""
import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

LAMPS = {"Solar_Street_Light_Left": (0.0, -130.0), "Solar_Street_Light_Right": (180.0, -50.0)}
TRIM, LED = "Mat_Trim", "Mat_StreetLight_LED"
PANEL_MATERIALS = ("Mat_PV_Cell", "Mat_PV_Frame")
TAG = "p4_street"

COLLAR_Z, COLLAR_RADIUS, COLLAR_HEIGHT = 3.78, 0.075, 0.07
ARM_ELEVATION = 35.0
ARM_RADIUS = 0.025
ARM_START, ARM_END = 0.03, 0.62
HEAD_SIZE, HEAD_EMBED = (0.36, 0.19, 0.06), 0.022
LENS_SIZE, LENS_PROUD = (0.30, 0.15, 0.012), 0.0
MIN_CLEARANCE = 0.02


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
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


def slot(obj, name):
    return [m.name if m else None for m in obj.data.materials].index(name)


def pole_of(bm, obj, tag):
    trim = slot(obj, TRIM)
    for group in islands([f for f in bm.faces if f.material_index == trim and not f[tag]]):
        if len(group) == 18:
            lo, hi = extent(group)
            return Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, 0.0)), hi.z
    raise SystemExit("no pole island (18 faces) found")


def old_assembly(bm, obj, tag):
    trim, led = slot(obj, TRIM), slot(obj, LED)
    doomed = []
    for group in islands([f for f in bm.faces if not f[tag]]):
        material = group[0].material_index
        lo, hi = extent(group)
        if material == led:
            doomed += group
        elif material == trim and len(group) == 6:
            doomed += group
        elif material == trim and len(group) == 34 and (hi.x - lo.x > 0.08 or hi.y - lo.y > 0.08):
            doomed += group
    return doomed


def basis(azimuth):
    a = math.radians(azimuth)
    out = Vector((math.cos(a), math.sin(a), 0.0))
    across = Vector((-math.sin(a), math.cos(a), 0.0))
    return out, across


def frame(columns, centre):
    matrix = Matrix(((columns[0].x, columns[1].x, columns[2].x, centre.x),
                     (columns[0].y, columns[1].y, columns[2].y, centre.y),
                     (columns[0].z, columns[1].z, columns[2].z, centre.z),
                     (0, 0, 0, 1)))
    return matrix


def add_box(bm, centre, columns, size, material, tag):
    scale = Matrix.Diagonal(Vector((*size, 1.0)))
    cube = bmesh.ops.create_cube(bm, size=1.0, matrix=frame(columns, centre) @ scale)
    return mark(cube["verts"], material, tag)


def add_cylinder(bm, start, end, radius, segments, material, tag):
    axis = end - start
    rotation = axis.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    matrix = Matrix.Translation((start + end) / 2) @ rotation
    cone = bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius,
                                 depth=axis.length, matrix=matrix)
    return mark(cone["verts"], material, tag)


def mark(verts, material, tag):
    faces = {f for v in verts for f in v.link_faces}
    for face in faces:
        face.material_index = material
        face[tag] = 1
    return faces


def panel_heading(bm, obj):
    bm.normal_update()
    cell = slot(obj, "Mat_PV_Cell")
    top = max((f for f in bm.faces if f.material_index == cell and f.normal.z > 0), key=lambda f: f.calc_area())
    return math.degrees(math.atan2(top.normal.y, top.normal.x))


def align_panel(bm, obj, pole, pole_top, heading, tag):
    delta = (heading - panel_heading(bm, obj) + 180.0) % 360.0 - 180.0
    if abs(delta) < 0.01:
        return 0.0
    above = [g for g in islands([f for f in bm.faces if not f[tag]]) if extent(g)[0].z >= pole_top - 1e-4]
    verts = list({v for g in above for f in g for v in f.verts})
    bmesh.ops.rotate(bm, verts=verts, cent=pole, matrix=Matrix.Rotation(math.radians(delta), 3, "Z"))
    return round(delta, 2)


def build(bm, obj, pole, azimuth, tag):
    trim, led = slot(obj, TRIM), slot(obj, LED)
    out, across = basis(azimuth)
    up = Vector((0.0, 0.0, 1.0))
    slope = math.tan(math.radians(ARM_ELEVATION))
    on_arm = lambda reach: Vector((pole.x, pole.y, COLLAR_Z)) + out * reach + up * (reach * slope)

    made = set()
    made |= add_cylinder(bm, Vector((pole.x, pole.y, COLLAR_Z - COLLAR_HEIGHT / 2)),
                         Vector((pole.x, pole.y, COLLAR_Z + COLLAR_HEIGHT / 2)), COLLAR_RADIUS, 16, trim, tag)
    made |= add_cylinder(bm, on_arm(ARM_START), on_arm(ARM_END), ARM_RADIUS, 16, trim, tag)

    along = (out * math.cos(math.radians(ARM_ELEVATION)) + up * math.sin(math.radians(ARM_ELEVATION))).normalized()
    head_columns = [along, across, along.cross(across)]
    head = on_arm(ARM_END) + along * (HEAD_SIZE[0] / 2 - HEAD_EMBED)
    made |= add_box(bm, head, head_columns, HEAD_SIZE, trim, tag)
    lens = head - head_columns[2] * (HEAD_SIZE[2] / 2 + LENS_SIZE[2] / 2 - LENS_PROUD)
    made |= add_box(bm, lens, head_columns, LENS_SIZE, led, tag)
    return made


def clearance(bm, obj, made):
    panel_slots = [slot(obj, name) for name in PANEL_MATERIALS]
    panel = [f for f in bm.faces if f.material_index in panel_slots]
    scratch = bmesh.new()
    mapping = {}
    for face in panel:
        verts = [mapping.setdefault(v, scratch.verts.new(v.co)) for v in face.verts]
        try:
            scratch.faces.new(verts)
        except ValueError:
            pass
    tree = BVHTree.FromBMesh(scratch)
    nearest = min(tree.find_nearest(v.co)[3] for f in made for v in f.verts)
    scratch.free()
    return nearest


def process(obj, azimuth, heading, dry):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    tag = bm.faces.layers.int.get(TAG) or bm.faces.layers.int.new(TAG)
    stale = [f for f in bm.faces if f[tag]]
    if stale:
        bmesh.ops.delete(bm, geom=stale, context="FACES")
    pole, pole_top = pole_of(bm, obj, tag)
    old = old_assembly(bm, obj, tag)
    if old:
        bmesh.ops.delete(bm, geom=old, context="FACES")
    turned = align_panel(bm, obj, pole, pole_top, heading, tag)
    made = build(bm, obj, pole, azimuth, tag)
    report = {"pole": tuple(round(c, 4) for c in pole[:2]), "pole_top": round(pole_top, 3), "azimuth": azimuth,
              "arm_elevation": ARM_ELEVATION, "head_pitch": ARM_ELEVATION, "panel_turned_deg": turned,
              "panel_heading": round(panel_heading(bm, obj), 2),
              "removed_faces": len(old), "added_faces": len(made), "min_panel_clearance_m": round(clearance(bm, obj, made), 3)}
    if report["min_panel_clearance_m"] < MIN_CLEARANCE:
        raise SystemExit(f"{obj.name}: new arm is {report['min_panel_clearance_m']} m from the panel")
    lens = [f for f in made if f.material_index == slot(obj, LED)]
    lo, hi = extent(lens)
    report["lens_underside_z"] = round(lo.z, 3)
    report["lens_centre_xy"] = (round((lo.x + hi.x) / 2, 3), round((lo.y + hi.y) / 2, 3))
    bm.normal_update()
    if not dry:
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return report


out, dry = parse_args()
for name, (azimuth, heading) in LAMPS.items():
    print("RESULT", name, process(bpy.data.objects[name], azimuth, heading, dry))
if not dry:
    bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
    print("SAVED", out)
