"""Builds the solar panels: seated glass, real frame, rails, clamps, full-panel PBR.

    blender -b blend/main-scene.blend \
            --python scripts/objects/fix_solar_panels.py \
            -- --out blend/main-scene.out.tmp.blend [--dry]

Already applied to `blend/main-scene.blend`; run it on a copy to reproduce or re-check.

Never writes over its input: `--out` is required, so run it on a copy that sits
in `blend/` (image paths are `//`-relative and must resolve the same for both).
Run `scripts/materials/build_pv_cell_texture.py` first. Idempotent.

MEASURED, NOT ASSUMED
---------------------
Each rooftop panel is a 1.05 x 1.70 m glass slab (20 mm) in a 60 mm C-profile
frame whose front lip sits 15 mm BELOW the glass face, so the glass stood proud
of its own bezel. The glass is moved back until the lip is 3 mm proud of it. A
`Mat_Handle_Metal` strut per panel then ended in front of the glass and showed
through it; strut tops are re-seated 6 mm behind the new glass face.

The array is one mesh sharing `Mat_Aluminum` and `Mat_Handle_Metal` with other
fixtures (street-light poles, AC fan housings), so those two are not recoloured;
the panel frames and the rail hardware get their own materials instead. The two
street-light panels sit on a flat 6-face backing plate with no lip, so they get
the frame material but no recess.

Panels are mounted individually, 0.25 m apart, so there is no shared mid-clamp
position; each panel gets a clamp on both long lips at each rail instead.
"""
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_point_quad_2d

PV = "Mat_PV_Cell"
FRAME_SOURCES = ("Mat_Aluminum", "Mat_PV_Frame")
RAIL_SOURCES = ("Mat_Handle_Metal", "Mat_PV_Rail")
FRAME = ("Mat_PV_Frame", "#181B20", 0.78, 0.36)
RAIL = ("Mat_PV_Rail", "#30353D", 0.80, 0.45)
RECESS = 0.003
LIP_WIDTH = 0.012
FRAME_MARGIN = 0.002
FRAME_DEPTH = 0.036
CLEARANCE = 0.006
FOOTPRINT_INSET = 0.97
CLAMP_TAG = "p4_clamp"
CLAMP_SIZE = (0.030, 0.040, 0.005)
BOLT_RADIUS, BOLT_HEIGHT = 0.007, 0.006
SIDE_UV = (0.3726, 0.7376, 0.3786, 0.7436)
STREET_CROP = (0.1883, 0.5047, 0.6559, 0.9765)
FLIPS = [(False, False), (True, False), (False, True), (True, True)]
TEXTURES = {
    "base": ("Tex_PVPanel_BaseColor.png", "sRGB"),
    "orm": ("Tex_PVPanel_ORM.png", "Non-Color"),
    "normal": ("Tex_PVPanel_Normal.png", "Non-Color"),
}
TARGETS = {
    "Roof_SolarArray": {"crop": (0.0, 0.0, 1.0, 1.0), "flip": True, "hardware": True},
    "Solar_Street_Light_Left": {"crop": STREET_CROP, "flip": False, "hardware": False},
    "Solar_Street_Light_Right": {"crop": STREET_CROP, "flip": False, "hardware": False},
}


def parse_args():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" not in args:
        raise SystemExit("--out <path.blend> is required")
    return args[args.index("--out") + 1], "--dry" in args


def linear(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels] + [1.0]


def ensure_material(spec):
    name, colour, metallic, roughness = spec
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    principled = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    principled.inputs["Base Color"].default_value = linear(colour)
    principled.inputs["Metallic"].default_value = metallic
    principled.inputs["Roughness"].default_value = roughness
    return material


def slot_of(obj, material):
    if material.name not in [m.name for m in obj.data.materials if m]:
        obj.data.materials.append(material)
    return [m.name if m else None for m in obj.data.materials].index(material.name)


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


def centre_of(faces):
    verts = {v for f in faces for v in f.verts}
    return sum((v.co for v in verts), Vector()) / len(verts)


class Axes:
    """A panel's own axes: u across the short edge, w along the long one, n out of the glass."""

    def __init__(self, front):
        self.normal = front.normal.normalized()
        first = front.verts[1].co - front.verts[0].co
        second = front.verts[2].co - front.verts[1].co
        self.u = (first if first.length <= second.length else second).normalized()
        self.w = self.normal.cross(self.u)
        self.origin = front.verts[0].co.copy()
        coords = [self.local(v.co) for v in front.verts]
        self.umin, self.umax = min(c[0] for c in coords), max(c[0] for c in coords)
        self.wmin, self.wmax = min(c[1] for c in coords), max(c[1] for c in coords)

    def local(self, point):
        d = point - self.origin
        return d.dot(self.u), d.dot(self.w), d.dot(self.normal)

    def world(self, u, w, n):
        return self.origin + self.u * u + self.w * w + self.normal * n


def panels_of(bm, obj):
    slot = next(i for i, s in enumerate(obj.material_slots) if s.material and s.material.name == PV)
    found = []
    for group in islands([f for f in bm.faces if f.material_index == slot]):
        big = sorted(group, key=lambda f: f.calc_area())[-2:]
        front = max(big, key=lambda f: f.normal.z)
        back = next(f for f in big if f is not front)
        found.append({"faces": group, "front": front, "back": back, "centre": centre_of(group)})
    return sorted(found, key=lambda p: p["centre"].x)


def faces_with(bm, obj, names):
    return [f for f in bm.faces
            if obj.material_slots[f.material_index].material
            and obj.material_slots[f.material_index].material.name in names]


def lip_depth(axes, frame_faces):
    return max(axes.local(v.co)[2] for f in frame_faces for v in f.verts)


def seat_glass(bm, panel, axes, frame_faces):
    shift = lip_depth(axes, frame_faces) - RECESS
    if abs(shift) > 1e-4:
        for vert in {v for f in panel["faces"] for v in f.verts}:
            vert.co += axes.normal * shift
        bm.normal_update()


def open_frame(bm, axes, frame_faces, frame_slot):
    """The source frame is a closed slab, wider and thicker than a real module, that buries the
    glass once it is recessed. Fit it to the glass, thin it, and cut a window leaving a lip."""
    lip = lip_depth(axes, frame_faces)
    glass_area = (axes.umax - axes.umin) * (axes.wmax - axes.wmin)

    def plates():
        return [f for f in bm.faces if f.is_valid and f in frame_set and f.normal.dot(axes.normal) > 0.99
                and f.calc_area() > 0.5 * glass_area]

    frame_set = set(frame_faces)
    if not plates():
        return [f for f in frame_faces if f.is_valid]
    local = {v: axes.local(v.co) for f in frame_faces for v in f.verts}
    u0, u1 = min(c[0] for c in local.values()), max(c[0] for c in local.values())
    w0, w1 = min(c[1] for c in local.values()), max(c[1] for c in local.values())
    d0 = min(c[2] for c in local.values())
    lo_u, hi_u = axes.umin - FRAME_MARGIN, axes.umax + FRAME_MARGIN
    lo_w, hi_w = axes.wmin - FRAME_MARGIN, axes.wmax + FRAME_MARGIN
    squash = min(1.0, FRAME_DEPTH / (lip - d0))
    for vert, (u, w, d) in local.items():
        vert.co = axes.world(lo_u + (u - u0) / (u1 - u0) * (hi_u - lo_u),
                             lo_w + (w - w0) / (w1 - w0) * (hi_w - lo_w),
                             lip + (d - lip) * squash)
    bm.normal_update()
    ring = bmesh.ops.inset_region(bm, faces=plates(), thickness=LIP_WIDTH, depth=0.0, use_even_offset=True)["faces"]
    frame_set.update(ring)
    bmesh.ops.delete(bm, geom=plates(), context="FACES_ONLY")
    for face in ring:
        face.material_index = frame_slot
    return [f for f in frame_set if f.is_valid]


def map_uv(panel, axes, uv_layer, crop, flips):
    u0, v0, u1, v1 = crop
    flip_u, flip_v = flips
    side_u0, side_v0, side_u1, side_v1 = SIDE_UV
    for face in panel["faces"]:
        if face is panel["front"] or face is panel["back"]:
            for loop in face.loops:
                u, w, _ = axes.local(loop.vert.co)
                s = (u - axes.umin) / (axes.umax - axes.umin)
                t = (w - axes.wmin) / (axes.wmax - axes.wmin)
                s, t = (1 - s if flip_u else s), (1 - t if flip_v else t)
                loop[uv_layer].uv = (u0 + (u1 - u0) * s, v0 + (v1 - v0) * t)
        else:
            corners = [(side_u0, side_v0), (side_u1, side_v0), (side_u1, side_v1), (side_u0, side_v1)]
            for loop, uv in zip(face.loops, corners):
                loop[uv_layer].uv = uv


def seat_struts(axes, strut_verts, pv_vertices):
    cu, cw = (axes.umin + axes.umax) / 2, (axes.wmin + axes.wmax) / 2
    corners = [(axes.umin, axes.wmin), (axes.umax, axes.wmin), (axes.umax, axes.wmax), (axes.umin, axes.wmax)]
    quad = [Vector((cu + (u - cu) * FOOTPRINT_INSET, cw + (w - cw) * FOOTPRINT_INSET)) for u, w in corners]
    moved = 0
    for vert in strut_verts:
        if vert in pv_vertices:
            continue
        u, w, depth = axes.local(vert.co)
        if depth <= -CLEARANCE + 1e-5 or depth > 0.5:
            continue
        if intersect_point_quad_2d(Vector((u, w)), *quad):
            vert.co = vert.co - axes.normal * (depth + CLEARANCE)
            moved += 1
    return moved


def rail_heights(bm, obj):
    heights = []
    for group in islands(faces_with(bm, obj, RAIL_SOURCES)):
        verts = [v.co for f in group for v in f.verts]
        if max(v.x for v in verts) - min(v.x for v in verts) > 3.0:
            heights.append((min(v.y for v in verts) + max(v.y for v in verts)) / 2)
    return sorted(heights)


def add_clamps(bm, axes, lip, rails, rail_slot, tag):
    basis = Matrix(((axes.u.x, axes.w.x, axes.normal.x), (axes.u.y, axes.w.y, axes.normal.y),
                    (axes.u.z, axes.w.z, axes.normal.z))).to_4x4()
    sides = (axes.umin + 0.004, axes.umax - 0.004)
    made = 0
    for rail_y in rails:
        for u in sides:
            w = (rail_y - axes.world(u, 0.0, lip).y) / axes.w.y
            if not (axes.wmin + 0.05 < w < axes.wmax - 0.05):
                continue
            plate = basis @ Matrix.Diagonal(Vector((*CLAMP_SIZE, 1.0)))
            plate.translation = axes.world(u, w, lip + CLAMP_SIZE[2] / 2)
            head = basis.copy()
            head.translation = axes.world(u, w, lip + CLAMP_SIZE[2] + BOLT_HEIGHT / 2)
            cube = bmesh.ops.create_cube(bm, size=1.0, matrix=plate)
            cone = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=BOLT_RADIUS,
                                         radius2=BOLT_RADIUS, depth=BOLT_HEIGHT, matrix=head)
            for verts in (cube["verts"], cone["verts"]):
                for face in {f for v in verts for f in v.link_faces}:
                    face.material_index = rail_slot
                    face[tag] = 1
            made += 1
    return made


def process(obj, options, dry):
    frame_slot = slot_of(obj, ensure_material(FRAME))
    rail_slot = slot_of(obj, ensure_material(RAIL)) if options["hardware"] else None
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    uv_layer = bm.loops.layers.uv.active
    tag = bm.faces.layers.int.get(CLAMP_TAG) or bm.faces.layers.int.new(CLAMP_TAG)
    stale = [f for f in bm.faces if f[tag]]
    if stale:
        bmesh.ops.delete(bm, geom=stale, context="FACES")

    report = {"panels": 0, "recess_mm": [], "struts_moved": 0, "clamps": 0, "frames_split": 0}
    rails = rail_heights(bm, obj) if options["hardware"] else []
    panels = panels_of(bm, obj)
    frame_groups = islands(faces_with(bm, obj, FRAME_SOURCES))
    for index, panel in enumerate(panels):
        axes = Axes(panel["front"])
        mine = min(frame_groups, key=lambda g: (centre_of(g) - panel["centre"]).length)
        frame_groups.remove(mine)
        profiled = len(mine) > 6
        if profiled:
            seat_glass(bm, panel, axes, mine)
            axes = Axes(panel["front"])
            mine = open_frame(bm, axes, mine, frame_slot)
            report["recess_mm"].append(round(lip_depth(axes, mine) * 1000, 2))
        flips = FLIPS[index % 4] if options["flip"] else (False, False)
        map_uv(panel, axes, uv_layer, options["crop"], flips)
        for face in mine:
            face.material_index = frame_slot
        report["frames_split"] += 1
        report["panels"] += 1
        if options["hardware"]:
            pv_vertices = {v for f in panel["faces"] for v in f.verts}
            strut_faces = [f for f in faces_with(bm, obj, RAIL_SOURCES) if not f[tag]]
            struts = {v for g in islands(strut_faces) if len(g) == 6 for f in g for v in f.verts}
            report["struts_moved"] += seat_struts(axes, struts, pv_vertices)
            if profiled:
                report["clamps"] += add_clamps(bm, axes, lip_depth(axes, mine), rails, rail_slot, tag)
    if options["hardware"]:
        for face in faces_with(bm, obj, RAIL_SOURCES):
            face.material_index = rail_slot
    if not dry:
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return report


def role_nodes(material):
    principled = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    base = principled.inputs["Base Color"].links[0].from_node
    normal_map = principled.inputs["Normal"].links[0].from_node
    normal = normal_map.inputs["Color"].links[0].from_node
    orm = None
    if principled.inputs["Roughness"].is_linked:
        orm = principled.inputs["Roughness"].links[0].from_node.inputs["Color"].links[0].from_node
    return principled, base, normal, orm


def load_image(name, filename, colorspace, out_dir, textures):
    previous = bpy.data.images.get(name)
    if previous is not None:
        previous.name = name + ".previous"
    image = bpy.data.images.load(os.path.join(textures, filename), check_existing=False)
    image.name = name
    image.colorspace_settings.name = colorspace
    image.filepath = bpy.path.relpath(image.filepath, start=out_dir)
    image.pack()
    return image


def build_material(out):
    material = bpy.data.materials[PV]
    out_dir = os.path.dirname(os.path.abspath(out))
    textures = os.path.join(os.path.dirname(out_dir), "assets", "textures")
    tree = material.node_tree
    principled, base, normal, orm = role_nodes(material)
    if orm is None:
        orm = tree.nodes.new("ShaderNodeTexImage")
        orm.location = (base.location.x, base.location.y - 320)
        sep = tree.nodes.new("ShaderNodeSeparateColor")
        sep.location = (base.location.x + 300, base.location.y - 320)
        tree.links.new(orm.outputs["Color"], sep.inputs["Color"])
        tree.links.new(sep.outputs["Green"], principled.inputs["Roughness"])
        tree.links.new(sep.outputs["Blue"], principled.inputs["Metallic"])
        uv_node = next((n for n in tree.nodes if n.type == "UVMAP"), None)
        if uv_node:
            tree.links.new(uv_node.outputs["UV"], orm.inputs["Vector"])
    replaced = {node.image.name for node in (base, orm, normal) if node.image}
    for role, node in (("base", base), ("orm", orm), ("normal", normal)):
        filename, colorspace = TEXTURES[role]
        node.image = load_image(filename[:-4], filename, colorspace, out_dir, textures)
        node.extension = "EXTEND"
    for name in replaced | {name + ".previous" for name in replaced}:
        image = bpy.data.images.get(name)
        if image is not None and image.users == 0:
            bpy.data.images.remove(image)
    principled.inputs["Coat Weight"].default_value = 1.0
    principled.inputs["Coat Roughness"].default_value = 0.05


out, dry = parse_args()
for name, options in TARGETS.items():
    print("RESULT", name, process(bpy.data.objects[name], options, dry))
if not dry:
    build_material(out)
    bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
    print("SAVED", out)
