# Assets

## Adding a model

1. **Check the licence first.** CC0 or CC BY. Not NonCommercial, NoDerivatives, Editorial or "Standard", unless the use is confirmed as allowed.
2. **Save the download untouched** as `assets/models/<slug>.glb`, and add its entry to `assets/models.json` with title, author, both links and the licence.
3. **Make the working copy in the master:** `Model_<slug>` in `Product_Library`, at its real size in metres, front to −Y, origin at the centre of its base. Join what stands still. Give moving parts their own pivot, and list them under `moving_parts`.
4. **Repair for glTF:** no refraction, no clear coat, no procedural nodes, surfaces facing outwards, pictures at most 1024 px. Record what was done under `changes`; the licence asks for it.
5. **Place it:** `Product_<slug>` on its slot. A scale of 2 there means twice the real size. In a vending bay it may be at most 0.28 × 0.27 × 0.20 m.
6. **Check** from the main camera and close up: not floating, not cutting into the shelf.
7. Export, as below. If it is sold in the vending machine, its name and price are in `data/products.ts` in the website, and its picture is rendered to `assets/renders/kiosk/`.

To show a product twice, duplicate `Product_<slug>` as linked (Alt+D) and name it `Product_<slug>_2`.

## `assets/models.json`

| Field | Used for |
|---|---|
| `slug`, `name` | Finding its parts; `name` is what the website's credits call it |
| `source_file` | The untouched original. `null` for own work |
| `slots`, `site_id` | Where it stands; its id in `data/products.ts` |
| `moving_parts` | Kept separate by the website's build |
| `limits.triangles` | The website's build simplifies the model to this |
| `attribution`, `changes` | Copied into the website's credits |

`other_assets` lists fonts, icons and textures, `brands` the trademarks on show, `not_used` what is kept but not placed.

## Export

| Step | Command | Result |
|---|---|---|
| 1. Check | `scripts/audit_materials.py` in Blender | Fails on materials glTF can't store |
| 2. Export | `scripts/export_storefront.py` in Blender | `exports/storefront.glb`, raw |
| 3. Optimise | `npm run build:storefront` in the website | `public/models/storefront.glb`, about 10.7 MB, and `data/credits.json` |
| 4. Light | `npm run build:light` in the website | `public/light/storefront.bin` |
| 5. Test | `npm run check` in the website | Camera clearance, taps, hidden rooms |

Step 3 merges still parts by material, simplifies and compresses the geometry, shrinks product pictures to 512 px and stores large ones as KTX2. Details: `docs/asset-pipeline.md` in the website.

**The export must keep lamps on:** without them every `Lamp_*` loses its direction. The website's build removes the lights again.

The same master gives the same model, byte for byte. Checked on 27 December 2026 with Blender 5.3.1.

**Pictures on the vending machine's screen:** they are in `assets/renders/kiosk/`. `product-01`–`06` in slot order, evenly lit like in a catalogue, with a soft shadow and a transparent background. The coffee machine's drinks are drawn by the website, not rendered. Then run `npm run build:kiosk-pictures` in the website.

## Licences

- `assets/models.json` is the only list. The website's credits are generated from it, so a credit is never typed twice.
- Every model in the shop is **CC BY 4.0**, apart from the FPV drone, which is own work. CC BY asks for title, author, both links, and a note that the model was changed.
- The model licences don't cover the **brand names and logos** on them (`brands`). That is a separate trademark question and still open.
- The source of the Discord, GitHub and LinkedIn icons on the website is unknown.
- Nothing with the status `unknown` or `not allowed in public` may be published. The website's build stops on such a model.
