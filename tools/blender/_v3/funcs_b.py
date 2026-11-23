def _cut_windscreen(body_obj, front, half, parent, mats) -> None:
    """Boolean a large wraparound Freedom windscreen and fill it with glass."""
    z_joint = front * (half - NOSE_LEN)
    outer = _windscreen_surface(front, z_joint, nu=24, nv=14, offset=0.04)
    inner = _windscreen_surface(front, z_joint, nu=24, nv=14, offset=-0.38)
    cbm = _grid_to_bmesh(outer, close_solid=True, inward_rows=inner)
    cutter_mesh = mesh_from_bm("ws-cutter", cbm)
    cbm.free()
    cutter = new_obj("ws-cutter", cutter_mesh, mats["trim"], parent=None)
    cutter.display_type = "WIRE"
    applied = False
    for solver in ("EXACT", "FAST"):
        mod = body_obj.modifiers.new("windscreen", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        try:
            mod.solver = solver
        except Exception:
            pass
        mod.object = cutter
        try:
            bpy.context.view_layer.objects.active = body_obj
            body_obj.select_set(True)
            with bpy.context.temp_override(object=body_obj, active_object=body_obj):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            applied = True
            print(f"  windscreen boolean ok ({solver})")
            break
        except Exception as exc:
            print(f"  windscreen boolean {solver} failed: {exc}")
            try:
                body_obj.modifiers.remove(mod)
            except Exception:
                pass
    bpy.data.objects.remove(cutter, do_unlink=True)
    try:
        bpy.data.meshes.remove(cutter_mesh)
    except Exception:
        pass

    # Glass sits just outside the opening.
    g_rows = _windscreen_surface(front, z_joint, nu=26, nv=16, offset=0.018)
    gbm = _grid_to_bmesh(g_rows, close_solid=False)
    glass_mesh = mesh_from_bm("windscreen-glass", gbm)
    gbm.free()
    new_obj("windscreen", glass_mesh, mats["glass"], parent)


def _add_door(parent, i, side, door_z, mats) -> None:
    tag = "L" if side < 0 else "R"
    cab = {0: "A", 4: "E"}.get(i, "M")
    x = side * (LRV_WIDTH / 2 - 0.04)
    y = 1.62
    group = new_empty(f"door-{cab}-{tag}", (x, y, door_z), parent)
    group.location = Vector(to_b(x, y, door_z))
    # Full-height black plug door with a two-pane window and central mullion.
    add_box("door-panel", 0.05, 2.64, 1.32, 0, 0, 0, mats["door"], group)
    add_box("door-seal", 0.02, 2.70, 1.38, side * -0.012, 0, 0, mats["trim"], group)
    gw, gh, gd = 0.025, 1.70, 0.50
    gap = 0.08
    add_box("door-glass-a", gw, gh, gd, side * 0.03, 0.38, -(gd + gap) / 2, mats["glass"], group)
    add_box("door-glass-b", gw, gh, gd, side * 0.03, 0.38, +(gd + gap) / 2, mats["glass"], group)
    add_box("door-mullion", 0.03, gh + 0.04, 0.06, side * 0.03, 0.38, 0, mats["trim"], group)
    group["side"] = int(side)
    group["baseX"] = float(x)
    group["baseZ"] = float(door_z)


def _add_bellows(parent, bel_z, mats) -> None:
    # Taller, slightly inset concertina with a visible roofline joint.
    bel_h = (Y_ROOF - Y_BOT) * 0.97
    bel_y = Y_BOT + 0.02 + bel_h / 2.0
    n_folds = 10
    span = 0.50
    for r in range(n_folds):
        t = r / (n_folds - 1)
        z = bel_z - span / 2.0 + t * span
        fat = 1.0 if r % 2 == 0 else 0.86
        add_rounded_box(f"bellows-{r}", LRV_WIDTH * 0.90 * fat, bel_h, 0.048,
                        0.0, bel_y, z, mats["rubber"], parent, radius=0.02, seg=1)
    add_box("bellows-roof-joint", LRV_WIDTH * 0.86, 0.06, 0.16,
            0.0, Y_ROOF - 0.02, bel_z, mats["trim"], parent)


def _add_swoosh(parent, front, half, z_joint, mats) -> None:
    """Blue A-pillar ribbon that follows the lower windscreen edge, as in the photos."""
    for sx in (-1.0, 1.0):
        pts = [
            # Start on the side, just under the roof lip — not at the roof corner.
            (sx * (HALF_W - 0.07), Y_ROOF - 0.16, z_joint + front * 0.06),
            (sx * (HALF_W - 0.08), 2.85, z_joint + front * 0.22),
            (sx * (HALF_W - 0.10), 2.20, z_joint + front * 0.48),
            (sx * (HALF_W - 0.16), 1.55, z_joint + front * 0.70),
            # Turn along the lower edge of the windscreen, taper toward the centre.
            (sx * (HALF_W * 0.72), 1.22, z_joint + front * 0.84),
            (sx * (HALF_W * 0.42), 1.17, z_joint + front * 0.90),
            (sx * 0.22, 1.15, z_joint + front * 0.93),
        ]
        curve_data = bpy.data.curves.new(f"swoosh-crv-{sx}", "CURVE")
        curve_data.dimensions = "3D"
        curve_data.bevel_depth = 0.032
        curve_data.bevel_resolution = 3
        curve_data.resolution_u = 16
        curve_data.bevel_factor_end = 0.92  # taper the last bit if supported
        try:
            curve_data.taper_object = None
        except Exception:
            pass
        spline = curve_data.splines.new("NURBS")
        spline.points.add(len(pts) - 1)
        for i, (x, y, z) in enumerate(pts):
            bx, by, bz = to_b(x, y, z)
            # Weight the last points down slightly so the ribbon thins toward the chin.
            w = 1.0 if i < len(pts) - 2 else 0.7
            spline.points[i].co = (bx, by, bz, w)
            try:
                spline.points[i].radius = 1.0 if i < 4 else max(0.35, 1.0 - 0.22 * (i - 3))
            except Exception:
                pass
        spline.use_endpoint_u = True
        spline.order_u = min(4, len(pts))
        obj = bpy.data.objects.new(f"swoosh-{sx}", curve_data)
        obj.data.materials.append(mats["swoosh"])
        obj.parent = parent
        bpy.context.collection.objects.link(obj)
        deg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(deg)
        mesh = bpy.data.meshes.new_from_object(ev)
        mesh_obj = bpy.data.objects.new(f"swoosh-{sx}", mesh)
        mesh_obj.data.materials.append(mats["swoosh"])
        mesh_obj.parent = parent
        bpy.context.collection.objects.link(mesh_obj)
        bpy.data.objects.remove(obj, do_unlink=True)
        mesh.shade_smooth()


def _add_wipers(parent, front, z_joint, mats) -> None:
    """Two windscreen wipers parked along the lower glass, as on 504B / 501B."""
    # Pivots sit on the belt, slightly left and right of centre, on the glass.
    for sx, ang in ((-0.42, 0.55), (0.42, -0.55)):
        y = 1.20
        z = z_joint + front * 0.86 * NOSE_LEN
        pivot = new_empty(f"wiper-pivot-{sx:.2f}", (sx, y, z), parent)
        # Arm, raked up the glass
        arm_len = 0.95
        arm = add_box("wiper-arm", 0.018, 0.018, arm_len, 0, 0, front * arm_len * 0.42,
                      mats["trim"], pivot)
        # Rotate in the plane of the (raked) glass: around X (rake) and a yaw around Y? 
        # Three.js: +X out the right. A rotation around Z swings the arm across the face
        # in the XY plane, then a small X tilt puts it on the glass.
        # Blender euler via _rot_x plus a Z yaw... set on the pivot in Blender space.
        # to_b: (x,y,z) -> (x, z, y). Rotation around Three X = Blender X.
        # Yaw around Three Y = Blender Z.
        pivot.rotation_euler = ( -0.32 * front, 0.0, ang if front > 0 else -ang )
        # Blade at the end of the arm
        add_box("wiper-blade", 0.012, 0.022, 0.55,
                0, 0.01, front * (arm_len * 0.78),
                mats["rubber"], pivot)


def _add_camera_arms(parent, front, z_joint, mats) -> None:
    """Side camera / mirror stalks just behind the A-pillar, both sides."""
    for sx in (-1.0, 1.0):
        x0 = sx * (HALF_W - 0.02)
        y0 = 1.95
        z0 = z_joint + front * 0.04
        # Stalk stubs out, slightly forward and down like the real pod.
        add_cyl("cam-stump", 0.028, 0.08, x0, y0, z0, "x", mats["trim"], parent, segs=10)
        x1 = sx * (HALF_W + 0.13)
        add_cyl("cam-arm", 0.016, 0.16, (x0 + x1) / 2.0, y0 - 0.02, z0 + front * 0.04,
                "x", mats["trim"], parent, segs=8)
        add_rounded_box("cam-pod", 0.07, 0.08, 0.11,
                        x1, y0 - 0.04, z0 + front * 0.06,
                        mats["trim"], parent, radius=0.015, seg=2)


def _add_chin_valance(parent, front, half, z_joint, mats, suffix: str) -> None:
    """Black lower-chin mask with circular lamps, chrome strip, and chin number."""
    # A shallow wraparound band between the white bumper and the glass belt.
    y0, y1 = 0.72, 1.18
    nu, nv = 20, 5
    W = HALF_W * 0.72
    r_plan = 1.55
    s0, s1 = 0.90, 0.86
    rows = []
    for j in range(nv + 1):
        v = j / nv
        y = y0 + (y1 - y0) * v
        s = s0 + (s1 - s0) * v
        row = []
        for i in range(nu + 1):
            us = (i / nu) * 2.0 - 1.0
            x = us * W
            wrap = -(x * x) / (2.0 * r_plan)
            z = z_joint + front * (s * NOSE_LEN + wrap + 0.03)
            row.append((x, y, z))
        rows.append(row)
    # Slightly thicker solid
    inward = []
    for j, row in enumerate(rows):
        inward.append([(x, y, z - front * 0.08) for (x, y, z) in row])
    bm = _grid_to_bmesh(rows, close_solid=True, inward_rows=inward)
    mesh = mesh_from_bm("chin-valance", bm)
    bm.free()
    new_obj("chin-valance", mesh, mats["valance"], parent)

    # Horizontal chrome trim across the valance
    add_cyl("chin-trim", 0.012, 1.55, 0.0, 0.88, z_joint + front * 0.915 * NOSE_LEN,
            "x", mats["chrome"], parent, segs=10)

    # Circular lamp housings in the valance (real Freedom: low, wide, in the black mask).
    y_lamp = 0.92
    z_lamp = z_joint + front * 0.93 * NOSE_LEN
    x_lamp = 0.70
    for sx, tag in ((-1, "L"), (1, "R")):
        aname = f"lampAnchor-head-{tag}" if front > 0 else f"lampAnchor-tail-{tag}"
        new_empty(aname, (sx * x_lamp, y_lamp, z_lamp), parent=parent,
                  rot_z=(math.pi if front < 0 else 0.0))
        add_cyl(f"lamp-ring-{tag}", 0.12, 0.03,
                sx * x_lamp, y_lamp, z_lamp + front * 0.01,
                "z", mats["chrome"], parent, segs=20)
        add_cyl(f"lamp-bucket-{tag}", 0.10, 0.06,
                sx * x_lamp, y_lamp, z_lamp - front * 0.02,
                "z", mats["valance"], parent, segs=16)
        add_cyl(f"lamp-lens-{tag}", 0.085, 0.025,
                sx * x_lamp, y_lamp, z_lamp + front * 0.03,
                "z", mats["lens"], parent, segs=20)

    # Fleet number on the black valance (no manufacturer mark).
    w, h = 512, 160
    px = _new_pixels(w, h, (0.04, 0.04, 0.045))
    text = f"{FLEET_NO}{suffix}"
    # _draw_text treats (u,v) as the left-middle; centre a 4-glyph 5x7 string.
    scale = 12
    tw = (len(text) * 6 - 1) * scale
    u = max(0.02, (w - tw) / 2.0 / w)
    _draw_text(px, w, h, text, u, 0.50, scale, (0.93, 0.93, 0.94))
    img = bpy.data.images.new(f"chin-num-{suffix}", width=w, height=h, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(px)
    img.pack()
    num_mat = make_mat(f"chinNum{suffix}", (0.04, 0.04, 0.045), 0.15, 0.45, image=img)
    add_box("chin-number", 0.70, 0.16, 0.01,
            0.0, 0.96, z_joint + front * 0.945 * NOSE_LEN,
            num_mat, parent)


def build_truck(kind: str, mats) -> bpy.types.Object:
    root = new_empty(kind, (0, 0, 0))
    add_rounded_box("truck-frame", 1.70, 0.28, 2.35,
                    0.0, 0.38, 0.0, mats["bogie"], root, radius=0.04, seg=2)
    for sx in (-1.0, 1.0):
        add_box("sideframe", 0.08, 0.38, 2.55, sx * 1.02, 0.36, 0.0, mats["bogie"], root)
        # Smooth dark valance that hides the wheels from the side, flush with the body.
        add_rounded_box("bogie-skirt", 0.07, 0.46, 2.60,
                        sx * (HALF_W - 0.05), 0.36, 0.0,
                        mats["valance"], root, radius=0.04, seg=3)
    for zz in (-0.925, 0.925):
        for xx in (-0.72, 0.72):
            add_cyl("wheel", 0.33, 0.12, xx, 0.33, zz, "x", mats["bogie"], root, segs=20)
            add_cyl("flange", 0.36, 0.03, xx + (0.07 if xx > 0 else -0.07), 0.33, zz,
                    "x", mats["bogie"], root, segs=20)
    # Front/rear apron under the frame
    for zz in (-1.22, 1.22):
        add_rounded_box("bogie-apron", 2.40, 0.22, 0.16,
                        0.0, 0.28, zz, mats["valance"], root, radius=0.04, seg=2)
    return root
