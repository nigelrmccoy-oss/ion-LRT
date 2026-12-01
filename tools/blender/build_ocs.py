"""Original ION overhead-contact-system pole + cantilever GLB (instanced by the game).

Headless: blender -b -P tools/blender/build_ocs.py -- --out public/models/ocs.glb

Root nodes (game frame, x right, y up, z forward), each placed by Terrain.ts:
  ocs-mast        tapered steel pole, unit height (y 0..1); the game scales y to the pole height
  ocs-base        base plate + anchor bolts at ground (y = 0), not scaled
  ocs-cap         pole top cap; origin = top of the mast
  ocs-cantilever  bracket from the pole (x = 0) toward the track (+x); y = 0 is the contact
                  wire. Nominal reach REACH m; the game scales x to the actual reach.
Generic side-pole cantilever proportions (ESTIMATE, no sourced ION drawing).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lrt_kit as K  # noqa: E402

REACH = 3.4


def main():
    out = K.parse_out("public/models/ocs.glb")
    K.reset_scene()
    steel = K.make_mat("ocsSteel", 0x3c3f44, 0.6, 0.45)
    galv = K.make_mat("ocsGalv", 0x8e9296, 0.75, 0.38)
    ins = K.make_mat("ocsInsulator", 0x6b4a2e, 0.1, 0.35)
    wire = K.make_mat("ocsWire", 0x6a4a2a, 0.8, 0.35)

    mast = K.new_empty("ocs-mast")
    K.cyl("mast-tube", 0.16, 1.0, 0, 0.5, 0, "y", steel, mast, segs=14, r2=0.115)
    K.join_by_material(mast)

    base = K.new_empty("ocs-base")
    K.box("plate", 0.55, 0.04, 0.55, 0, 0.02, 0, galv, base)
    K.cyl("collar", 0.2, 0.18, 0, 0.13, 0, "y", steel, base, segs=14)
    for sx in (-1, 1):
        for sz in (-1, 1):
            K.cyl("bolt", 0.025, 0.12, sx * 0.21, 0.08, sz * 0.21, "y", galv, base, segs=6)
            K.cyl("nut", 0.04, 0.03, sx * 0.21, 0.055, sz * 0.21, "y", galv, base, segs=6)
    K.join_by_material(base)

    cap = K.new_empty("ocs-cap")
    K.cyl("cap", 0.13, 0.06, 0, 0.03, 0, "y", galv, cap, segs=14)
    K.cyl("finial", 0.06, 0.12, 0, 0.12, 0, "y", galv, cap, segs=10, r2=0.02)
    K.join_by_material(cap)

    c = K.new_empty("ocs-cantilever")
    # pole clamps
    for y in (0.9, 0.25):
        K.cyl("clamp", 0.15, 0.12, 0, y, 0, "y", galv, c, segs=12)
    # upper stay tube (horizontal) and lower bracket tube, each with a hinge insulator at the pole
    K.cyl("stay-ins", 0.07, 0.38, 0.34, 0.9, 0, "x", ins, c, segs=10)
    K.cyl("stay", 0.03, REACH + 0.1 - 0.55, (0.55 + REACH + 0.1) / 2, 0.9, 0, "x", galv, c, segs=8)
    import math
    dy = 0.9 - 0.25
    ln = math.hypot(REACH - 0.55, 0.0)
    K.cyl("bracket-ins", 0.07, 0.38, 0.34, 0.25, 0, "x", ins, c, segs=10)
    K.cyl("bracket", 0.035, ln, (0.55 + REACH) / 2, 0.25, 0, "x", galv, c, segs=8)
    # diagonal brace between the tubes
    brace_len = math.hypot(1.6, dy)
    K.cyl("brace", 0.022, brace_len, 0.55 + 0.8, (0.9 + 0.25) / 2, 0, "x", galv, c, segs=8,
          rz=math.atan2(dy, 1.6))
    # vertical dropper to the registration point, and the steady arm to the contact wire
    K.cyl("dropper", 0.025, 0.9, REACH, 0.45, 0, "y", galv, c, segs=8)
    K.cyl("reg-tube", 0.03, 0.5, REACH - 0.25, 0.08, 0, "x", galv, c, segs=8)
    K.cyl("steady-arm", 0.016, 0.9, REACH + 0.2, 0.02, 0, "x", galv, c, segs=6, rz=-0.08)
    K.box("wire-clamp", 0.08, 0.05, 0.06, REACH + 0.62, -0.01, 0, galv, c)
    K.cyl("cw-stub", 0.012, 0.5, REACH + 0.62, 0.0, 0, "z", wire, c, segs=6)
    K.join_by_material(c)

    K.export_glb(out)
    K.stats(out)


K.run(main)
