"""Rebuilds the inside of the vending machine so that it can really dispense.

    blender -b blend/main-scene.blend \
            --python scripts/objects/rebuild_vending_interior.py \
            -- --out blend/main-scene.out.tmp.blend

Run on a copy that sits in `blend/`. Never writes over its input: `--out` is required.

WHY
---
The six bays were closed pockets that reached the glass, so nothing could fall. This makes room
for a shaft behind the glass and a pick-up slot under the window. The measurements come from
section 1 of `plans/007-drone-entry-numbers.md` in the web project, where the drop was simulated
against them. Boxes are written in the web project's axes, web (x, y, z) -> blender (x, -z, y),
so they can be compared with that list line by line.

What it does:
  * moves the bay fittings, small boxes and shelf labels 0.25 m back; the small boxes also rise
    63 mm, onto the new trays,
  * removes the solid body, its base plate, the six risers and two loose pieces in bay 06,
  * rebuilds the body as a hollow shell with trays and a slot, inside `Vending_TechLocker` itself,
    so its name and custom properties stay and no draw call is added per box,
  * turns the locker glass into one pane,
  * adds VM_Slot_Door, VM_Slot_Light and VM_Spiral_01..06 as their own objects, because the web
    runtime moves them. Each spiral's origin lies on its own axis and rotation 0 is its resting
    position; one sale is one full turn about X in the negative direction.

The outside, frame, keypad, reader, screen and every existing name except `Riser_Bay*` stay.

Idempotent: moves and removals are applied once, guarded by a flag on the locker's mesh. Whatever
is added carries the `vend_dispense` face tag or a VM_Slot_/VM_Spiral_ name and is rebuilt.
"""
import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

LOCKER, GLASS = "Vending_TechLocker", "Vending_TechLocker_Glass"
TAG, FLAG = "vend_dispense", "vend_dispense_moved"
BACK, RISE, CHAMFER = 0.25, 0.063, 0.006

BLACK, CYAN = "Mat_Vending_ObsidianBlack", "Mat_NeonCyan"
TRAY, INSIDE, WIRE = "Mat_Bay_Tray", "Mat_Slot_Inside", "Mat_Spiral_Wire"
SLOT_LED, SMOKED = "Mat_Slot_LED", "Mat_Slot_Smoked"

# name: base colour (linear), metallic, roughness, emission strength, alpha
NEW_MATERIALS = {
    TRAY: ((0.130, 0.130, 0.145), 0.35, 0.42, 0.0, 1.0),
    INSIDE: ((0.075, 0.077, 0.088), 0.0, 0.5, 0.0, 1.0),
    WIRE: ((0.620, 0.630, 0.660), 0.85, 0.38, 0.0, 1.0),
    SLOT_LED: ((0.800, 0.900, 1.000), 0.0, 0.3, 1.0, 1.0),
    SMOKED: ((0.020, 0.024, 0.032), 0.0, 0.2, 0.0, 0.34),
}

# Web axes: low corner, high corner, material. The first three lose their outer upright edges to
# the same chamfer the old body had.
SHELL = [
    ((3.500, 0.800, 0.611), (4.150, 2.738, 0.625), BLACK),     # street-side wall
    ((3.500, 2.738, -0.625), (4.150, 2.950, 0.625), BLACK),    # top
    ((3.500, 0.800, -0.625), (4.150, 2.738, -0.273), BLACK),   # keypad column
    ((3.500, 0.800, -0.273), (3.512, 2.738, 0.611), BLACK),    # back wall, past the shop wall at 3.508
    ((3.500, 0.800, -0.273), (4.150, 0.884, 0.611), BLACK),    # base under the slot
    ((3.500, 0.884, -0.273), (3.795, 1.159, 0.611), BLACK),    # block behind the slot
    ((3.795, 0.884, -0.273), (4.150, 1.159, -0.260), BLACK),   # strip to the keypad column
    ((4.138, 1.090, -0.260), (4.150, 1.167, 0.611), BLACK),    # bar above the slot
    ((4.138, 0.884, -0.260), (4.150, 1.090, -0.237), BLACK),   # post, keypad side
    ((4.138, 0.884, 0.587), (4.150, 1.090, 0.611), BLACK),     # post, street side
    ((3.540, 2.202, -0.260), (3.900, 2.229, 0.611), BLACK),    # fillers under the shelves
    ((3.540, 1.668, -0.260), (3.900, 1.695, 0.611), BLACK),
    ((3.540, 1.120, -0.260), (3.900, 1.162, 0.611), BLACK),
    ((3.795, 0.884, -0.260), (4.138, 0.8855, 0.611), INSIDE),  # slot floor
    ((3.795, 0.884, -0.260), (3.800, 1.160, 0.611), INSIDE),   # slot back
    ((3.800, 0.884, -0.260), (4.138, 1.120, -0.256), INSIDE),  # slot sides
    ((3.800, 0.884, 0.607), (4.138, 1.120, 0.611), INSIDE),
    ((4.150, 1.0910, -0.2400), (4.1535, 1.0955, 0.5900), CYAN),  # outline
    ((4.150, 0.8795, -0.2400), (4.1535, 0.8840, 0.5900), CYAN),
    ((4.150, 0.8795, -0.2435), (4.1535, 1.0955, -0.2400), CYAN),
    ((4.150, 0.8795, 0.5900), (4.1535, 1.0955, 0.5935), CYAN),
]
OUTER = 3
for shelf in (2.237, 1.703, 1.170):
    for z0, z1 in ((0.20, 0.60), (-0.25, 0.15)):
        SHELL.append(((3.540, shelf + 0.0005, z0), (3.893, shelf + 0.063, z1), TRAY))
        SHELL.append(((3.885, shelf + 0.059, z0), (3.8945, shelf + 0.0665, z1), WIRE))

PANE = ((4.161, 1.167, -0.257), (4.171, 2.733, 0.607))
DOOR = [((4.139, 0.887, -0.235), (4.145, 1.092, 0.585), SMOKED),
        ((4.1385, 0.886, -0.235), (4.1475, 0.8945, 0.585), WIRE)]
LIGHT = [((4.108, 1.093, -0.220), (4.134, 1.0985, 0.570), SLOT_LED)]

# radius, advance per turn, rear end x, axis y, axis z, resting angle at the rear end
# (degrees from up towards the street)
FRONT, WIRE_R = 3.892, 0.0042
SPIRALS = {
    "01": (0.150, 0.150, 3.600, 2.4566, 0.40, 161.8),
    "02": (0.078, 0.130, 3.625, 2.3846, -0.05, 119.3),
    "03": (0.095, 0.130, 3.600, 1.8676, 0.40, 79.1),
    "04": (0.100, 0.187, 3.620, 1.8726, -0.05, 28.5),
    "05": (0.085, 0.130, 3.635, 1.3246, 0.40, 109.0),
    "06": (0.095, 0.222, 3.665, 1.3346, -0.05, 166.7),
}


def web(p):
    return Vector((p[0], -p[2], p[1]))


def parse_out():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" not in args:
        raise SystemExit("--out <path.blend> is required")
    return args[args.index("--out") + 1]


def material(name):
    colour, metallic, roughness, glow, alpha = NEW_MATERIALS[name]
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*colour, 1.0)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Alpha"].default_value = alpha
    if glow:
        shader.inputs["Emission Color"].default_value = (0.70, 0.85, 1.0, 1.0)
        shader.inputs["Emission Strength"].default_value = glow
    if alpha < 1.0:
        mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = True
    return mat


def slot(mesh, name):
    names = [m.name if m else None for m in mesh.materials]
    if name not in names:
        mesh.materials.append(bpy.data.materials.get(name) or material(name))
        return len(mesh.materials) - 1
    return names.index(name)


def islands(bm):
    remaining, groups = set(bm.faces), []
    while remaining:
        stack, group = [remaining.pop()], []
        while stack:
            face = stack.pop()
            group.append(face)
            for vert in face.verts:
                for other in vert.link_faces:
                    if other in remaining:
                        remaining.discard(other)
                        stack.append(other)
        groups.append(group)
    return groups


def extent(group):
    """Low and high corner in web axes."""
    pts = [v.co for f in group for v in f.verts]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return (lo[0], lo[2], -hi[1]), (hi[0], hi[2], -lo[1])


def triangles(faces):
    return sum(len(f.verts) - 2 for f in faces)


def in_window(lo, hi):
    return (lo[0] > 3.74 and hi[0] < 4.178 and lo[1] > 1.118 and hi[1] < 2.76
            and lo[2] > -0.275 and hi[2] < 0.625)


def goes(group, lo, hi):
    solid_body = triangles(group) == 780 and hi[1] - lo[1] > 2.1
    base_plate = lo[0] < 3.52 and hi[0] > 4.13 and hi[1] < 0.9
    loose = lo[0] > 3.82 and hi[0] < 3.876 and lo[1] > 1.22 and hi[1] < 1.294
    return solid_body or base_plate or loose


def add_box(bm, low, high, index, chamfer=False):
    a, b = web(low), web(high)
    lo = Vector(map(min, a, b))
    hi = Vector(map(max, a, b))
    matrix = Matrix.Translation((lo + hi) / 2) @ Matrix.Diagonal(Vector((*(hi - lo), 1.0)))
    cube = bmesh.ops.create_cube(bm, size=1.0, matrix=matrix)
    faces = {f for v in cube["verts"] for f in v.link_faces}
    if chamfer:
        edges = [e for e in {e for f in faces for e in f.edges}
                 if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-4
                 and abs(abs(e.verts[0].co.y) - 0.625) < 1e-5]
        done = bmesh.ops.bevel(bm, geom=edges, offset=CHAMFER, offset_type="OFFSET", segments=1,
                               profile=0.5, affect="EDGES", clamp_overlap=True)
        faces = {f for f in faces if f.is_valid} | set(done["faces"])
        faces |= {n for f in list(faces) for e in f.edges for n in e.link_faces}
    for face in faces:
        face.material_index = index
        face.smooth = False
    return faces


def rebuild_locker(locker):
    mesh = locker.data
    first = not mesh.get(FLAG)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.transform(locker.matrix_world)
    tag = bm.faces.layers.int.get(TAG) or bm.faces.layers.int.new(TAG)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[tag]], context="FACES")

    moved = removed = 0
    if first:
        for group in islands(bm):
            lo, hi = extent(group)
            if goes(group, lo, hi):
                bmesh.ops.delete(bm, geom=group, context="FACES")
                removed += 1
            elif in_window(lo, hi):
                for vert in {v for f in group for v in f.verts}:
                    vert.co.x -= BACK
                moved += 1
        if (moved, removed) != (60, 4):
            raise SystemExit(f"expected 60 fittings to move and 4 to go, found {moved} and {removed}")
        mesh[FLAG] = 1

    for i, (low, high, name) in enumerate(SHELL):
        for face in add_box(bm, low, high, slot(mesh, name), chamfer=i < OUTER):
            face[tag] = 1
    bm.transform(locker.matrix_world.inverted())
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    print("RESULT locker: fittings moved", moved, "pieces removed", removed, "boxes added", len(SHELL))
    return first


def move_stock(locker):
    count = 0
    for obj in locker.children:
        if obj.name.startswith(("Box_Bay", "Label_Bay", "ESL_Bay_")):
            obj.location.x -= BACK
            if not obj.name.startswith("ESL_"):
                obj.location.z += RISE
            count += 1
    risers = [o for o in locker.children if o.name.startswith("Riser_Bay")]
    for obj in risers:
        mesh = obj.data
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(mesh)
    print("RESULT stock: parts moved", count, "risers removed", len(risers))


def rebuild_pane(glass):
    bm = bmesh.new()
    add_box(bm, *PANE, 0)
    bm.transform(glass.matrix_world.inverted())
    bm.to_mesh(glass.data)
    bm.free()
    glass.data.update()


def fresh(name, locker, origin):
    old = bpy.data.objects.get(name)
    if old:
        mesh = old.data
        bpy.data.objects.remove(old)
        bpy.data.meshes.remove(mesh)
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    locker.users_collection[0].objects.link(obj)
    obj.parent = locker
    obj.matrix_parent_inverse = locker.matrix_world.inverted()
    obj.location = origin
    return obj


def add_part(name, locker, boxes):
    lows, highs = [b[0] for b in boxes], [b[1] for b in boxes]
    origin = web([(min(p[i] for p in lows) + max(p[i] for p in highs)) / 2 for i in range(3)])
    obj = fresh(name, locker, origin)
    bm = bmesh.new()
    for low, high, mat in boxes:
        add_box(bm, low, high, slot(obj.data, mat))
    bm.transform(Matrix.Translation(-origin))
    bm.to_mesh(obj.data)
    bm.free()


def add_spiral(number, locker):
    radius, pitch, rear, y, z, rest = SPIRALS[number]
    origin = web((FRONT, y, z))
    obj = fresh(f"VM_Spiral_{number}", locker, origin)
    index = slot(obj.data, WIRE)
    turns = (FRONT - rear) / pitch
    rings, sides = round(turns * 64), 8
    bm = bmesh.new()
    loops = []
    for i in range(rings + 1):
        run = turns * 2 * math.pi * i / rings
        a = run + math.radians(rest)
        out = Vector((0, -math.sin(a), math.cos(a)))
        along = Vector((pitch / (2 * math.pi), -radius * math.cos(a), -radius * math.sin(a))).normalized()
        side = along.cross(out)
        centre = Vector((rear - FRONT + run / (2 * math.pi) * pitch, 0, 0)) + out * radius
        loops.append([bm.verts.new(centre + WIRE_R * (math.cos(t) * out + math.sin(t) * side))
                      for t in (2 * math.pi * k / sides for k in range(sides))])
    for a, b in zip(loops, loops[1:]):
        for k in range(sides):
            face = bm.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]))
            face.smooth = True
    bm.faces.new(loops[0])
    bm.faces.new(loops[-1])
    for face in bm.faces:
        face.material_index = index
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()


out = parse_out()
locker = bpy.data.objects[LOCKER]
for name in NEW_MATERIALS:
    material(name)
if rebuild_locker(locker):
    move_stock(locker)
rebuild_pane(bpy.data.objects[GLASS])
add_part("VM_Slot_Door", locker, DOOR)
add_part("VM_Slot_Light", locker, LIGHT)
for number in SPIRALS:
    add_spiral(number, locker)
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
print("SAVED", out)
