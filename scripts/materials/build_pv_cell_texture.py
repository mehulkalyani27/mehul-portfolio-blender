"""Writes the full-panel solar texture set to assets/textures/.

    blender -b --python scripts/materials/build_pv_cell_texture.py

One texture covers one rooftop panel (1.05 x 1.70 m, UV 0-1): a single evenly
spaced 6 x 10 grid of identical cells, a dark backsheet margin and a baked soft
shadow along the bezel. Every cell shares one flat colour, roughness and
metalness, and there are no fingers, busbars, ribbons or corner marks in any of
the three maps; one thin divider width runs between all cells, middle row
included. The image is square but the panel is not, so every feature is laid
out in millimetres and converted per axis; a 2 mm gap is the same 2 mm across
as it is down.

Outputs (the earlier 2048 px and 512 px single-cell files are left alone):
  Tex_PVPanel_BaseColor.png  1024 px  sRGB
  Tex_PVPanel_ORM.png        1024 px  Non-Color  R=1 (no AO), G=roughness, B=metalness
  Tex_PVPanel_Normal.png      512 px  Non-Color
"""
import os

import bpy
import numpy as np

SIZE = 1024
NORMAL_SIZE = 512
PANEL_W, PANEL_H = 1050.0, 1700.0
MARGIN = 24.0
CELL_X0, CELL_X1 = 34.0, 1016.0
CELL_Y0, CELL_Y1 = 40.0, 1660.0
COLS, ROWS = 6, 10
GAP = 2.4

SILICON = np.array([0x1C, 0x3C, 0x6B]) / 255.0
SILICON_ROUGHNESS, SILICON_METALNESS = 0.25, 0.08
BACKSHEET = np.array([0x06, 0x08, 0x0D]) / 255.0
GAP_COLOUR = np.array([0x4A, 0x5F, 0x7D]) / 255.0


def coverage(value, pixel):
    """0..1 anti-aliased coverage for a signed distance (positive inside), in mm."""
    return np.clip(value / pixel + 0.5, 0.0, 1.0)


def build(size=SIZE):
    px, py = PANEL_W / size, PANEL_H / size
    X, Y = np.meshgrid((np.arange(size) + 0.5) * px, (np.arange(size) + 0.5) * py)

    # A whole-pixel pitch gives every divider the same sub-pixel phase, so the
    # lines are identical in brightness instead of beating against the pixel grid.
    cell_w = round((CELL_X1 - CELL_X0) / COLS / px) * px
    cell_h = round((CELL_Y1 - CELL_Y0) / ROWS / py) * py
    x0, y0 = (PANEL_W - COLS * cell_w) / 2, (PANEL_H - ROWS * cell_h) / 2
    cell_mask = (X >= x0) & (X < x0 + COLS * cell_w) & (Y >= y0) & (Y < y0 + ROWS * cell_h)
    col = np.clip(((X - x0) // cell_w).astype(int), 0, COLS - 1)
    row = np.clip(((Y - y0) // cell_h).astype(int), 0, ROWS - 1)
    xc = np.where(cell_mask, (X - x0) - col * cell_w, 0.0)
    yc = np.where(cell_mask, (Y - y0) - row * cell_h, 0.0)

    colour = np.where(cell_mask[..., None], SILICON[None, None, :], BACKSHEET[None, None, :])
    rough = np.where(cell_mask, SILICON_ROUGHNESS, 0.70)
    metal = np.where(cell_mask, SILICON_METALNESS, 0.0)

    dx = np.minimum(xc, cell_w - xc)
    dy = np.minimum(yc, cell_h - yc)
    gap = np.maximum(coverage(GAP / 2 - dx, px), coverage(GAP / 2 - dy, py)) * cell_mask

    colour = colour * (1 - gap[..., None]) + GAP_COLOUR * gap[..., None]

    edge = np.minimum.reduce([X, PANEL_W - X, Y, PANEL_H - Y])
    colour = colour * (1.0 - 0.5 * np.exp(-edge / 7.0))[..., None]

    rough = rough * (1 - gap) + 0.66 * gap
    metal = metal * (1 - gap)

    height = -1.0 * gap - 0.25 * (~cell_mask)
    return np.clip(colour, 0, 1), rough, metal, height


def normal_from(height):
    step = SIZE // NORMAL_SIZE
    small = height.reshape(NORMAL_SIZE, step, NORMAL_SIZE, step).mean(axis=(1, 3))
    gradient_y, gradient_x = np.gradient(small)
    vec = np.dstack([-gradient_x * 2.5, gradient_y * 2.5, np.ones_like(small)])
    vec /= np.linalg.norm(vec, axis=2, keepdims=True)
    return vec * 0.5 + 0.5


def save(name, rgb, colorspace, directory):
    size = rgb.shape[0]
    image = bpy.data.images.new(name, size, size, alpha=False)
    image.colorspace_settings.name = colorspace
    pixels = np.dstack([rgb, np.ones((size, size))])
    image.pixels.foreach_set(np.flipud(pixels).astype(np.float32).ravel())
    image.filepath_raw = os.path.join(directory, name + ".png")
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)
    print("WROTE", os.path.join(directory, name + ".png"))


def textures_dir():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(os.path.dirname(here)), "assets", "textures")


if __name__ == "__main__":
    colour, rough, metal, height = build()
    out = textures_dir()
    save("Tex_PVPanel_BaseColor", colour, "sRGB", out)
    save("Tex_PVPanel_ORM", np.dstack([np.ones_like(rough), rough, metal]), "Non-Color", out)
    save("Tex_PVPanel_Normal", normal_from(height), "Non-Color", out)
