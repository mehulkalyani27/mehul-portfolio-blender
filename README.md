# mehul-portfolio-blender

The 3D source of the **Mehul Kalyani portfolio**: the shop that visitors walk around at `/3d-experience`.

| Repository | Owns |
|---|---|
| **this one** | Shapes, materials, textures, product placement, lamp positions, part names, licences of the models |
| [`mehul-portfolio-frontend`](https://github.com/mehulkalyani27/mehul-portfolio-frontend) | Everything that happens at runtime: camera, light levels, screens, interactions, and the optimised model it serves |

They meet in two places: the exported GLB, and `assets/models.json`. Neither repository imports code from the other. Clone them **side by side in one folder**, because the website's build looks for `../mehul-portfolio-blender`.

## Getting started

```bash
git lfs install        # once per computer
git clone https://github.com/mehulkalyani27/mehul-portfolio-blender.git
cd mehul-portfolio-blender && git lfs pull
```

Open `blend/storefront.blend` in **Blender 5.2 or newer**. Textures are packed inside it, so nothing else is needed.

## Layout

| Path | Contents |
|---|---|
| `blend/storefront.blend` | **The master.** The only file to edit |
| `blend/main-scene.blend` | The scene of the previous website. Kept, not used |
| `assets/models/<slug>.glb` | Downloaded models, untouched |
| `assets/models.json` | One entry per model: credit, licence, moving parts, limits for the website |
| `assets/textures/` | Source pictures of the master, `products/` for those of downloaded models |
| `assets/renders/kiosk/` | Pictures of the products for the vending machine's screen |
| `scripts/` | Check and export |
| `exports/` | Build output, not in git |
| `previous-revision/` | The models the previous website served |
| `docs/` | [Scene conventions](docs/scene-conventions.md) · [Assets: adding, exporting, licences](docs/assets.md) |

## From Blender to the website

```bash
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender

# here: check the materials, then export
$BLENDER --background blend/storefront.blend --python scripts/audit_materials.py
$BLENDER --background blend/storefront.blend --python scripts/export_storefront.py

# in ../mehul-portfolio-frontend: optimise, work out the light, test
npm run build:storefront
npm run build:light
npm run check
```

Neither script saves the master. What each step does: [docs/assets.md](docs/assets.md#export).
