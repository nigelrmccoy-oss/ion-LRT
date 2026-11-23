def build_module(i: int, mats: dict) -> bpy.types.Object:
    spec = MODULES[i]
    name = f"module-{spec['name']}"
    root = new_empty(name, (0, 0, 0))
    length = spec["len"]
    half = length / 2.0
    is_cab = i in (0, len(MODULES) - 1)
    front = 1 if i == 0 else (-1 if i == len(MODULES) - 1 else 0)
    body_mat = mats["cabA"] if i == 0 else mats["cabE"] if i == len(MODULES) - 1 else mats["mid"]

    def u_at(z: float) -> float:
        if front == -1:
            return (half - z) / length
        return (z - (-half)) / length

    z_rear, z_front = -half, half
    body_z0 = (-half + NOSE_LEN) if front == -1 else z_rear
    body_z1 = (half - NOSE_LEN) if front == 1 else z_front

    base = body_profile()
    rings: list[dict] = []
    if front == 0:
        nseg = 8 if i != 2 else 5
        for k in range(nseg + 1):
            t = k / nseg
            z = z_rear + (z_front - z_rear) * t
            rings.append({"pts": base, "z": z, "u": u_at(z)})
        cap_start = cap_end = True
    else:
        nseg = 6
        if front == 1:
            for k in range(nseg):
                t = k / nseg
                z = z_rear + (body_z1 - z_rear) * t
                rings.append({"pts": base, "z": z, "u": u_at(z)})
            nose, _z_joint = cab_nose_stations(front, half, NOSE_LEN, u_at)
            rings.extend(nose)
        else:
            nose, _z_joint = cab_nose_stations(front, half, NOSE_LEN, u_at)
            body_rings = []
            for k in range(nseg):
                t = k / nseg
                z = z_front + (body_z0 - z_front) * t
                body_rings.append({"pts": base, "z": z, "u": u_at(z)})
            rings = body_rings + nose
        cap_start = True
        cap_end = True

    bm = loft_shell(rings, cap_start, cap_end)

    # Recessed door pockets (not on the centre module). Cab doors sit near the
    # rear articulation, with only a short logo panel after them.
    door_z = 0.0 if not is_cab else (-1.65 if i == 0 else 1.65)
    door_half = 0.68
    if i != 2:
        y0, y1 = 0.22, 3.05
        for side in (-1.0, 1.0):
            recess_door_region(bm, side, door_z, door_half, y0, y1, depth=0.10)

    # Side-window openings: taller glass, higher on the body, so the white belt
    # below them matches the 514 side photo. C is two bays, no door.
    win_h = 1.40
    win_y = 2.20
    panes: list[tuple[float, float]] = []  # (z, len)
    if is_cab:
        z_a = (half - NOSE_LEN - 0.12) if i == 0 else -(half - NOSE_LEN - 0.12)
        z_door_front = door_z + (door_half if i == 0 else -door_half)
        mid = (z_a + z_door_front) / 2.0
        ln = abs(z_a - z_door_front) - 0.10
        if ln > 0.4:
            panes.append((mid, ln))
    elif i != 2:
        span = (body_z1 - body_z0) / 2.0 - door_half - 0.15
        if span > 0.4:
            panes.append((-door_half - 0.12 - span / 2.0, span))
            panes.append((door_half + 0.12 + span / 2.0, span))
    else:
        panes.append((-0.78, 1.20))
        panes.append((0.78, 1.20))

    glass_bms: list[bmesh.types.BMesh] = []

    def in_pane(x, y, z, pz, plen, side_sign):
        if x * side_sign <= 0:
            return False
        if abs(x) < HALF_W - 0.18:
            return False
        if abs(y - win_y) > win_h * 0.48:
            return False
        if abs(z - pz) > plen * 0.48:
            return False
        return True

    for pz, plen in panes:
        for side in (-1.0, 1.0):
            faces = collect_faces(bm, lambda x, y, z, pz=pz, plen=plen, side=side: in_pane(x, y, z, pz, plen, side))
            g = extract_faces_as_glass(bm, faces, bulge=0.0, offset=0.016)
            if g is not None and g.faces:
                glass_bms.append(g)
            elif g is not None:
                g.free()

    body_mesh = mesh_from_bm(f"{name}-body", bm)
    bm.free()
    body_obj = new_obj("body", body_mesh, body_mat, root)
    if is_cab:
        _cut_windscreen(body_obj, front, half, root, mats)
    polish_shell(body_obj, bevel_width=0.012, bevel_seg=2)

    if glass_bms:
        gbm = bmesh.new()
        for src in glass_bms:
            verts_map = {}
            uv_s = src.loops.layers.uv.get("UVMap")
            uv_d = gbm.loops.layers.uv.get("UVMap") or gbm.loops.layers.uv.new("UVMap")
            for v in src.verts:
                verts_map[v] = gbm.verts.new(v.co)
            gbm.verts.ensure_lookup_table()
            for f in src.faces:
                try:
                    nf = gbm.faces.new([verts_map[v] for v in f.verts])
                except ValueError:
                    continue
                if uv_s:
                    for ls, ld in zip(f.loops, nf.loops):
                        ld[uv_d].uv = ls[uv_s].uv.copy()
            src.free()
        glass_mesh = mesh_from_bm(f"{name}-windows", gbm)
        gbm.free()
        new_obj("windows", glass_mesh, mats["glass"], root)

    # Thin black pillars / frames around each side pane
    for pz, plen in panes:
        for side in (-1.0, 1.0):
            add_box(f"frame-{i}-{side}-{pz:.2f}", 0.022, win_h + 0.06, plen + 0.06,
                    side * (HALF_W + 0.005), win_y, pz, mats["trim"], root)

    # Roof equipment: long, low, rounded-rectangular grey HVAC — not mushroom caps.
    z_mid = (body_z0 + body_z1) / 2.0 if front != 0 else 0.0
    if i != 2:
        pod_len = min(3.2, max(1.3, (body_z1 - body_z0) * 0.70))
        add_rounded_box("hvac", 1.36, 0.16, pod_len,
                        0.0, Y_ROOF + 0.10, z_mid, mats["fairing"], root, radius=0.08, seg=4)
        add_rounded_box("hvac-aux", 0.85, 0.12, max(0.7, pod_len * 0.35),
                        0.0, Y_ROOF + 0.08, z_mid - pod_len * 0.42,
                        mats["fairing"], root, radius=0.05, seg=3)
        add_cyl("antenna", 0.012, 0.28, -0.40, Y_ROOF + 0.28, z_mid + pod_len * 0.20,
                "y", mats["trim"], root, segs=8)
    else:
        add_rounded_box("panto-well", LRV_WIDTH * 0.50, 0.10, 1.8,
                        0.0, Y_ROOF + 0.05, 0.0, mats["fairing"], root, radius=0.05, seg=3)
        add_rounded_box("roof-box-c", 0.70, 0.12, 0.80,
                        0.0, Y_ROOF + 0.10, -1.15, mats["fairing"], root, radius=0.05, seg=3)

    if is_cab:
        z_joint = front * (half - NOSE_LEN)
        suffix = "A" if i == 0 else "B"
        # Dest is an LED matrix in the upper windscreen, not a box on the brow.
        y_dest = Y_ROOF - 0.42
        z_dest = z_joint + front * 0.42 * NOSE_LEN
        dest = add_box(f"destSign-{'A' if i == 0 else 'E'}", 1.35, 0.16, 0.04,
                       0.0, y_dest, z_dest, mats["dest"], root)
        dest.name = f"destSign-{'A' if i == 0 else 'E'}"
        dest.rotation_euler = _rot_x_as_blender(-0.38 if front > 0 else 0.38)

        _add_chin_valance(root, front, half, z_joint, mats, suffix)
        _add_wipers(root, front, z_joint, mats)
        _add_camera_arms(root, front, z_joint, mats)
        _add_cab_interior(root, front, half, z_joint, mats)
        _add_swoosh(root, front, half, z_joint, mats)

        # Marker light at the brow centre (visible on 504B).
        add_cyl("brow-marker", 0.025, 0.03,
                0.0, Y_ROOF - 0.18, z_joint + front * 0.36 * NOSE_LEN,
                "z", mats["lens"], root, segs=10)

    if i != 2:
        for side in (-1, 1):
            _add_door(root, i, side, door_z, mats)

    if i < len(MODULES) - 1:
        _add_bellows(root, -length / 2.0, mats)

    if i == 2:
        _add_pantograph(root, mats)

    add_box("floor-liner", LRV_WIDTH * 0.84, 0.03, max(0.4, (body_z1 - body_z0) - 0.1),
            0.0, LRV_FLOOR + 0.04, (body_z0 + body_z1) / 2.0, mats["interior"], root)
    add_box("ceiling-liner", LRV_WIDTH * 0.70, 0.03, max(0.4, (body_z1 - body_z0) - 0.1),
            0.0, Y_ROOF - 0.18, (body_z0 + body_z1) / 2.0, mats["interior"], root)

    return root
