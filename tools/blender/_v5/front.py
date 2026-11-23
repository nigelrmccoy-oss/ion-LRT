def _body_half_at(y: float) -> float:
    """Half-width of the mid-body profile at height y (matches the loft seam)."""
    x_bot = HALF_W
    x_top = max(0.2, HALF_W - TUMBLE)
    y_side0 = Y_BOT + R_BOTTOM
    y_side1 = Y_ROOF - R_SHOULDER
    if y <= y_side0:
        return x_bot
    if y >= Y_ROOF:
        return 0.15
    if y >= y_side1:
        cy = Y_ROOF - R_SHOULDER
        cx = x_top - R_SHOULDER
        dy = min(R_SHOULDER, max(0.0, y - cy))
        ca = math.sqrt(max(0.0, 1.0 - (dy / R_SHOULDER) ** 2))
        return cx + R_SHOULDER * ca
    t = (y - y_side0) / max(1e-6, y_side1 - y_side0)
    return x_bot + (x_top - x_bot) * t


def _tumble_t(y: float) -> float:
    """0 at the belt and below, 1 at the roof — smoothstep."""
    if y <= Y_BELT:
        return 0.0
    t = (y - Y_BELT) / max(1e-6, Y_ROOF - Y_BELT)
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _front_radius(y: float) -> float:
    """Corner radius grows toward the roof so the top reads as a soft curve."""
    return R_FRONT + 0.20 * _tumble_t(y)


def _front_plan_path(front: float, z_tip: float, y: float = Y_BELT,
                     n_corner: int = 14, n_front: int = 12):
    """Plan path from the left A-pillar around the front to the right at height y.

    Each item is (x, z, nx, nz) in Three.js, with *outward* horizontal normals.
    The front straight is a shallow bow (plan convex). Width follows the body
    profile at this height; extra tumblehome is applied later on frontal points.
    """
    hw = max(0.35, _body_half_at(y))
    r = min(_front_radius(y), hw - 0.10)
    bow = FRONT_BOW
    z_c = z_tip - front * r
    cx_l, cx_r = -(hw - r), (hw - r)
    pts: list[tuple[float, float, float, float]] = []

    def add(x, z, nx, nz):
        nlen = math.hypot(nx, nz) or 1.0
        pts.append((x, z, nx / nlen, nz / nlen))

    def outward(tx, tz):
        nx, nz = -tz, tx
        if nz * front < 0:
            nx, nz = -nx, -nz
        return nx, nz

    add(-hw, z_c - front * 0.05, -1.0, 0.0)
    add(-hw, z_c, -1.0, 0.0)
    for i in range(1, n_corner + 1):
        th = math.pi + (math.pi / 2 - math.pi) * (i / n_corner)
        nx, nz = math.cos(th), front * math.sin(th)
        add(cx_l + r * nx, z_c + r * nz, nx, nz)
    span = cx_r - cx_l
    for i in range(1, n_front + 1):
        u = i / n_front
        x = cx_l + span * u
        sag = 4.0 * u * (1.0 - u)
        z = z_tip + front * bow * sag
        nx, nz = outward(span, front * bow * 4.0 * (1.0 - 2.0 * u))
        add(x, z, nx, nz)
    for i in range(1, n_corner + 1):
        th = math.pi / 2 + (0.0 - math.pi / 2) * (i / n_corner)
        nx, nz = math.cos(th), front * math.sin(th)
        add(cx_r + r * nx, z_c + r * nz, nx, nz)
    add(hw, z_c - front * 0.05, 1.0, 0.0)
    return pts


def _front_point(x, z, nx, nz, y, front, outward=0.0):
    """A point on the raked, tumbled, wraparound cab front at height y."""
    frontness = max(0.0, min(1.0, abs(nz)))
    sc = 1.0 - FRONT_TUMBLE * _tumble_t(y) * (frontness ** 0.65)
    x = x * sc
    yy = y
    if y > Y_ROOF - 0.42:
        k = (y - (Y_ROOF - 0.42)) / 0.42
        t = min(1.0, abs(x) / max(_body_half_at(y), 0.2))
        yy = y - 0.12 * (t ** 1.5) * k
    if y >= Y_BELT:
        back = FRONT_RAKE * (y - Y_BELT)
    else:
        t = max(0.0, (Y_SKIRT + 0.12 - y) / 0.28)
        back = 0.10 * t * t
    return (x + nx * outward, yy, z + nz * outward - front * back)


def _front_y_samples() -> list[float]:
    ys = []
    for i in range(8):
        ys.append(Y_BOT + (Y_PANEL_BOT - Y_BOT) * (i / 7) if False else
                  Y_BOT + (Y_BELT - Y_BOT) * (i / 7))
    # denser through the lamp panel and glass
    for i in range(1, 16):
        ys.append(Y_BELT + (Y_FRONT_GLASS_TOP - Y_BELT) * (i / 15))
    # Blue roof-edge band up to the roof
    for i in range(1, 6):
        ys.append(Y_FRONT_GLASS_TOP + (Y_ROOF - Y_FRONT_GLASS_TOP) * (i / 5))
    return ys


def _path_s(path) -> list[float]:
    s = [0.0]
    for i in range(1, len(path)):
        x0, z0, _, _ = path[i - 1]
        x1, z1, _, _ = path[i]
        s.append(s[-1] + math.hypot(x1 - x0, z1 - z0))
    return s


def _build_cab_front(parent, front, half, mats, suffix: str) -> None:
    """Separate raked wraparound cab front, with a real windscreen opening.

    Nearly vertical, slightly raked, with tumblehome and a bowed plan. The
    windscreen meets a flush faired blue C-band that grows out of the roof
    edge and runs down the A-pillars to the chin. A black lamp/number panel
    sits under the glass.
    """
    z_tip = front * half
    z_c = z_tip - front * R_FRONT
    path0 = _front_plan_path(front, z_tip, y=Y_BELT)
    ys = _front_y_samples()
    slen = _path_s(path0)
    total = slen[-1] or 1.0
    pillar_w = BLUE_BAND * 0.95

    def is_pillar(i: int) -> bool:
        return slen[i] < pillar_w or (total - slen[i]) < pillar_w

    def is_glass_y(y: float) -> bool:
        return (Y_BELT + 0.01) <= y <= (Y_FRONT_GLASS_TOP - 0.01)

    def is_valance_y(y: float) -> bool:
        return y <= 0.52

    def is_panel_y(y: float) -> bool:
        return Y_PANEL_BOT - 0.01 <= y <= Y_PANEL_TOP + 0.01

    def is_blue(i: int, y: float) -> bool:
        # Top of the C: the roof-edge strip, meeting the glass — no white brow.
        if y >= Y_FRONT_GLASS_TOP - 0.02:
            return True
        if y < 0.62:
            return False
        # Legs taper slightly toward the chin.
        w = BLUE_BAND
        if y < Y_BELT:
            w = BLUE_BAND * max(0.50, (y - 0.62) / max(0.1, Y_BELT - 0.62))
        return slen[i] < w or (total - slen[i]) < w

    def ring_at(y, outward):
        path = _front_plan_path(front, z_tip, y=y)
        row = []
        for (x, z, nx, nz) in path:
            row.append(_front_point(x, z, nx, nz, y, front, outward))
        return row

    def build_layer(outward, y_pred, path_pred, close=False):
        used_j = [j for j, y in enumerate(ys) if y_pred(y)]
        if len(used_j) < 2:
            return None
        # Use the belt path's path_pred; rows still have the same point count.
        used_i = [i for i in range(len(path0)) if path_pred(i)]
        if len(used_i) < 2:
            return None
        rows_out, rows_in = [], []
        for j in used_j:
            ro, ri = [], []
            path = _front_plan_path(front, z_tip, y=ys[j])
            for i in used_i:
                x, z, nx, nz = path[i]
                ro.append(_front_point(x, z, nx, nz, ys[j], front, outward))
                ri.append(_front_point(x, z, nx, nz, ys[j], front, outward - 0.07))
            rows_out.append(ro)
            rows_in.append(ri)
        return _grid_to_bmesh(rows_out, close_solid=close, inward_rows=rows_in if close else None)

    # ---- body shell with a windscreen opening ----
    full_out, full_in = [], []
    for y in ys:
        full_out.append(ring_at(y, 0.0))
        full_in.append(ring_at(y, -0.07))
    bm = bmesh.new()

    def grid_verts(rows):
        return [[bm.verts.new(to_b(*p)) for p in row] for row in rows]

    vo, vi = grid_verts(full_out), grid_verts(full_in)
    bm.verts.ensure_lookup_table()
    nj, ni = len(ys), len(path0)

    def add_quad(a, b, c, d):
        try:
            bm.faces.new((a, b, c, d))
        except ValueError:
            pass

    for j in range(nj - 1):
        y0, y1 = ys[j], ys[j + 1]
        glass_strip = is_glass_y(0.5 * (y0 + y1))
        for i in range(ni - 1):
            if glass_strip and not (is_pillar(i) or is_pillar(i + 1)):
                continue
            add_quad(vo[j][i], vo[j][i + 1], vo[j + 1][i + 1], vo[j + 1][i])
            add_quad(vi[j][i + 1], vi[j][i], vi[j + 1][i], vi[j + 1][i + 1])
    for i in range(ni - 1):
        add_quad(vo[0][i + 1], vo[0][i], vi[0][i], vi[0][i + 1])
        add_quad(vo[nj - 1][i], vo[nj - 1][i + 1], vi[nj - 1][i + 1], vi[nj - 1][i])
    for j in range(nj - 1):
        add_quad(vo[j][0], vo[j + 1][0], vi[j + 1][0], vi[j][0])
        add_quad(vo[j + 1][ni - 1], vo[j][ni - 1], vi[j][ni - 1], vi[j + 1][ni - 1])
    for j in range(nj - 1):
        if not is_glass_y(0.5 * (ys[j] + ys[j + 1])):
            continue
        for i in range(ni - 1):
            if is_pillar(i) and not is_pillar(i + 1):
                add_quad(vo[j][i], vi[j][i], vi[j + 1][i], vo[j + 1][i])
            if is_pillar(i + 1) and not is_pillar(i):
                add_quad(vo[j][i + 1], vo[j + 1][i + 1], vi[j + 1][i + 1], vi[j][i + 1])
    for i in range(ni - 1):
        if is_pillar(i) and is_pillar(i + 1):
            continue
        for j in range(nj - 1):
            below = (not is_glass_y(ys[j])) and is_glass_y(ys[j + 1])
            above = is_glass_y(ys[j]) and (not is_glass_y(ys[j + 1]))
            if below:
                add_quad(vo[j + 1][i], vo[j + 1][i + 1], vi[j + 1][i + 1], vi[j + 1][i])
            if above:
                add_quad(vo[j][i + 1], vo[j][i], vi[j][i], vi[j][i + 1])

    shell = mesh_from_bm("cab-front-shell", bm)
    bm.free()
    obj = new_obj("cab-front", shell, mats["chin"], parent)
    polish_shell(obj, bevel_width=0.010, bevel_seg=2)

    # Flush faired blue C-band — painted on the surface, not a proud ribbon.
    # Slight outward offset only to avoid z-fighting with the white shell.
    band_rows = []
    band_i = list(range(len(path0)))
    band_y = [y for y in ys if any(is_blue(i, y) for i in band_i)]
    if len(band_y) >= 2:
        # Build a grid, dropping cells that are not in the C so the legs
        # don't fill the windscreen.
        # Easier: emit a strip-per-row only where is_blue, as several patches.
        # One mesh: include a point if is_blue, skip faces otherwise.
        bbm = bmesh.new()
        brows = []
        for y in band_y:
            path = _front_plan_path(front, z_tip, y=y)
            brows.append([bbm.verts.new(to_b(*_front_point(*path[i][:2], path[i][2], path[i][3], y, front, 0.006)))
                          for i in range(len(path0))])
        bbm.verts.ensure_lookup_table()
        for j in range(len(band_y) - 1):
            ymid = 0.5 * (band_y[j] + band_y[j + 1])
            for i in range(len(path0) - 1):
                if not (is_blue(i, ymid) or is_blue(i + 1, ymid)):
                    continue
                try:
                    bbm.faces.new((brows[j][i], brows[j][i + 1],
                                   brows[j + 1][i + 1], brows[j + 1][i]))
                except ValueError:
                    pass
        if bbm.faces:
            new_obj("cab-band", mesh_from_bm("cab-blue-band", bbm), mats["swoosh"], parent)
        bbm.free()

    # Black lower valance
    vbm = build_layer(0.012, is_valance_y, lambda i: True, close=True)
    if vbm is not None and vbm.faces:
        new_obj("cab-valance", mesh_from_bm("cab-valance", vbm), mats["valance"], parent)
    if vbm is not None:
        vbm.free()

    # Black lamp / number panel under the glass, wraparound.
    pbm = build_layer(0.010, is_panel_y, lambda i: True, close=True)
    if pbm is not None and pbm.faces:
        new_obj("cab-lamp-panel", mesh_from_bm("cab-lamp-panel", pbm), mats["valance"], parent)
    if pbm is not None:
        pbm.free()

    # Windscreen glass: wraparound opening, slightly outboard, dark.
    g_i = [i for i in range(len(path0)) if not is_pillar(i)]
    g_y = [y for y in ys if is_glass_y(y)]
    if len(g_i) >= 2 and len(g_y) >= 2:
        i0 = max(0, g_i[0] - 1)
        i1 = min(len(path0) - 1, g_i[-1] + 1)
        g_rows = []
        for y in g_y:
            path = _front_plan_path(front, z_tip, y=y)
            row = [_front_point(*path[i][:2], path[i][2], path[i][3], y, front, 0.025)
                   for i in range(i0, i1 + 1)]
            g_rows.append(row)
        gbm = _grid_to_bmesh(g_rows, close_solid=False)
        new_obj("windscreen", mesh_from_bm("windscreen-glass", gbm), mats["glassFront"], parent)
        gbm.free()

    mid = min(path0, key=lambda p: abs(p[0]))
    dx, dz, dnx, dnz = mid

    # Dest sign sits in the upper windscreen, slightly behind the glass.
    y_dest = Y_FRONT_GLASS_TOP - 0.20
    px, py, pz = _front_point(dx, dz, dnx, dnz, y_dest, front, -0.02)
    dest = add_box(f"destSign-{'A' if front > 0 else 'E'}", 1.10, 0.16, 0.04,
                   0.0, py, pz, mats["dest"], parent)
    dest.name = f"destSign-{'A' if front > 0 else 'E'}"
    dest.rotation_euler = _rot_x_as_blender(-math.atan(FRONT_RAKE) * front)

    # Headlight clusters + red tails on the black panel, tight grouping.
    y_lamp = 0.96
    x_lamp = 0.70
    path_lamp = _front_plan_path(front, z_tip, y=y_lamp)
    for sx, tag in ((-1.0, "L"), (1.0, "R")):
        hit = min(path_lamp, key=lambda p: abs(p[0] - sx * x_lamp))
        hx, hz, hnx, hnz = hit
        lx, ly, lz = _front_point(hx, hz, hnx, hnz, y_lamp, front, 0.055)
        aname = f"lampAnchor-head-{tag}" if front > 0 else f"lampAnchor-tail-{tag}"
        new_empty(aname, (lx, ly, lz), parent=parent,
                  rot_z=(math.pi if front < 0 else 0.0))
        add_cyl(f"lamp-ring-{tag}", 0.10, 0.03, lx, ly, lz, "z", mats["chrome"], parent, segs=20)
        add_cyl(f"lamp-lens-{tag}", 0.078, 0.025,
                lx, ly, lz + front * 0.02, "z", mats["lens"], parent, segs=20)
        rx = lx - sx * 0.15
        add_cyl(f"tail-ring-{tag}", 0.055, 0.025, rx, ly, lz, "z", mats["chrome"], parent, segs=16)
        add_cyl(f"tail-lens-{tag}", 0.042, 0.02,
                rx, ly, lz + front * 0.02, "z", mats["tailLens"], parent, segs=16)

    # Fleet number, white on the black panel, UV-mapped so it actually reads.
    y_num = 1.14
    nx_, ny_, nz_ = _front_point(dx, dz, dnx, dnz, y_num, front, 0.04)
    tw, th = 1024, 320
    pix = _new_pixels(tw, th, (0.04, 0.04, 0.045))
    text = f"{FLEET_NO}{suffix}"
    scale = 36
    glyph_w = (len(text) * 6 - 1) * scale
    u = max(0.02, (tw - glyph_w) / 2.0 / tw)
    _draw_text(pix, tw, th, text, u, 0.50, scale, (0.93, 0.93, 0.94))
    img = bpy.data.images.new(f"chin-num-{suffix}", width=tw, height=th, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(pix)
    img.pack()
    num_mat = make_mat(f"chinNum{suffix}", (0.04, 0.04, 0.045), 0.15, 0.35, image=img)
    plate = add_front_plate("chin-number", 0.95, 0.22, 0.0, ny_, nz_, front, num_mat, parent)
    plate.rotation_euler = _rot_x_as_blender(-math.atan(FRONT_RAKE) * front)

    # Wipers parked on the lower glass, just above the belt.
    y_w = Y_BELT + 0.10
    path_w = _front_plan_path(front, z_tip, y=y_w)
    for sx, inward in ((-0.42, 1.0), (0.42, -1.0)):
        hit = min(path_w, key=lambda p: abs(p[0] - sx))
        wx, wz, wnx, wnz = hit
        px, py, pz = _front_point(wx, wz, wnx, wnz, y_w, front, 0.03)
        arm = add_box("wiper-arm", 0.016, 0.80, 0.016,
                      px, py + 0.38, pz - front * 0.10, mats["trim"], parent)
        arm.rotation_euler = _rot_x_as_blender(-math.atan(FRONT_RAKE) * front)
        add_box("wiper-blade", 0.012, 0.58, 0.018,
                px + inward * 0.06, py + 0.72, pz - front * 0.16, mats["rubber"], parent)

    # Side cameras just behind the A-pillar.
    for sx in (-1.0, 1.0):
        x0 = sx * (HALF_W - 0.02)
        y0 = 2.05
        z0 = z_c - front * 0.12
        add_cyl("cam-stump", 0.028, 0.08, x0, y0, z0, "x", mats["trim"], parent, segs=10)
        x1 = sx * (HALF_W + 0.13)
        add_cyl("cam-arm", 0.016, 0.16, (x0 + x1) / 2.0, y0 - 0.02, z0 + front * 0.03,
                "x", mats["trim"], parent, segs=8)
        add_rounded_box("cam-pod", 0.07, 0.08, 0.11,
                        x1, y0 - 0.04, z0 + front * 0.05,
                        mats["trim"], parent, radius=0.015, seg=2)

    # Marker on the blue roof-edge, centre.
    path_b = _front_plan_path(front, z_tip, y=Y_ROOF - 0.08)
    bx, bz, bnx, bnz = min(path_b, key=lambda p: abs(p[0]))
    mx, my, mz = _front_point(bx, bz, bnx, bnz, Y_ROOF - 0.08, front, 0.02)
    add_cyl("brow-marker", 0.025, 0.03, mx, my, mz, "z", mats["lens"], parent, segs=10)
