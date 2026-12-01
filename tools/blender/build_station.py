"""Original ION-stop shelter + feature wall GLB (tribute design, no ION/GRT marks).

Headless: blender -b -P tools/blender/build_station.py -- --out public/models/station.glb

Root nodes (game frame, y up), placed by Stations.ts:
  ion-shelter       12 m canopy; origin on the platform top at the shelter centre,
                    length along z, +x toward the back of the platform (posts and
                    windscreen at the back, canopy cantilevered toward the track)
  ion-feature-wall  3 m x 3 m station colour wall; origin at its base centre, panel
                    material `featureWall` is recoloured per station by the game
Sizes are ESTIMATE (scaled to the old code-drawn 12 m x 2.8 m slab and 3 m wall).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lrt_kit as K  # noqa: E402

LEN, DEPTH, ROOF_Y = 12.0, 2.8, 2.85


def shelter(m):
    s = K.new_empty("ion-shelter")
    post_x = DEPTH / 2 - 0.35
    posts_z = (-LEN / 2 + 0.6, -2.0, 2.0, LEN / 2 - 0.6)
    for z in posts_z:
        K.box("post", 0.16, ROOF_Y, 0.16, post_x, ROOF_Y / 2, z, m["steel"], s, bevel=0.02)
        K.box("post-foot", 0.32, 0.04, 0.32, post_x, 0.02, z, m["steel"], s)
        # tapered outrigger to the canopy edge
        K.box("outrigger", DEPTH - 0.2, 0.14, 0.12, 0.0, ROOF_Y - 0.12, z, m["steel"], s, rot_z=-0.06)
    # gently curved canopy: thin glass vault between steel edge beams
    n = 10
    prof_top, prof_bot = [], []
    for i in range(n + 1):
        t = i / n
        x = -DEPTH / 2 + DEPTH * t
        y = ROOF_Y + 0.18 * math.sin(math.pi * t) - 0.12 * t
        prof_top.append((x, y + 0.03))
        prof_bot.append((x, y))
    K.extrude_profile("canopy", prof_top + list(reversed(prof_bot)), -LEN / 2, LEN / 2, m["roofglass"], s, smooth_angle=60)
    for x, y in ((-DEPTH / 2, ROOF_Y - 0.03), (DEPTH / 2, ROOF_Y - 0.15)):
        K.box("edge-beam", 0.12, 0.22, LEN + 0.1, x, y, 0, m["steel"], s, bevel=0.02)
    K.box("spine", 0.1, 0.1, LEN, 0.0, ROOF_Y + 0.15, 0, m["steel"], s)
    K.box("fascia", 0.02, 0.18, LEN + 0.1, -DEPTH / 2 - 0.07, ROOF_Y - 0.03, 0, m["accent"], s)
    # rear windscreen panels between posts
    for a, b in zip(posts_z[:-1], posts_z[1:]):
        K.box("screen", 0.02, 2.1, b - a - 0.2, post_x + 0.1, 1.2, (a + b) / 2, m["glass"], s)
        K.box("screen-rail", 0.05, 0.05, b - a - 0.16, post_x + 0.1, 2.27, (a + b) / 2, m["steel"], s)
        K.box("screen-kick", 0.05, 0.12, b - a - 0.16, post_x + 0.1, 0.12, (a + b) / 2, m["steel"], s)
    # side screens at both ends
    for z in (-LEN / 2 + 0.6, LEN / 2 - 0.6):
        K.box("end-screen", 1.1, 2.1, 0.02, post_x - 0.55, 1.2, z, m["glass"], s)
    # benches
    for z in (-3.6, 3.6):
        K.box("bench-seat", 0.45, 0.05, 1.8, post_x - 0.35, 0.46, z, m["wood"], s, bevel=0.01)
        K.box("bench-back", 0.05, 0.4, 1.8, post_x - 0.12, 0.75, z, m["wood"], s, bevel=0.01)
        for dz in (-0.75, 0.75):
            K.box("bench-leg", 0.42, 0.44, 0.05, post_x - 0.33, 0.22, z + dz, m["steel"], s)
    # info pylon (blank display; game draws the name signs) and a fare validator
    K.box("pylon", 0.35, 2.2, 0.5, post_x - 0.05, 1.1, 0.0, m["steel"], s, bevel=0.03)
    K.box("pylon-screen", 0.02, 0.6, 0.38, post_x - 0.235, 1.6, 0.0, m["screen"], s)
    K.box("validator", 0.18, 1.25, 0.18, -0.2, 0.62, -LEN / 2 + 1.2, m["steel"], s, bevel=0.02)
    K.box("validator-head", 0.22, 0.25, 0.14, -0.2, 1.3, -LEN / 2 + 1.2, m["accent"], s, bevel=0.02)
    K.cyl("bin", 0.22, 0.85, post_x - 0.3, 0.43, LEN / 2 - 1.3, "y", m["steel"], s, segs=14)
    K.join_by_material(s)


def wall(m):
    w = K.new_empty("ion-feature-wall")
    K.box("feature-wall-panel", 0.22, 2.9, 2.9, 0, 1.5, 0, m["feature"], w, bevel=0.02)
    for z in (-1.5, 1.5):
        K.box("wall-frame", 0.28, 3.05, 0.1, 0, 1.52, z, m["steel"], w)
    K.box("wall-cap", 0.32, 0.08, 3.1, 0, 3.06, 0, m["steel"], w)
    K.box("wall-plinth", 0.34, 0.12, 3.1, 0, 0.06, 0, m["steel"], w)
    K.join_by_material(w)


def main():
    out = K.parse_out("public/models/station.glb")
    K.reset_scene()
    m = {
        "steel": K.make_mat("shelterSteel", 0x4a4f55, 0.6, 0.4),
        "roofglass": K.make_mat("shelterRoofGlass", 0x9aa3ad, 0.3, 0.2, alpha=0.7),
        "glass": K.make_mat("shelterGlass", 0xb8c4cc, 0.1, 0.08, alpha=0.28),
        "accent": K.make_mat("shelterAccent", 0x1f4fa0, 0.3, 0.45),
        "wood": K.make_mat("benchWood", 0x8a6a48, 0.0, 0.7),
        "screen": K.make_mat("pylonScreen", 0x101418, 0.2, 0.25),
        "feature": K.make_mat("featureWall", 0x8b4513, 0.05, 0.75),
    }
    shelter(m)
    wall(m)
    K.export_glb(out)
    K.stats(out)


K.run(main)
