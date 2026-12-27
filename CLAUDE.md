# CLAUDE.md: Blender source of the storefront

Read `README.md` first, then `docs/scene-conventions.md` before touching the scene, or `docs/assets.md` before adding or exporting a model. Website code belongs in `../mehul-portfolio-frontend`.

## Rules

- **`blend/storefront.blend` is the only master, edited in place.** No variant files, no copies, no script that rebuilds it: it holds work done by hand.
- **Never touch** `blend/main-scene.blend`, `previous-revision/` or the originals in `assets/models/`, unless asked.
- **Try a change on a scratch copy first**, outside the repository. Before saving the master, check in the open Blender that nothing unsaved is lost, and afterwards that nothing else changed.
- **Names are a contract.** The website finds parts by object name, material name or `role`. Renaming, splitting or joining one breaks it. Search the website for the name first.
- Make the smallest change that does the job. Measure in the scene instead of guessing sizes and positions.
- Find shader nodes by type, never by name: names are translated.
- Only use models whose licence allows it, and fill in `assets/models.json` in the same change.
- No sound, no weapons, and no brand marks beyond those already there.
- Commit and push only when asked. The master is about 70 MB in Git LFS, so commit it at milestones.

## Before you say it is done

1. `scripts/audit_materials.py` passes.
2. No object name ends in `.001`. Surfaces face outwards: Blender's renders show both sides, the website doesn't.
3. If shapes, lamps or names changed, say that the website needs a new export, `build:storefront`, `build:light` and `check`.
4. Report what changed, what was checked, and what wasn't.
