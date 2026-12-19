"""Removes the storefront spotlight fixtures and every Blender light object.

    blender -b blend/main-scene.blend \
            --python scripts/lighting/remove_storefront_spotlights.py \
            -- --out blend/main-scene.out.tmp.blend

Already applied to `blend/main-scene.blend`; run it on a copy to reproduce or re-check.

Lighting is built at runtime by the web project, so the 20 lights and the
Track_Spotlight_* / *_Mount / Awning_Downlight_* meshes only add geometry and
draw calls. Never writes over its input: `--out` is required. Idempotent.
"""
import re
import sys

import bpy

FIXTURE = re.compile(r"^(Track_Spotlight_\d+(_Mount)?|Awning_Downlight_\d+)$")


def parse_out():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" not in args:
        raise SystemExit("--out <path.blend> is required")
    return args[args.index("--out") + 1]


def fingerprint():
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    return {
        "objects": len(bpy.data.objects),
        "meshes": len(meshes),
        "lights": len([o for o in bpy.data.objects if o.type == "LIGHT"]),
        "triangles": sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons),
    }


out = parse_out()
before = fingerprint()

targets = [o for o in bpy.data.objects if o.type == "LIGHT" or (o.type == "MESH" and FIXTURE.match(o.name))]
names = {o.name for o in targets}
orphan_children = [c.name for o in targets for c in o.children if c.name not in names]
print("REMOVING", len(targets), sorted(names))
print("CHILDREN_LEFT_BEHIND", orphan_children)

datablocks = {(o.type, o.data.name) for o in targets if o.data}
for obj in targets:
    bpy.data.objects.remove(obj, do_unlink=True)
for kind, name in datablocks:
    collection = bpy.data.lights if kind == "LIGHT" else bpy.data.meshes
    data = collection.get(name)
    if data is not None and data.users == 0:
        collection.remove(data)

lens = bpy.data.materials.get("Mat_TrackLight_Lens")
print("LENS_MATERIAL_USERS", lens.users if lens else "absent")
print("FINGERPRINT before", before)
print("FINGERPRINT after ", fingerprint())

bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
print("SAVED", out)
