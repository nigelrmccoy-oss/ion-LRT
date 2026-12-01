"""Original WCR / CN diesel consist GLB: RS-18-style road-switcher + one coach.

Headless: blender -b -P tools/blender/build_diesel.py -- --out public/models/diesel.glb

Game frame (x, y up, z forward), origin = chainage reference on top of tie.
Dimensions follow Vehicles.DIESEL_DIMS / DIESEL_COACH (ESTIMATE: RS-18-like
hood unit, not a sourced drawing). Tribute geometry and plain colours only:
no CN, WCR or other railway logos, heralds or lettering.

Material names the game recolours per railway: dieselBody, dieselStripe,
handrail, coachBand. Hooks the game relies on:
  windscreen            front cab panes (hidden in cab view, CabCamera)
  diesel-cab-interior   desk / seat / floor group (hidden in cab view)
  coachGlass (material) coach window band, glows at night (TrainLights)
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import lrt_kit as K  # noqa: E402

# Vehicles.DIESEL_DIMS
HOOD_W, HOOD_TOP, HOOD_Z0, HOOD_Z1 = 2.6, 3.75, -9.0, 3.0
CAB_W, CAB_TOP, CAB_Z0, CAB_Z1 = 3.0, 4.35, 3.0, 6.0
NOSE_TOP, NOSE_Z1 = 2.9, 7.6
FRAME_TOP = 1.45
# Vehicles.DIESEL_COACH
COACH_GAP, COACH_LEN = 1.2, 16.0
COACH_Z1 = HOOD_Z0 - COACH_GAP
COACH_Z0 = COACH_Z1 - COACH_LEN


def mats():
    M = K.make_mat
    return {
        "body": M("dieselBody", 0x2e5a3c, 0.3, 0.5),
        "stripe": M("dieselStripe", 0xe2cf8a, 0.2, 0.5),
        "roof": M("dieselRoof", 0x2b2c2f, 0.35, 0.6),
        "croof": M("coachRoof", 0x6e7174, 0.4, 0.55),
        "frame": M("dieselFrame", 0x1c1d20, 0.45, 0.6),
        "truck": M("truck", 0x232427, 0.5, 0.65),
        "wheel": M("wheel", 0x3a3836, 0.7, 0.45),
        "rail": M("handrail", 0xe2cf8a, 0.3, 0.45),
        "louvre": M("louvre", 0x18191b, 0.4, 0.7),
        "slat": M("louvreSlat", 0x5c6063, 0.5, 0.5),
        "panel": M("panelLine", 0x101112, 0.2, 0.8),
        "glass": M("dieselGlass", 0x88aacc, 0.1, 0.1, alpha=0.35),
        "wind": M("dieselWindscreen", 0x88aacc, 0.1, 0.1, alpha=0.3),
        "bezel": M("bezel", 0x111214, 0.5, 0.4),
        "chrome": M("chrome", 0xbfc2c6, 0.9, 0.2),
        "interior": M("cabInterior", 0x55585c, 0.1, 0.8),
        "dash": M("dash", 0x26282b, 0.2, 0.6),
        "seat": M("seat", 0x2d3a4a, 0.05, 0.8),
        "coach": M("coachBody", 0xd8d0c4, 0.2, 0.55),
        "band": M("coachBand", 0x2e5a3c, 0.25, 0.5),
        "cglass": M("coachGlass", 0x2a3440, 0.2, 0.2),
        "door": M("coachDoor", 0xbfb8ac, 0.2, 0.55),
        "rubber": M("rubber", 0x151516, 0.05, 0.9),
    }


def truck(name, zc, wheelbase, r_wheel, m, parent):
    t = K.new_empty(name, (0, 0, zc), parent)
    for dz in (-wheelbase / 2, wheelbase / 2):
        K.cyl("axle", 0.08, 1.7, 0, r_wheel, dz, "x", m["truck"], t, segs=10)
        for sx in (-1, 1):
            K.cyl("wheel", r_wheel, 0.14, sx * 0.75, r_wheel, dz, "x", m["wheel"], t, segs=20)
            K.cyl("journal", 0.15, 0.22, sx * 1.02, r_wheel, dz, "x", m["truck"], t, segs=12)
    for sx in (-1, 1):
        K.box("sideframe", 0.16, 0.34, wheelbase + 0.9, sx * 1.0, r_wheel + 0.05, 0, m["truck"], t, bevel=0.04)
        K.box("sideframe-low", 0.14, 0.16, wheelbase * 0.45, sx * 1.0, r_wheel - 0.2, 0, m["truck"], t, bevel=0.03)
        for dz in (-0.35, 0.35):
            K.cyl("spring", 0.09, 0.3, sx * 1.0, r_wheel + 0.36, dz, "y", m["chrome"], t, segs=10)
        K.box("brakecyl", 0.18, 0.18, 0.3, sx * 0.9, r_wheel + 0.1, wheelbase / 2 + 0.55, m["frame"], t, bevel=0.03)
    K.box("bolster", 1.9, 0.3, 0.6, 0, r_wheel + 0.2, 0, m["truck"], t, bevel=0.04)
    K.join_by_material(t)
    return t


def louvre(name, sx, hx, y, z, h, d, m, parent, slat_pitch=0.09):
    """Recessed grille: dark backing plus raked horizontal slats (reads at sim distances)."""
    K.box(name, 0.02, h, d, sx * hx, y, z, m["louvre"], parent)
    n = max(2, int(h / slat_pitch))
    for i in range(n):
        yy = y - h / 2 + (i + 0.5) * h / n
        K.box(name + "-slat", 0.035, 0.028, d - 0.04, sx * (hx + 0.012), yy, z, m["slat"], parent, rot_z=sx * 0.5)
    for zz in (z - d / 2, z + d / 2):
        K.box(name + "-frame", 0.04, h + 0.04, 0.035, sx * (hx + 0.01), y, zz, m["slat"], parent)


def handrail_run(x, z0, z1, m, parent, y_top=2.4, y_mid=1.95, step=1.6):
    n = max(1, int(abs(z1 - z0) / step))
    for i in range(n + 1):
        z = z0 + (z1 - z0) * i / n
        K.cyl("stanchion", 0.022, y_top - FRAME_TOP, x, (FRAME_TOP + y_top) / 2, z, "y", m["rail"], parent, segs=8)
    for y in (y_top, y_mid):
        K.cyl("rail", 0.02, abs(z1 - z0), x, y, (z0 + z1) / 2, "z", m["rail"], parent, segs=8)


def end_rail(z, half, m, parent, y_top=2.4):
    for y in (y_top, 1.95):
        K.cyl("endrail", 0.02, 2 * half, 0, y, z, "x", m["rail"], parent, segs=8)
    for x in (-half, half):
        K.cyl("endpost", 0.022, y_top - FRAME_TOP, x, (FRAME_TOP + y_top) / 2, z, "y", m["rail"], parent, segs=8)


def steps(z_edge, dz_sign, m, parent):
    """Corner step wells: two treads hung off the sill at each corner."""
    for sx in (-1, 1):
        z = z_edge + dz_sign * 0.45
        for k, y in enumerate((0.62, 0.98)):
            K.box("tread", 0.36, 0.04, 0.6, sx * 1.32, y, z, m["frame"], parent)
        for dz in (-0.3, 0.3):
            K.box("stepside", 0.36, 0.7, 0.03, sx * 1.32, 0.95, z + dz, m["frame"], parent)
        K.box("stepedge", 0.37, 0.05, 0.61, sx * 1.32, 0.98 + 0.03, z, m["stripe"], parent)


def build_loco(m):
    loco = K.new_empty("diesel-loco")
    # --- underframe -------------------------------------------------------
    z_front, z_rear = NOSE_Z1 + 0.3, HOOD_Z0 - 0.6
    K.box("deck", 3.0, 0.22, z_front - z_rear, 0, FRAME_TOP - 0.11, (z_front + z_rear) / 2, m["frame"], loco)
    K.box("sill", 3.04, 0.32, z_front - z_rear, 0, FRAME_TOP - 0.38, (z_front + z_rear) / 2, m["frame"], loco)
    for sx in (-1, 1):
        K.box("sill-stripe", 0.02, 0.1, z_front - z_rear - 0.2, sx * 1.525, FRAME_TOP - 0.3, (z_front + z_rear) / 2, m["stripe"], loco)
    for z, s in ((z_front, 1), (z_rear, -1)):
        K.box("pilot", 3.0, 0.62, 0.16, 0, 1.03, z - s * 0.08, m["frame"], loco, bevel=0.02)
        K.box("plow", 2.7, 0.42, 0.2, 0, 0.45, z - s * 0.05, m["frame"], loco, rot_x=s * 0.55)
        for sx in (-1, 1):
            K.box("pilot-chevron", 0.6, 0.08, 0.01, sx * 0.9, 1.2, z + s * 0.005, m["stripe"], loco, rot_z=sx * 0.4)
        K.box("coupler-box", 0.28, 0.24, 0.5, 0, 0.92, z + s * 0.22, m["frame"], loco, bevel=0.03)
        K.box("knuckle", 0.34, 0.3, 0.16, 0, 0.92, z + s * 0.52, m["truck"], loco, bevel=0.04)
        for sx in (-1, 1):
            K.cyl("airhose", 0.03, 0.4, sx * 0.45, 0.82, z + s * 0.1, "y", m["rubber"], loco, segs=6)
        steps(z, -s, m, loco)
    # fuel tank + air reservoirs between the trucks
    K.extrude_profile("fueltank", K.rounded_rect_profile(1.0, 0.42, FRAME_TOP - 0.54, 0.05, 0.22), -3.6, 1.6, m["frame"], loco)
    for sx in (-1, 1):
        K.cyl("airtank", 0.16, 4.2, sx * 1.2, 0.98, -1.0, "z", m["truck"], loco, segs=14)
    truck("diesel-truck-F", 4.0, 2.6, 0.51, m, loco)
    truck("diesel-truck-R", -6.0, 2.6, 0.51, m, loco)

    # --- long hood --------------------------------------------------------
    K.extrude_profile("longhood", K.rounded_rect_profile(HOOD_W / 2, FRAME_TOP, HOOD_TOP, 0.2), HOOD_Z0, HOOD_Z1, m["body"], loco)
    hx = HOOD_W / 2 + 0.004
    door_z = [HOOD_Z0 + 0.4 + i * 1.15 for i in range(10)]
    for sx in (-1, 1):
        for z in door_z:
            K.box("doorline", 0.012, HOOD_TOP - FRAME_TOP - 0.45, 0.025, sx * hx, (FRAME_TOP + HOOD_TOP - 0.3) / 2, z, m["panel"], loco)
        for z in door_z[:-1]:
            K.box("latch", 0.03, 0.08, 0.05, sx * (hx + 0.01), 2.35, z + 0.58, m["chrome"], loco)
        # radiator intakes (rear) and engine-room louvres (upper)
        louvre("radiator", sx, hx, 2.85, HOOD_Z0 + 1.55, 1.05, 2.2, m, loco)
        for z in (-4.6, -2.3, 0.0):
            louvre("louvre", sx, hx, 3.25, z, 0.42, 0.85, m, loco)
        K.box("hood-stripe", 0.012, 0.08, HOOD_Z1 - HOOD_Z0 - 0.1, sx * hx, FRAME_TOP + 0.25, (HOOD_Z0 + HOOD_Z1) / 2, m["stripe"], loco)
    # roof: fans, stack, rear headlight
    for z in (HOOD_Z0 + 1.0, HOOD_Z0 + 2.3):
        K.cyl("fan-ring", 0.62, 0.14, 0, HOOD_TOP + 0.05, z, "y", m["roof"], loco, segs=24)
        K.cyl("fan-grille", 0.55, 0.02, 0, HOOD_TOP + 0.12, z, "y", m["louvre"], loco, segs=24)
    K.box("stack-base", 0.7, 0.12, 0.9, 0, HOOD_TOP + 0.04, -2.6, m["roof"], loco, bevel=0.03)
    K.box("stack", 0.32, 0.32, 0.55, 0, HOOD_TOP + 0.2, -2.6, m["louvre"], loco, bevel=0.04)
    K.box("hood-end-bezel", 0.6, 0.3, 0.02, 0, 3.3, HOOD_Z0 - 0.01, m["bezel"], loco)
    for sx in (-1, 1):
        K.cyl("rear-lens", 0.1, 0.04, sx * 0.17, 3.3, HOOD_Z0 - 0.02, "z", m["chrome"], loco, segs=14)

    # --- cab (hollow: driver's eye sits inside) ---------------------------
    t = 0.06
    zf, zr = CAB_Z1 - t / 2, CAB_Z0 + t / 2
    roof_y = CAB_TOP - 0.12
    K.extrude_profile("cab-roof", K.rounded_rect_profile(CAB_W / 2 + 0.05, roof_y, CAB_TOP, 0.1), CAB_Z0 - 0.05, CAB_Z1 + 0.1, m["roof"], loco)
    K.box("cab-rear", CAB_W, roof_y - FRAME_TOP, t, 0, (roof_y + FRAME_TOP) / 2, zr, m["body"], loco)
    win_lo, win_hi = 3.2, 4.0
    for sx in (-1, 1):
        x = sx * (CAB_W / 2 - t / 2)
        K.box("cab-side-low", t, win_lo - FRAME_TOP, CAB_Z1 - CAB_Z0, x, (win_lo + FRAME_TOP) / 2, (CAB_Z0 + CAB_Z1) / 2, m["body"], loco)
        K.box("cab-side-high", t, roof_y - win_hi, CAB_Z1 - CAB_Z0, x, (roof_y + win_hi) / 2, (CAB_Z0 + CAB_Z1) / 2, m["body"], loco)
        for z0, z1 in ((CAB_Z0, 3.45), (4.25, 4.5), (5.55, CAB_Z1)):
            K.box("cab-post", t, win_hi - win_lo, z1 - z0, x, (win_lo + win_hi) / 2, (z0 + z1) / 2, m["body"], loco)
        for z0, z1 in ((3.45, 4.25), (4.5, 5.55)):
            K.box("cab-side-glass", 0.01, win_hi - win_lo, z1 - z0, sx * (CAB_W / 2 - 0.02), (win_lo + win_hi) / 2, (z0 + z1) / 2, m["glass"], loco)
            K.box("cab-sash", 0.02, 0.04, z1 - z0, sx * (CAB_W / 2 + 0.005), win_lo + 0.02, (z0 + z1) / 2, m["frame"], loco)
        K.box("cab-stripe", 0.012, 0.1, CAB_Z1 - CAB_Z0, sx * (CAB_W / 2 + 0.003), win_lo - 0.18, (CAB_Z0 + CAB_Z1) / 2, m["stripe"], loco)
        K.box("cab-door", 0.012, 1.55, 0.7, sx * (CAB_W / 2 + 0.004), FRAME_TOP + 0.85, 3.5, m["panel"], loco)
        K.box("grab", 0.03, 1.1, 0.03, sx * (CAB_W / 2 + 0.04), 2.4, 3.12, m["rail"], loco)
    # front wall around two windscreen panes
    ws_lo, ws_hi = 3.25, 4.1
    K.box("cab-front-low", CAB_W, ws_lo - FRAME_TOP, t, 0, (ws_lo + FRAME_TOP) / 2, zf, m["body"], loco)
    K.box("cab-front-head", CAB_W, roof_y - ws_hi, t, 0, (roof_y + ws_hi) / 2, zf, m["body"], loco)
    K.box("cab-front-mullion", 0.24, ws_hi - ws_lo, t, 0, (ws_lo + ws_hi) / 2, zf, m["body"], loco)
    for sx in (-1, 1):
        K.box("cab-front-post", 0.25, ws_hi - ws_lo, t, sx * 1.375, (ws_lo + ws_hi) / 2, zf, m["body"], loco)
        # wipers parked flat along the bottom of each pane, below the driver's sight line
        K.box("wiper", 0.5, 0.025, 0.02, sx * 0.7, ws_lo + 0.04, zf + 0.045, m["frame"], loco)
        K.box("numberboard", 0.55, 0.2, 0.08, sx * 0.85, CAB_TOP - 0.05, CAB_Z1 + 0.02, m["bezel"], loco)
    ws = K.new_empty("diesel-windscreen", parent=loco)
    for sx in (-1, 1):
        K.box("windscreen", 1.01, ws_hi - ws_lo, 0.012, sx * 0.685, (ws_lo + ws_hi) / 2, zf - 0.01, m["wind"], ws)
    # horn + bell
    K.box("horn-base", 0.3, 0.06, 0.2, 0.5, CAB_TOP + 0.03, 4.0, m["roof"], loco)
    for i, dz in enumerate((-0.12, 0.0, 0.12)):
        K.cyl("horn", 0.035, 0.32 + 0.06 * i, 0.5, CAB_TOP + 0.12, 4.0 + dz, "z", m["chrome"], loco, segs=10, r2=0.07, rz=0.0)
    K.cyl("bell", 0.13, 0.18, 0.0, NOSE_TOP + 0.14, 6.25, "y", m["chrome"], loco, segs=16, r2=0.09)

    # interior: hidden in cab view (CabCamera *-interior)
    inter = K.new_empty("diesel-cab-interior", parent=loco)
    K.box("floor", CAB_W - 0.15, 0.05, CAB_Z1 - CAB_Z0 - 0.15, 0, FRAME_TOP + 0.03, 4.5, m["interior"], inter)
    K.box("control-stand", 0.55, 1.05, 0.7, -1.05, FRAME_TOP + 0.55, 5.05, m["dash"], inter, bevel=0.03)
    K.box("stand-top", 0.6, 0.06, 0.75, -1.05, FRAME_TOP + 1.1, 5.05, m["dash"], inter, rot_x=-0.25)
    for sx, z in ((-1, 4.65), (1, 4.65)):
        K.box("seat-cushion", 0.5, 0.1, 0.5, sx * 0.6, FRAME_TOP + 0.75, z, m["seat"], inter, bevel=0.03)
        K.box("seat-back", 0.5, 0.65, 0.1, sx * 0.6, FRAME_TOP + 1.12, z - 0.27, m["seat"], inter, bevel=0.03)
        K.cyl("seat-post", 0.04, 0.7, sx * 0.6, FRAME_TOP + 0.35, z, "y", m["dash"], inter, segs=8)
    K.box("desk", 1.1, 0.08, 0.35, 0.65, FRAME_TOP + 1.05, 5.75, m["dash"], inter)

    # --- short hood (nose) ------------------------------------------------
    nose_hw = HOOD_W * 0.85 / 2
    K.extrude_profile("shorthood", K.rounded_rect_profile(nose_hw, FRAME_TOP, NOSE_TOP, 0.16), CAB_Z1, NOSE_Z1, m["body"], loco)
    for sx in (-1, 1):
        K.box("nose-door", 0.012, 1.1, 0.025, sx * (nose_hw + 0.004), 2.1, 6.8, m["panel"], loco)
        K.box("nose-stripe", 0.012, 0.08, NOSE_Z1 - CAB_Z1, sx * (nose_hw + 0.004), FRAME_TOP + 0.25, (CAB_Z1 + NOSE_Z1) / 2, m["stripe"], loco)
    # headlight bezel sits just behind the TrainLights lamps (z = NOSE_Z1 + 0.02)
    K.box("headlight-bezel", 0.78, 0.36, 0.01, 0, NOSE_TOP - 0.35, NOSE_Z1 + 0.006, m["bezel"], loco)
    K.box("headlight-hood", 0.82, 0.04, 0.12, 0, NOSE_TOP - 0.15, NOSE_Z1 + 0.05, m["bezel"], loco)
    K.box("nose-stripe-front", nose_hw * 2 - 0.1, 0.1, 0.012, 0, FRAME_TOP + 0.25, NOSE_Z1 + 0.004, m["stripe"], loco)
    # ditch-light housings behind the lamps at z = NOSE_Z1 + 0.32
    for sx in (-1, 1):
        K.box("ditch-housing", 0.26, 0.26, 0.2, sx * 1.15, FRAME_TOP - 0.25, NOSE_Z1 + 0.2, m["bezel"], loco, bevel=0.03)
    # walkway handrails
    for sx in (-1, 1):
        handrail_run(sx * 1.45, HOOD_Z0 - 0.4, CAB_Z0 - 0.05, m, loco)
        handrail_run(sx * 1.45, CAB_Z1 + 0.05, NOSE_Z1 + 0.15, m, loco, step=0.8)
    end_rail(NOSE_Z1 + 0.22, 1.45, m, loco)
    end_rail(HOOD_Z0 - 0.45, 1.45, m, loco)

    K.join_by_material(inter)
    K.join_by_material(loco, keep=lambda o: False)
    return loco


def build_coach(m):
    coach = K.new_empty("diesel-coach")
    zc = (COACH_Z0 + COACH_Z1) / 2
    y0, y1 = 1.05, 3.8
    K.extrude_profile("coach-body", K.rounded_rect_profile(1.45, y0, y1, 0.42, 0.08, tumble=0.06), COACH_Z0, COACH_Z1, m["coach"], coach)
    K.extrude_profile("coach-roof", K.rounded_rect_profile(1.2, y1 - 0.06, y1 + 0.02, 0.04), COACH_Z0 + 0.3, COACH_Z1 - 0.3, m["croof"], coach)
    win_lo, win_hi = 2.15, 2.95
    gz0, gz1 = COACH_Z0 + 1.0, COACH_Z1 - 1.0
    xg = 1.425  # body face at window height ≈ 1.41 (tumblehome)
    for sx in (-1, 1):
        K.box("coach-glass", 0.03, win_hi - win_lo, gz1 - gz0, sx * xg, (win_lo + win_hi) / 2, zc, m["cglass"], coach)
        n = 12
        for i in range(n + 1):
            z = gz0 + (gz1 - gz0) * i / n
            K.box("pier", 0.035, win_hi - win_lo + 0.02, 0.16 if 0 < i < n else 0.06, sx * (xg + 0.008), (win_lo + win_hi) / 2, z, m["coach"], coach)
        K.box("band", 0.02, 0.2, COACH_LEN - 0.4, sx * 1.44, 1.85, zc, m["band"], coach)
        K.box("band-top", 0.02, 0.06, COACH_LEN - 0.4, sx * 1.415, 3.08, zc, m["band"], coach)
        for z in (COACH_Z1 - 0.55, COACH_Z0 + 0.55):
            K.box("door", 0.025, 1.95, 0.82, sx * 1.445, y0 + 0.98, z, m["door"], coach, bevel=0.01)
            K.box("door-glass", 0.03, 0.55, 0.36, sx * 1.455, 2.55, z, m["cglass"], coach)
            K.box("door-step", 0.5, 0.05, 0.75, sx * 1.35, 0.72, z, m["frame"], coach)
            K.box("grab", 0.03, 0.9, 0.03, sx * 1.475, 1.9, z + 0.47, m["chrome"], coach)
    for z, s in ((COACH_Z1, 1), (COACH_Z0, -1)):
        K.box("diaphragm", 1.2, 2.3, 0.18, 0, 2.3, z + s * 0.09, m["rubber"], coach, bevel=0.04)
        K.box("end-frame", 2.6, 0.3, 0.3, 0, 1.0, z + s * 0.1, m["frame"], coach)
        K.box("knuckle", 0.34, 0.3, 0.5, 0, 0.92, z + s * 0.3, m["truck"], coach, bevel=0.04)
    K.box("underframe", 2.6, 0.25, COACH_LEN - 0.4, 0, 0.95, zc, m["frame"], coach)
    for z, w in ((zc + 2.0, 2.4), (zc - 1.5, 3.0)):
        K.box("equipment", 2.2, 0.5, w, 0, 0.6, z, m["frame"], coach, bevel=0.03)
    for z in (zc - 4.5, zc + 4.5):
        K.box("vent", 0.6, 0.12, 0.9, 0, y1 + 0.06, z, m["croof"], coach, bevel=0.03)
    truck("diesel-coach-truck-F", COACH_Z1 - 2.2, 2.5, 0.46, m, coach)
    truck("diesel-coach-truck-R", COACH_Z0 + 2.2, 2.5, 0.46, m, coach)
    K.join_by_material(coach)
    return coach


def main():
    out = K.parse_out("public/models/diesel.glb")
    print("Building diesel consist ->", out)
    K.reset_scene()
    m = mats()
    build_loco(m)
    build_coach(m)
    K.export_glb(out)
    K.stats(out)


K.run(main)
