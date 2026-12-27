"""Exports all of blend/storefront.blend as one raw GLB, for the website's `scripts/build-storefront.mjs`.

    blender --background blend/storefront.blend --python scripts/export_storefront.py [-- --out exports/storefront.glb]

The master is never saved. Lights are exported only so that every `Lamp_*` keeps its direction; the website's
build removes the light itself. Tap boxes are hidden in the master, so they are shown here to be included.
"""

import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def out_path() -> str:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" in args:
        return os.path.abspath(args[args.index("--out") + 1])
    return os.path.join(ROOT, "exports", "storefront.glb")


def main() -> None:
    if not bpy.app.background:
        raise SystemExit("Run this with --background: it changes what is visible.")
    layers = bpy.context.view_layer.layer_collection.children
    if "Storefront" not in layers:
        raise SystemExit("There is no Storefront collection. Is this blend/storefront.blend?")
    layers["Stage"].exclude = True
    taps = layers["Storefront"].children["Interaction_Targets"]
    taps.hide_viewport = taps.collection.hide_viewport = False
    for box in taps.collection.objects:
        box.hide_viewport = False
        box.hide_set(False)

    out = out_path()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out,
        export_format="GLB",
        use_visible=True,
        export_extras=True,
        export_lights=True,
        export_cameras=False,
        export_animations=False,
        export_yup=True,
    )
    print(f"[export-storefront] {out} ({os.path.getsize(out) / 1e6:.1f} MB)")


main()
