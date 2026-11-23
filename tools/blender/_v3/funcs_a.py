# --- replacement / new functions for the v3 shape pass ---

def body_profile(n_arc=16, n_side=10) -> list[tuple[float, float]]:
    x_bot = HALF_W
    x_top = max(0.2, HALF_W - TUMBLE)
    pts: list[tuple[float, float]] = [(0.0, Y_BOT), (x_bot - R_BOTTOM, Y_BOT)]

    def arc(cx, cy, r, a0, a1, n):
        for i in range(1, n + 1):
            a = a0 + (a1 - a0) * (i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    arc(x_bot - R_BOTTOM, Y_BOT + R_BOTTOM, R_BOTTOM, -math.pi / 2, 0, n_arc)
    y_side0 = Y_BOT + R_BOTTOM
    y_side1 = Y_ROOF - R_SHOULDER
    for i in range(1, n_side + 1):
        t = i / n_side
        y = y_side0 + (y_side1 - y_side0) * t
        x = x_bot + (x_top - x_bot) * t
        pts.append((x, y))
    arc(x_top - R_SHOULDER, Y_ROOF - R_SHOULDER, R_SHOULDER, 0, math.pi / 2, n_arc)
    pts.append((0.0, Y_ROOF))
    right = pts[1:]
    for x, y in reversed(right):
        if x == 0:
            continue
        pts.append((-x, y))
    return pts


def paint_livery(kind: str, w: int = 2048, h: int = 1024) -> bpy.types.Image:
    px = _new_pixels(w, h, COL_BODY)
    import random
    rng = random.Random(514 if kind != "cabE" else 507)
    for _ in range(1800):
        y = rng.randrange(h)
        boost = 0.04 + rng.random() * 0.07
        c = (min(1, COL_BODY[0] + boost), min(1, COL_BODY[1] + boost), min(1, COL_BODY[2] + boost))
        _fill_rect(px, w, h, 0, y, w, y + 1, c)

    side_h = int(V_SPLIT * h)
    # Thin charcoal skirt only — the window band is real glass, not a painted stripe.
    _fill_rect(px, w, h, 0, 0, w, int(0.07 * side_h), COL_SKIRT)
    _fill_rect(px, w, h, 0, int(0.07 * side_h), w, int(0.085 * side_h), COL_BAND)
    # Thin belt-line under the windows
    _fill_rect(px, w, h, 0, int(0.455 * side_h), w, int(0.470 * side_h), COL_BAND)
    # Thin blue roof lip at the top of the side island
    _fill_rect(px, w, h, 0, int(0.92 * side_h), w, side_h, COL_BLUE)
    _fill_rect(px, w, h, 0, int(0.915 * side_h), w, int(0.925 * side_h), COL_BLUE_DK)
    # Roof island: solid blue, no swoosh
    _fill_rect(px, w, h, 0, side_h, w, h, COL_BLUE)

    if kind in ("cabA", "cabE"):
        spine = [
            (0.50, 0.90, 0.055),
            (0.60, 0.88, 0.050),
            (0.68, 0.82, 0.045),
            (0.73, 0.78, 0.032),
            (0.745, 0.76, 0.008),
        ]
        pts_c, rads = [], []
        for u, vs, hw in spine:
            vs = min(vs, 0.90)
            pts_c.append((u * w, vs * side_h))
            rads.append(hw * side_h)
        for i in range(len(pts_c) - 1):
            x0, y0 = pts_c[i]
            x1, y1 = pts_c[i + 1]
            r0, r1 = rads[i], rads[i + 1]
            steps = max(8, int(math.hypot(x1 - x0, y1 - y0)))
            for k in range(steps):
                t = k / steps
                _stamp_disk(px, w, h,
                            x0 + (x1 - x0) * t,
                            y0 + (y1 - y0) * t,
                            r0 + (r1 - r0) * t,
                            COL_BLUE)
        suffix = "A" if kind == "cabA" else "B"
        _draw_text(px, w, h, f"{FLEET_NO}{suffix}", 0.55, 0.28 * V_SPLIT, 9, COL_NUMBER)

    img = bpy.data.images.new(f"livery-{kind}", width=w, height=h, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(px)
    img.pack()
    return img


def paint_door(w: int = 256, h: int = 512) -> bpy.types.Image:
    # Black plug-door skin; the two glass panes are real geometry.
    px = _new_pixels(w, h, (0.07, 0.072, 0.078))
    _fill_rect(px, w, h, 8, 8, w - 8, 28, (0.10, 0.10, 0.11))
    img = bpy.data.images.new("livery-door", width=w, height=h, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(px)
    img.pack()
    return img


def cab_nose_stations(front: int, half_len: float, nose_len: float, u_at):
    """Blunt, rounded Freedom nose.

    The real cab (CC0 514 side, 504B head-on, 501B 3/4) keeps nearly full width
    until a large-radius front corner, then a wide rounded chin — not a pointed
    beak. The roof stays high and only drops in a compact brow; the tip station
    is still a wide bumper, not a collapsed point.
    """
    z_joint = front * (half_len - nose_len)
    # (s, sx, y_bot, y_roof) — s=0 at the body/nose joint, s=1 at the bumper tip.
    stations = [
        (0.00, 1.000, Y_BOT,        Y_ROOF),
        (0.10, 0.998, Y_BOT,        Y_ROOF - 0.010),
        (0.20, 0.994, Y_BOT,        Y_ROOF - 0.040),
        (0.32, 0.985, Y_BOT,        Y_ROOF - 0.100),
        (0.42, 0.968, Y_BOT,        Y_ROOF - 0.200),
        (0.52, 0.940, Y_BOT + 0.005, Y_ROOF - 0.360),
        (0.62, 0.895, Y_BOT + 0.010, Y_ROOF - 0.600),
        (0.72, 0.825, Y_BOT + 0.020, 2.70),
        (0.80, 0.760, Y_BOT + 0.030, 2.15),
        (0.88, 0.700, Y_BOT + 0.050, 1.55),
        (0.94, 0.655, Y_BOT + 0.120, 1.12),
        (0.98, 0.625, Y_BOT + 0.200, 0.92),
        (1.00, 0.600, Y_BOT + 0.280, 0.80),
    ]
    base = body_profile()
    rings = []
    for s, sx, yb, yr in stations:
        z = z_joint + front * s * nose_len
        rings.append({"pts": scale_profile(base, sx, yb, yr), "z": z, "u": u_at(z)})
    return rings, z_joint


def polish_shell(obj: bpy.types.Object, bevel_width: float = 0.010, bevel_seg: int = 2) -> None:
    """Bevel sharp panel edges, smooth shading, weighted normals."""
    if obj is None or obj.type != "MESH":
        return
    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    try:
        bpy.ops.object.shade_smooth()
    except Exception:
        pass
    bev = obj.modifiers.new("shellBevel", "BEVEL")
    bev.width = bevel_width
    bev.segments = bevel_seg
    bev.limit_method = "ANGLE"
    bev.angle_limit = math.radians(30)
    try:
        bev.miter_outer = "MITER_ARC"
    except Exception:
        pass
    try:
        bev.affect = "EDGES"
    except Exception:
        pass
    wn = obj.modifiers.new("shellWN", "WEIGHTED_NORMAL")
    try:
        wn.mode = "FACE_AREA_WITH_ANGLE"
    except Exception:
        pass
    try:
        wn.keep_sharp = True
        wn.weight = 50
    except Exception:
        pass
    for mod_name in (bev.name, wn.name):
        try:
            bpy.context.view_layer.objects.active = obj
            with bpy.context.temp_override(object=obj, active_object=obj):
                bpy.ops.object.modifier_apply(modifier=mod_name)
        except Exception as exc:
            print(f"  polish apply {mod_name} on {obj.name} failed: {exc}")
    obj.select_set(False)


def _windscreen_surface(front: int, z_joint: float, nu: int = 26, nv: int = 16,
                        offset: float = 0.0):
    """Wraparound Freedom windscreen grid in Three.js coordinates.

    v=0 at the glass / black-valance belt, v=1 at the brow under the roof lip.
    A wide shallow arch at the top (rounded-rect corners, not a pointed top).
    The surface rakes back as Y rises and wraps around the front corners.
    """
    y_belt, y_brow = 1.16, Y_ROOF - 0.12
    width = HALF_W - 0.05
    r_top = 0.42
    s_belt, s_brow = 0.88, 0.34
    r_plan = 1.70
    rows = []
    for j in range(nv + 1):
        v = j / nv
        y = y_belt + (y_brow - y_belt) * (1.0 - (1.0 - v) ** 1.12)
        hw = width
        if y > y_brow - r_top:
            d = y - (y_brow - r_top)
            hw = (width - r_top) + math.sqrt(max(0.0, r_top * r_top - d * d))
        row = []
        for i in range(nu + 1):
            us = (i / nu) * 2.0 - 1.0
            x = us * hw
            y_i = y + (1.0 - v) * 0.035 * (1.0 - us * us)
            s = s_belt + (s_brow - s_belt) * v
            wrap = -(x * x) / (2.0 * r_plan)
            z = z_joint + front * (s * NOSE_LEN + wrap)
            # Outward offset along a rough front/side normal.
            nx = us * 0.55
            nz = float(front)
            nlen = math.hypot(nx, nz) or 1.0
            row.append((x + offset * nx / nlen, y_i, z + offset * nz / nlen))
        rows.append(row)
    return rows


def _grid_to_bmesh(rows, close_solid: bool = False, inward_rows=None) -> bmesh.types.BMesh:
    bm = bmesh.new()
    nv = len(rows)
    nu = len(rows[0])
    verts = []
    for row in rows:
        verts.append([bm.verts.new(to_b(*p)) for p in row])
    bm.verts.ensure_lookup_table()
    for j in range(nv - 1):
        for i in range(nu - 1):
            try:
                bm.faces.new((verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]))
            except ValueError:
                continue
    if close_solid and inward_rows is not None:
        iverts = []
        for row in inward_rows:
            iverts.append([bm.verts.new(to_b(*p)) for p in row])
        bm.verts.ensure_lookup_table()
        for j in range(nv - 1):
            for i in range(nu - 1):
                try:
                    bm.faces.new((iverts[j][i + 1], iverts[j][i],
                                  iverts[j + 1][i], iverts[j + 1][i + 1]))
                except ValueError:
                    continue
        # Stitch sides, top, bottom
        for i in range(nu - 1):
            try:
                bm.faces.new((verts[0][i + 1], verts[0][i], iverts[0][i], iverts[0][i + 1]))
            except ValueError:
                pass
            try:
                bm.faces.new((verts[nv - 1][i], verts[nv - 1][i + 1],
                              iverts[nv - 1][i + 1], iverts[nv - 1][i]))
            except ValueError:
                pass
        for j in range(nv - 1):
            try:
                bm.faces.new((verts[j][0], verts[j + 1][0], iverts[j + 1][0], iverts[j][0]))
            except ValueError:
                pass
            try:
                bm.faces.new((verts[j + 1][nu - 1], verts[j][nu - 1],
                              iverts[j][nu - 1], iverts[j + 1][nu - 1]))
            except ValueError:
                pass
    return bm
