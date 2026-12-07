"""Recess and hole detection and filling utilities."""

from __future__ import annotations

from typing import Any

import FreeCAD
import Part

from freecad.tnuts_workbench.core.shape_utils import find_face_at_point
from freecad.tnuts_workbench.core.utils import to_vector
from freecad.tnuts_workbench.models import RecessSpec


def _edge_key(e: Any) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    """Generates a stable, sorted coordinate tuple key for an edge."""
    v = getattr(e, "Vertexes", [])
    if len(v) >= 2:
        p1 = (round(v[0].Point.x, 2), round(v[0].Point.y, 2), round(v[0].Point.z, 2))
        p2 = (round(v[1].Point.x, 2), round(v[1].Point.y, 2), round(v[1].Point.z, 2))
        return tuple(sorted([p1, p2]))  # type: ignore[return-value]
    if len(v) == 1:
        p1 = (round(v[0].Point.x, 2), round(v[0].Point.y, 2), round(v[0].Point.z, 2))
        c = getattr(e, "CenterOfMass", v[0].Point)
        p2 = (round(c.x, 2), round(c.y, 2), round(c.z, 2))
        return tuple(sorted([p1, p2]))  # type: ignore[return-value]
    return None


def get_ordered_wire_points(wire: Part.Wire) -> list[FreeCAD.Vector]:
    """
    Extracts wire vertices sequentially in connected loop order from wire edges.
    Guarantees a closed polygon without self-intersecting segments.
    """
    edges = list(getattr(wire, "Edges", []))
    if not edges:
        return []
    pts: list[FreeCAD.Vector] = []
    curr_e = edges.pop(0)
    pts.append(curr_e.Vertexes[0].Point)
    next_pt = curr_e.Vertexes[1].Point
    pts.append(next_pt)
    while edges:
        found = False
        for i, e in enumerate(edges):
            p_a = e.Vertexes[0].Point
            p_b = e.Vertexes[1].Point
            if (p_a - next_pt).Length < 1e-3:
                next_pt = p_b
                pts.append(next_pt)
                edges.pop(i)
                found = True
                break
            if (p_b - next_pt).Length < 1e-3:
                next_pt = p_a
                pts.append(next_pt)
                edges.pop(i)
                found = True
                break
        if not found:
            break
    if len(pts) >= 2 and (pts[0] - pts[-1]).Length < 1e-3:
        pts.pop()
    return pts


def _measure_hole_depth_by_section(
    shape: Part.Shape,
    center_pt: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    back_center: FreeCAD.Vector,
) -> tuple[float | None, bool]:
    """
    Casts a ray from `center_pt` along `-normal` to find the floor of a blind recess.
    Returns (depth, is_through):
      - (floor_depth, False) if the ray hits a floor below `back_center`.
      - (None, True) if the ray passes through without hitting a floor.
    """
    try:
        max_dist = max(shape.BoundBox.DiagonalLength + 20.0, 100.0)
        p_start = center_pt + normal * 0.5
        p_end = center_pt - normal * max_dist
        line = Part.LineSegment(p_start, p_end).toShape()
        sec = shape.section(line)
        depths = []
        for v in sec.Vertexes:
            d = (back_center - v.Point).dot(normal)
            if d > 0.1:
                depths.append(d)
        if depths:
            return float(min(depths)), False
        return None, True
    except Exception:
        return None, False


def _detect_brep_circular_edge(
    shape: Part.Shape,
    click_pnt: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    back_center: FreeCAD.Vector,
    search_r: float,
) -> RecessSpec | None:
    if not hasattr(shape, "Edges"):
        return None
    best_edge = None
    min_ed = float("inf")
    for e in shape.Edges:
        if hasattr(e, "Curve") and hasattr(e.Curve, "Radius"):
            c_norm = getattr(e.Curve, "Axis", normal)
            if abs(abs(c_norm.dot(normal)) - 1.0) < 0.15:
                d = (e.CenterOfMass - click_pnt).Length
                if d <= search_r and d < min_ed:
                    min_ed = d
                    best_edge = e

    if best_edge is None:
        return None

    r = float(best_edge.Curve.Radius)
    c_center = best_edge.Curve.Center
    c_proj = c_center - normal * ((c_center - back_center).dot(normal))

    # Find matching coaxial cylindrical face to get axial depth
    cyl_depth: float | None = None
    if hasattr(shape, "Faces"):
        for f in shape.Faces:
            if hasattr(f, "Surface") and type(f.Surface).__name__ == "Cylinder":
                c_axis = f.Surface.Axis.normalize()
                if abs(abs(c_axis.dot(normal)) - 1.0) < 0.15 and abs(f.Surface.Radius - r) < 0.2:
                    f_proj = f.Surface.Center - normal * ((f.Surface.Center - back_center).dot(normal))
                    if (f_proj - c_proj).Length < 0.5 and f.Vertexes:
                        projs = [(back_center - v.Point).dot(normal) for v in f.Vertexes]
                        d_max = max(projs)
                        if d_max > 0.1 and (cyl_depth is None or d_max < cyl_depth):
                            cyl_depth = float(d_max)

    floor_depth, is_through = _measure_hole_depth_by_section(
        shape, c_proj, normal, back_center
    )
    if floor_depth is not None:
        depth = floor_depth
        through = False
    elif cyl_depth is not None:
        depth = cyl_depth
        through = is_through
    else:
        depth = abs((c_center - back_center).dot(normal))
        if depth < 0.1:
            depth = 5.0
        through = False

    return RecessSpec(
        center=(float(c_proj.x), float(c_proj.y), float(c_proj.z)),
        diameter=round(r * 2.0, 2),
        radius=round(r, 2),
        depth=round(float(depth), 2),
        shape_type="cylinder",
        through=through,
    )


def _detect_brep_cylinder_face(
    shape: Part.Shape,
    click_pnt: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    back_center: FreeCAD.Vector,
    search_r: float,
) -> RecessSpec | None:
    if not hasattr(shape, "Faces"):
        return None
    for f in shape.Faces:
        if hasattr(f, "Surface") and type(f.Surface).__name__ == "Cylinder":
            c_axis = f.Surface.Axis.normalize()
            if abs(abs(c_axis.dot(normal)) - 1.0) < 0.15:
                d = (f.CenterOfMass - click_pnt).Length
                if d <= search_r:
                    r = float(f.Surface.Radius)
                    c_center = f.Surface.Center
                    c_proj = c_center - normal * ((c_center - back_center).dot(normal))
                    projs = (
                        [(back_center - v.Point).dot(normal) for v in f.Vertexes]
                        if f.Vertexes
                        else []
                    )
                    cyl_depth = max(projs) if projs else 0.0
                    floor_depth, is_through = _measure_hole_depth_by_section(
                        shape, c_proj, normal, back_center
                    )
                    if floor_depth is not None:
                        depth = floor_depth
                        through = False
                    elif cyl_depth > 0.1:
                        depth = cyl_depth
                        through = is_through
                    else:
                        depth = 5.0
                        through = False
                    return RecessSpec(
                        center=(float(c_proj.x), float(c_proj.y), float(c_proj.z)),
                        diameter=round(r * 2.0, 2),
                        radius=round(r, 2),
                        depth=round(float(depth), 2),
                        shape_type="cylinder",
                        through=through,
                    )
    return None


def _extract_boundary_wire_points(
    wire: Part.Wire,
) -> list[tuple[float, float, float]]:
    ordered_pts = get_ordered_wire_points(wire)
    return [(float(v.x), float(v.y), float(v.z)) for v in ordered_pts]


def _detect_mesh_cavity(
    shape: Part.Shape,
    click_pnt: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    back_center: FreeCAD.Vector,
    clicked_face: Any,
    search_r: float,
) -> RecessSpec | None:
    f_click, f_idx, _ = find_face_at_point(shape, click_pnt)

    if f_click is None and clicked_face and hasattr(shape, "Faces"):
        sub_str = str(clicked_face).strip()
        if sub_str.startswith("Face"):
            try:
                idx = int(sub_str[4:]) - 1
                if 0 <= idx < len(shape.Faces):
                    f_click = shape.Faces[idx]
                    f_idx = idx
            except Exception:
                pass

    if f_click is None and hasattr(shape, "Faces") and shape.Faces:
        f_click = shape.Faces[0]
        f_idx = 0

    shape_faces = getattr(shape, "Faces", [])
    if f_click is None or len(shape_faces) <= 1:
        return None

    cutoff_sq = (search_r + 15.0) ** 2
    norm_cache: dict[int, FreeCAD.Vector] = {}
    com_cache: dict[int, FreeCAD.Vector] = {}
    edge_to_faces: dict[Any, tuple[Any, list[int]]] = {}

    def get_norm(idx: int) -> FreeCAD.Vector:
        if idx not in norm_cache:
            try:
                norm_cache[idx] = shape_faces[idx].normalAt(0.0, 0.0)
            except Exception:
                norm_cache[idx] = FreeCAD.Vector(0.0, 0.0, 1.0)
        return norm_cache[idx]

    for i, f in enumerate(shape_faces):
        c = f.CenterOfMass
        dx = c.x - click_pnt.x
        dy = c.y - click_pnt.y
        dz = c.z - click_pnt.z
        if (dx * dx + dy * dy + dz * dz) <= cutoff_sq:
            com_cache[i] = c
            for e in f.Edges:
                k = _edge_key(e)
                if k is not None:
                    if k not in edge_to_faces:
                        edge_to_faces[k] = (e, [])
                    edge_to_faces[k][1].append(i)

    face_neighbors: dict[int, list[int]] = {}
    for _, f_ids in edge_to_faces.values():
        if len(f_ids) >= 2:
            for i in f_ids:
                nbrs = face_neighbors.setdefault(i, [])
                for j in f_ids:
                    if i != j:
                        nbrs.append(j)

    f_norm = get_norm(f_idx)
    is_parallel = abs(abs(f_norm.dot(normal)) - 1.0) < 0.15
    dist_from_back = (back_center - com_cache.get(f_idx, f_click.CenterOfMass)).dot(normal)

    target_floor_faces: list[Part.Face] = []
    floor_depth = 5.0
    extrude_dir = normal

    # Case A: Clicked on a recessed floor face (depth > 0.3mm below back plane)
    if is_parallel and dist_from_back > 0.3:
        floor_depth = dist_from_back
        floor_proj = com_cache.get(f_idx, f_click.CenterOfMass).dot(normal)
        visited = {f_idx}
        queue = [f_idx]
        while queue:
            curr = queue.pop(0)
            target_floor_faces.append(shape_faces[curr])
            for nbr in face_neighbors.get(curr, []):
                if nbr not in visited:
                    visited.add(nbr)
                    fn = get_norm(nbr)
                    if fn and abs(abs(fn.dot(normal)) - 1.0) < 0.15:
                        if abs(com_cache[nbr].dot(normal) - floor_proj) < 0.25:
                            queue.append(nbr)
        extrude_dir = normal

    # Case B: Clicked on a side wall / chamfer face inside a cavity
    elif not is_parallel:
        visited = {f_idx}
        queue = [f_idx]
        cavity_faces: list[int] = []
        while queue:
            curr = queue.pop(0)
            cavity_faces.append(curr)
            for nbr in face_neighbors.get(curr, []):
                if nbr not in visited:
                    visited.add(nbr)
                    fn = get_norm(nbr)
                    if fn:
                        on_back = (fn.dot(normal) > 0.85) and (
                            (back_center - com_cache[nbr]).dot(normal) < 0.2
                        )
                        if not on_back:
                            queue.append(nbr)

        floors_by_depth: dict[float, list[Part.Face]] = {}
        for c_idx in cavity_faces:
            fn = get_norm(c_idx)
            if fn and abs(abs(fn.dot(normal)) - 1.0) < 0.15:
                d = round((back_center - com_cache[c_idx]).dot(normal), 1)
                if d > 0.3:
                    floors_by_depth.setdefault(d, []).append(shape_faces[c_idx])

        if floors_by_depth:
            floor_depth = sorted(floors_by_depth.keys())[0]
            target_floor_faces = floors_by_depth[floor_depth]
            extrude_dir = normal

    # Case C: Clicked on the back plane near a hole / recess rim
    elif is_parallel and abs(dist_from_back) <= 0.3:
        rim_edges = []
        for edge_obj, f_indices in edge_to_faces.values():
            if len(f_indices) >= 2:
                n1 = get_norm(f_indices[0])
                n2 = get_norm(f_indices[1])
                c1 = com_cache.get(f_indices[0])
                c2 = com_cache.get(f_indices[1])
                if n1 and n2 and c1 and c2:
                    on_b1 = (n1.dot(normal) > 0.85) and ((back_center - c1).dot(normal) < 0.2)
                    on_b2 = (n2.dot(normal) > 0.85) and ((back_center - c2).dot(normal) < 0.2)
                    if on_b1 != on_b2:
                        rim_edges.append(edge_obj)
        if rim_edges:
            try:
                comp = Part.Compound(rim_edges)
                wires = comp.connectEdgesToWires()
                closed_wires = [w for w in wires.Wires if w.isClosed()]
                if closed_wires:
                    best_w = min(
                        closed_wires, key=lambda w: (w.BoundBox.Center - click_pnt).Length
                    )
                    bb = best_w.BoundBox
                    dia = max(bb.XLength, bb.YLength, bb.ZLength)
                    c = bb.Center
                    w_pts = _extract_boundary_wire_points(best_w)
                    floor_depth, is_through = _measure_hole_depth_by_section(
                        shape, c, normal, back_center
                    )
                    if floor_depth is not None:
                        rim_depth = floor_depth
                        rim_through = False
                    else:
                        local_depths = [
                            (back_center - v.Point).dot(normal)
                            for v in shape.Vertexes
                            if (v.Point - c).Length <= max(dia, 10.0)
                            and (back_center - v.Point).dot(normal) > 0.1
                        ]
                        rim_depth = max(local_depths) if local_depths else 5.0
                        rim_through = is_through
                    return RecessSpec(
                        center=(float(c.x), float(c.y), float(c.z)),
                        diameter=round(float(dia), 2),
                        radius=round(float(dia / 2.0), 2),
                        depth=round(float(rim_depth), 2),
                        shape_type=f"polygon ({len(w_pts)}-sided)",
                        through=rim_through,
                        wire_points=w_pts,
                        extrude_vector=(
                            float(-normal.x * rim_depth),
                            float(-normal.y * rim_depth),
                            float(-normal.z * rim_depth),
                        ),
                    )
            except Exception:
                pass

    if target_floor_faces:
        b_map: dict[Any, tuple[int, Any]] = {}
        for f in target_floor_faces:
            for e in f.Edges:
                k = _edge_key(e)
                if k is not None:
                    if k in b_map:
                        b_map[k] = (b_map[k][0] + 1, e)
                    else:
                        b_map[k] = (1, e)
        b_edges = [item[1] for item in b_map.values() if item[0] == 1]
        if b_edges:
            try:
                comp = Part.Compound(b_edges)
                wires = comp.connectEdgesToWires()
                closed_wires = [w for w in wires.Wires if w.isClosed()]
                if closed_wires:
                    outer_wire = sorted(
                        closed_wires, key=lambda w: w.BoundBox.DiagonalLength, reverse=True
                    )[0]
                    bb = outer_wire.BoundBox
                    dia = max(bb.XLength, bb.YLength, bb.ZLength)
                    c = bb.Center
                    c_proj = c + normal * floor_depth
                    w_pts = _extract_boundary_wire_points(outer_wire)
                    return RecessSpec(
                        center=(float(c_proj.x), float(c_proj.y), float(c_proj.z)),
                        diameter=round(float(dia), 2),
                        radius=round(float(dia / 2.0), 2),
                        depth=round(float(floor_depth), 2),
                        shape_type=f"polygon ({len(w_pts)}-sided)",
                        wire_points=w_pts,
                        extrude_vector=(
                            float(extrude_dir.x * floor_depth),
                            float(extrude_dir.y * floor_depth),
                            float(extrude_dir.z * floor_depth),
                        ),
                    )
            except Exception:
                pass
    return None


def _detect_vertex_fallback(
    shape: Part.Shape,
    click_pnt: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    back_center: FreeCAD.Vector,
    search_r: float,
) -> RecessSpec:
    nearby_pts: list[FreeCAD.Vector] = []
    if hasattr(shape, "Vertexes"):
        for v in shape.Vertexes:
            pt = v.Point
            if (pt - click_pnt).Length <= search_r:
                nearby_pts.append(pt)

    if not nearby_pts:
        p_proj = click_pnt - normal * ((click_pnt - back_center).dot(normal))
        return RecessSpec(
            center=(float(p_proj.x), float(p_proj.y), float(p_proj.z)),
            diameter=6.0,
            radius=3.0,
            depth=5.0,
            shape_type="cylinder",
        )

    cavity_pts = [p for p in nearby_pts if (p - back_center).dot(normal) < 0.05]
    if cavity_pts:
        depths = [-(p - back_center).dot(normal) for p in cavity_pts]
        depth = max(depths)
        pts_to_fit = cavity_pts
    else:
        pts_to_fit = nearby_pts
        depth = 5.0

    if depth < 0.1:
        depth = 5.0

    if abs(normal.z) < 0.85:
        ref = FreeCAD.Vector(0.0, 0.0, 1.0)
    else:
        ref = FreeCAD.Vector(0.0, 1.0, 0.0)
    u_axis = normal.cross(ref).normalize()
    v_axis = normal.cross(u_axis).normalize()

    u_coords = [(p - back_center).dot(u_axis) for p in pts_to_fit]
    v_coords = [(p - back_center).dot(v_axis) for p in pts_to_fit]

    u_min, u_max = min(u_coords), max(u_coords)
    v_min, v_max = min(v_coords), max(v_coords)

    u_center = (u_min + u_max) / 2.0
    v_center = (v_min + v_max) / 2.0

    center_pnt = back_center + u_axis * u_center + v_axis * v_center
    dia = max(u_max - u_min, v_max - v_min)
    if dia < 0.5:
        dia = 6.0

    return RecessSpec(
        center=(float(center_pnt.x), float(center_pnt.y), float(center_pnt.z)),
        diameter=round(float(dia), 2),
        radius=round(float(dia / 2.0), 2),
        depth=round(float(depth), 2),
        shape_type="cylinder",
    )


def detect_recess_or_hole(
    shape: Part.Shape,
    click_pnt: Any,
    normal: Any,
    back_center: Any,
    clicked_face: Any = None,
    search_radius: float = 30.0,
) -> dict[str, Any]:
    """
    Detects the geometry of a recess, hole, or cavity near click_pnt.
    Returns a dictionary representation of RecessSpec.
    """
    vec_click = to_vector(click_pnt)
    vec_normal = to_vector(normal)
    vec_back = to_vector(back_center)
    if vec_click is None or vec_normal is None or vec_back is None:
        return RecessSpec(
            center=(0.0, 0.0, 0.0),
            diameter=6.0,
            radius=3.0,
            depth=5.0,
            shape_type="cylinder",
        ).to_dict()

    vec_normal = vec_normal.normalize()
    search_r = max(5.0, float(search_radius))

    spec = _detect_brep_circular_edge(shape, vec_click, vec_normal, vec_back, search_r)
    if spec is not None:
        return spec.to_dict()

    spec = _detect_brep_cylinder_face(shape, vec_click, vec_normal, vec_back, search_r)
    if spec is not None:
        return spec.to_dict()

    spec = _detect_mesh_cavity(
        shape, vec_click, vec_normal, vec_back, clicked_face, search_r
    )
    if spec is not None:
        return spec.to_dict()

    return _detect_vertex_fallback(
        shape, vec_click, vec_normal, vec_back, search_r
    ).to_dict()


def fill_selected_recesses(
    base_shape: Part.Shape,
    normal: FreeCAD.Vector,
    back_center: FreeCAD.Vector,
    fills_list: list[RecessSpec | dict[str, Any]],
) -> Part.Shape:
    """
    Fills specific user-selected recesses or holes by generating solid plugs
    and fusing them cleanly into base_shape, leveled flush with the back plane.
    """
    if not fills_list:
        return base_shape

    normal = normal.normalize()
    diag = max(base_shape.BoundBox.DiagonalLength * 1.5, 50.0)

    plugs_to_fuse: list[Part.Shape] = []
    for raw_item in fills_list:
        spec = (
            raw_item
            if isinstance(raw_item, RecessSpec)
            else RecessSpec.from_dict(raw_item)
        )
        try:
            plug = None
            through = spec.through
            depth = spec.depth
            plug_depth = diag if (through or depth <= 0.0) else depth

            if spec.wire_points and len(spec.wire_points) >= 3:
                try:
                    pts = [FreeCAD.Vector(p[0], p[1], p[2]) for p in spec.wire_points]
                    if (pts[0] - pts[-1]).Length > 1e-3:
                        pts.append(pts[0])
                    poly = Part.makePolygon(pts)
                    f_poly = Part.Face(poly)

                    wire_center = f_poly.CenterOfMass
                    dist_to_back = (back_center - wire_center).dot(normal)
                    if dist_to_back > 0.3 and not through:
                        ext_dir = normal
                    else:
                        ext_dir = -normal

                    if spec.extrude_vector is not None and not through:
                        raw_v = FreeCAD.Vector(*spec.extrude_vector)
                        if raw_v.Length > 1e-3:
                            ext_dir = raw_v.normalize()

                    ext_vec = ext_dir * plug_depth

                    try:
                        if f_poly.normalAt(0.0, 0.0).dot(ext_vec) < 0:
                            pts.reverse()
                            poly = Part.makePolygon(pts)
                            f_poly = Part.Face(poly)
                    except Exception:
                        pass

                    plug_ext = f_poly.extrude(ext_vec)
                    if plug_ext.Solids:
                        plug = plug_ext.Solids[0]
                    elif plug_ext.Shells:
                        plug = Part.Solid(plug_ext.Shells[0])
                    else:
                        plug = plug_ext
                except Exception as ex_poly:
                    FreeCAD.Console.PrintWarning(
                        f"StlBackGrid: Extruding polygon wire failed ({ex_poly}), using cylinder\n"
                    )
                    plug = None

            if plug is None or plug.isNull() or not plug.isValid():
                r = max(0.05, spec.diameter / 2.0)
                center = FreeCAD.Vector(*spec.center)
                c_proj = center - normal * ((center - back_center).dot(normal))
                plug = Part.makeCylinder(r, plug_depth, c_proj, -normal)

            if plug and not plug.isNull() and plug.isValid():
                plugs_to_fuse.append(plug)
        except Exception as e:
            FreeCAD.Console.PrintWarning(
                f"StlBackGrid: Failed to fill recess at {spec} ({e})\n"
            )

    if plugs_to_fuse:
        fused_ok = False
        if len(plugs_to_fuse) > 1:
            try:
                fused = base_shape.fuse(Part.Compound(plugs_to_fuse), 0.05)
                if fused and fused.isValid() and getattr(fused, "Volume", 0) > 1e-6:
                    base_shape = fused
                    fused_ok = True
            except Exception:
                fused_ok = False
        if not fused_ok:
            for plug in plugs_to_fuse:
                fused = None
                try:
                    fused = base_shape.fuse(plug, 0.05)
                except Exception:
                    try:
                        fused = base_shape.fuse(plug)
                    except Exception:
                        pass
                if fused and fused.isValid() and getattr(fused, "Volume", 0) > 1e-6:
                    base_shape = fused

    return base_shape
