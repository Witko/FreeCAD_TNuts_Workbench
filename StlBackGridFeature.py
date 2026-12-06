import os
import math
import json
import FreeCAD
import Part
import Mesh
import MeshPart

ICON_PATH = os.path.join(os.path.dirname(__file__), "resources", "icons", "StlBackGrid.svg")
GUIDES_DIR = os.path.join(os.path.dirname(__file__), "resources", "alignment_guides")


def _to_vector(p):
    if p is None:
        return None
    if isinstance(p, FreeCAD.Vector):
        return p
    try:
        return FreeCAD.Vector(float(p[0]), float(p[1]), float(p[2]))
    except Exception:
        return None


def get_base_shape(base_obj):
    """
    Extracts or converts a BaseObject (Part::Feature, Mesh::Feature, PartDesign::Body, etc.) into a Part.Shape solid.
    """
    if not base_obj:
        return None
    # If base_obj is inside a PartDesign Body, resolve to the parent Body
    if hasattr(base_obj, "getParentGeoFeatureGroup") and base_obj.getParentGeoFeatureGroup():
        parent_group = base_obj.getParentGeoFeatureGroup()
        if hasattr(parent_group, "Shape") and not parent_group.Shape.isNull():
            base_obj = parent_group
    # If base_obj has a Tip (PartDesign::Body)
    if hasattr(base_obj, "Tip") and base_obj.Tip and hasattr(base_obj.Tip, "Shape") and not base_obj.Tip.Shape.isNull():
        return base_obj.Tip.Shape.copy()
    if hasattr(base_obj, "Shape") and not base_obj.Shape.isNull():
        return base_obj.Shape.copy()
    elif hasattr(base_obj, "Mesh"):
        m = base_obj.Mesh
        base_shape = Part.Shape()
        base_shape.makeShapeFromMesh(m.Topology, 0.05)
        try:
            solids = []
            for sh in base_shape.Shells:
                if sh.isClosed():
                    try:
                        s = Part.Solid(sh)
                        if s.isValid():
                            solids.append(s)
                    except Exception:
                        pass
            if solids:
                fused = solids[0]
                for s in solids[1:]:
                    try:
                        fused = fused.fuse(s)
                    except Exception:
                        pass
                if fused.isValid() and getattr(fused, "Volume", 0) > 1e-6:
                    base_shape = fused
        except Exception:
            pass
        return base_shape
    return None


def find_face_at_point(shape, pt, tol=1e-3):
    """
    Finds the face in `shape` that contains or is closest to 3D point `pt`.
    Uses two-pass bounding-box pruning for fast sub-millisecond lookup.
    Returns (face, face_index, distance).
    """
    pt = _to_vector(pt)
    if pt is None or not hasattr(shape, "Faces") or not shape.Faces:
        return None, -1, float('inf')
    v_pt = Part.Vertex(pt)
    min_d = float('inf')
    best_face = None
    best_idx = -1

    # Pass 1: check faces whose bounding box is within 2.0 mm
    margin = 2.0
    for i, f in enumerate(shape.Faces):
        bb = f.BoundBox
        if (bb.XMin - margin <= pt.x <= bb.XMax + margin and
            bb.YMin - margin <= pt.y <= bb.YMax + margin and
            bb.ZMin - margin <= pt.z <= bb.ZMax + margin):
            d, p1, p2 = f.distToShape(v_pt)
            if d < min_d:
                min_d = d
                best_face = f
                best_idx = i
                if d < tol:
                    return best_face, best_idx, min_d

    if best_face is not None:
        return best_face, best_idx, min_d

    # Pass 2: nearest-face search with exact AABB distance pruning
    for i, f in enumerate(shape.Faces):
        bb = f.BoundBox
        dx = max(bb.XMin - pt.x, 0.0, pt.x - bb.XMax)
        dy = max(bb.YMin - pt.y, 0.0, pt.y - bb.YMax)
        dz = max(bb.ZMin - pt.z, 0.0, pt.z - bb.ZMax)
        d_box_sq = dx * dx + dy * dy + dz * dz
        if d_box_sq < min_d * min_d:
            d, p1, p2 = f.distToShape(v_pt)
            if d < min_d:
                min_d = d
                best_face = f
                best_idx = i
                if d < tol:
                    break

    return best_face, best_idx, min_d


def get_face_coordinate_system(shape_or_face, face=None, flip_normal=False):
    """
    Computes a stable orthonormal coordinate frame (normal, center, u_axis, v_axis)
    for a given face. If the face is part of a mesh/tessellated shape with multiple coplanar
    facets, finds all coplanar facets to locate the true geometric center and bounds
    of the back panel.
    Can be called as:
      get_face_coordinate_system(face, flip_normal=False)
    or:
      get_face_coordinate_system(base_shape, face, flip_normal=False)
    """
    if face is None or isinstance(face, bool):
        if isinstance(face, bool):
            flip_normal = face
        face = shape_or_face
        base_shape = None
    else:
        base_shape = shape_or_face

    try:
        uv = face.ParameterRange
        u_mid = (uv[0] + uv[1]) / 2.0
        v_mid = (uv[2] + uv[3]) / 2.0
        normal = face.normalAt(u_mid, v_mid)
    except Exception:
        try:
            normal = face.normalAt(0.0, 0.0)
        except Exception:
            try:
                surf = face.Surface
                if hasattr(surf, "Axis"):
                    normal = surf.Axis
                else:
                    normal = FreeCAD.Vector(0.0, 0.0, 1.0)
            except Exception:
                normal = FreeCAD.Vector(0.0, 0.0, 1.0)

    if normal.Length < 1e-7:
        normal = FreeCAD.Vector(0.0, 0.0, 1.0)
    else:
        normal = normal.normalize()

    # Find all coplanar faces sharing the plane of `face` to get the true center
    coplanar_bb = FreeCAD.BoundBox()
    coplanar_count = 0
    ref_pt = face.CenterOfMass
    if hasattr(base_shape, "Faces") and len(base_shape.Faces) > 1:
        for f in base_shape.Faces:
            try:
                fnorm = f.normalAt(0.0, 0.0)
                # Check if normal is parallel in the same direction (same face orientation)
                if fnorm.dot(normal) > 0.95:
                    # Check distance to plane
                    dist = abs((f.CenterOfMass - ref_pt).dot(normal))
                    if dist < 0.15:
                        coplanar_bb.add(f.BoundBox)
                        coplanar_count += 1
            except Exception:
                pass

    if coplanar_count > 0:
        center = coplanar_bb.Center
    else:
        center = face.CenterOfMass

    # Ensure normal points away from the center of the solid (towards outside / pegboard)
    if hasattr(base_shape, "BoundBox") and base_shape.BoundBox.isValid():
        center_to_face = center - base_shape.BoundBox.Center
        if center_to_face.Length > 1e-3:
            if normal.dot(center_to_face) < -1e-4:
                normal = -normal

    if flip_normal:
        normal = -normal

    # Choose a stable reference vector that is not collinear with normal
    if abs(normal.z) < 0.85:
        ref = FreeCAD.Vector(0.0, 0.0, 1.0)
    else:
        ref = FreeCAD.Vector(0.0, 1.0, 0.0)

    u_axis = normal.cross(ref).normalize()
    v_axis = normal.cross(u_axis).normalize()
    return normal, center, u_axis, v_axis


def cut_protrusions_from_plane(shape, center, normal):
    """
    Trims anything extending past the back plane, flattening/leveling
    the back surface to a clean plane.
    Constructs a cutting box extending outwards in the direction of +normal.
    """
    # Guard: only perform cut if there are actual protrusions extending past the plane
    has_protrusion = False
    for v in shape.Vertexes:
        if (v.Point - center).dot(normal) > 0.05:
            has_protrusion = True
            break
    if not has_protrusion:
        return shape

    bb = shape.BoundBox
    diag = max(bb.DiagonalLength * 2.5, 100.0)

    if abs(normal.z) < 0.85:
        ref = FreeCAD.Vector(0.0, 0.0, 1.0)
    else:
        ref = FreeCAD.Vector(0.0, 1.0, 0.0)

    u = normal.cross(ref).normalize()
    v = normal.cross(u).normalize()

    origin = center - u * (diag / 2.0) - v * (diag / 2.0)
    mat = FreeCAD.Matrix(
        u.x, v.x, normal.x, origin.x,
        u.y, v.y, normal.y, origin.y,
        u.z, v.z, normal.z, origin.z,
        0.0, 0.0, 0.0, 1.0
    )
    cutter = Part.makeBox(diag, diag, diag)
    cutter.Placement = FreeCAD.Placement(mat)

    try:
        trimmed = shape.cut(cutter)
        if trimmed and not trimmed.isNull() and trimmed.Volume > 1e-6:
            return trimmed
    except Exception as e:
        FreeCAD.Console.PrintWarning(f"StlBackGrid: Protrusion cut failed ({e}), keeping base shape.\n")
    return shape


def fill_holes_on_face(shape, face, center, normal, depth=0.0):
    """
    Fills existing through-holes or recesses on the back panel.
    Only fills inner hole wires; if no holes exist on the face, leaves shape untouched.
    """
    if not face.Wires or len(face.Wires) <= 1:
        # A single wire is just the face's outer boundary (no holes exist on this face)
        return shape

    # Outer wire is the boundary with the largest diagonal
    wires = sorted(face.Wires, key=lambda w: w.BoundBox.DiagonalLength, reverse=True)
    outer_wire = wires[0]
    inner_wires = wires[1:]

    plugs = []
    if depth <= 0.0:
        bb = shape.BoundBox
        fill_dist = max(bb.DiagonalLength * 0.5, 10.0)
    else:
        fill_dist = float(depth)

    for hole_wire in inner_wires:
        try:
            hole_face = Part.Face(hole_wire)
            plug = hole_face.extrude(-normal * fill_dist)
            plugs.append(plug)
        except Exception:
            pass

    if plugs:
        for plug in plugs:
            try:
                shape = shape.fuse(plug)
            except Exception:
                pass
    return shape


def _edge_key(e):
    """Generates a stable, sorted coordinate tuple key for an edge, handling 1-vertex (closed) and 2-vertex edges."""
    v = getattr(e, "Vertexes", [])
    if len(v) >= 2:
        p1 = (round(v[0].Point.x, 2), round(v[0].Point.y, 2), round(v[0].Point.z, 2))
        p2 = (round(v[1].Point.x, 2), round(v[1].Point.y, 2), round(v[1].Point.z, 2))
        return tuple(sorted([p1, p2]))
    elif len(v) == 1:
        p1 = (round(v[0].Point.x, 2), round(v[0].Point.y, 2), round(v[0].Point.z, 2))
        c = getattr(e, "CenterOfMass", v[0].Point)
        p2 = (round(c.x, 2), round(c.y, 2), round(c.z, 2))
        return tuple(sorted([p1, p2]))
    return None


def get_ordered_wire_points(wire):
    """
    Extracts wire vertices sequentially in connected loop order from wire edges.
    Guarantees closed polygon without self-intersecting segments.
    """
    edges = list(getattr(wire, "Edges", []))
    if not edges:
        return []
    pts = []
    curr_e = edges.pop(0)
    pts.append(curr_e.Vertexes[0].Point)
    next_pt = curr_e.Vertexes[1].Point
    pts.append(next_pt)
    while edges:
        found = False
        for i, e in enumerate(edges):
            pA = e.Vertexes[0].Point
            pB = e.Vertexes[1].Point
            if (pA - next_pt).Length < 1e-3:
                next_pt = pB
                pts.append(next_pt)
                edges.pop(i)
                found = True
                break
            elif (pB - next_pt).Length < 1e-3:
                next_pt = pA
                pts.append(next_pt)
                edges.pop(i)
                found = True
                break
        if not found:
            break
    if len(pts) >= 2 and (pts[0] - pts[-1]).Length < 1e-3:
        pts.pop()
    return pts


def detect_recess_or_hole(shape, click_pnt, normal, back_center, clicked_face=None, search_radius=30.0):
    """
    Detects the geometry of a recess, hole, or cavity near click_pnt.
    Resolves accurate placement, depth, and boundary geometry:
    - B-Rep circular edges / cylindrical surfaces for CAD parts.
    - Polygonal floor boundary wire extraction for faceted meshes/STLs (hexagonal, rectangular, slot, irregular).
    - Cavity wall and rim edge loop tracing when clicking on hole rims or chamfer walls.
    - Robust fallback for arbitrary tessellated geometry.
    Returns a dictionary with center [x, y, z], diameter, radius, depth, shape_type,
    and optional wire_points and extrude_vector for extrusion filling.
    """
    click_pnt = _to_vector(click_pnt)
    normal = _to_vector(normal)
    back_center = _to_vector(back_center)
    if click_pnt is None or normal is None or back_center is None:
        return {
            "center": [0.0, 0.0, 0.0],
            "diameter": 6.0,
            "radius": 3.0,
            "depth": 5.0,
            "shape_type": "cylinder"
        }
    normal = normal.normalize()
    search_r = max(5.0, float(search_radius))

    # 1. Check nearby circular edges (most precise for B-Rep CAD models)
    if hasattr(shape, "Edges"):
        best_edge = None
        min_ed = float('inf')
        for e in shape.Edges:
            if hasattr(e, "Curve") and hasattr(e.Curve, "Radius"):
                c_norm = getattr(e.Curve, "Axis", normal)
                if abs(abs(c_norm.dot(normal)) - 1.0) < 0.15:
                    d = (e.CenterOfMass - click_pnt).Length
                    if d <= search_r and d < min_ed:
                        min_ed = d
                        best_edge = e

        if best_edge is not None:
            r = best_edge.Curve.Radius
            c_center = best_edge.Curve.Center
            c_proj = c_center - normal * ((c_center - back_center).dot(normal))
            depth = abs((c_center - back_center).dot(normal))
            if depth < 0.1:
                depth = 5.0
            return {
                "center": [float(c_proj.x), float(c_proj.y), float(c_proj.z)],
                "diameter": round(float(r * 2.0), 2),
                "radius": round(float(r), 2),
                "depth": round(float(depth), 2),
                "shape_type": "cylinder"
            }

    # 2. Check nearby cylindrical faces (B-Rep CAD)
    if hasattr(shape, "Faces"):
        for f in shape.Faces:
            if hasattr(f, "Surface") and type(f.Surface).__name__ == "Cylinder":
                c_axis = f.Surface.Axis.normalize()
                if abs(abs(c_axis.dot(normal)) - 1.0) < 0.15:
                    d = (f.CenterOfMass - click_pnt).Length
                    if d <= search_r:
                        r = f.Surface.Radius
                        c_center = f.Surface.Center
                        c_proj = c_center - normal * ((c_center - back_center).dot(normal))
                        bb = f.BoundBox
                        depth = max(bb.XLength, bb.YLength, bb.ZLength)
                        return {
                            "center": [float(c_proj.x), float(c_proj.y), float(c_proj.z)],
                            "diameter": round(float(r * 2.0), 2),
                            "radius": round(float(r), 2),
                            "depth": round(float(depth), 2),
                            "shape_type": "cylinder"
                        }

    # 3. Mesh / Tessellated Face & Boundary Wire Extraction
    f_click = None
    f_idx = -1
    if click_pnt is not None:
        f_click, f_idx, dist = find_face_at_point(shape, click_pnt)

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
    if f_click is not None and len(shape_faces) > 1:
        # Precompute candidate faces, coordinates, and normals within search radius to avoid expensive repeated OCCT calls
        cutoff = search_r + 15.0
        cutoff_sq = cutoff * cutoff
        cand_indices = []
        norm_cache = {}
        com_cache = {}
        edge_to_faces = {}

        def get_norm(idx):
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
                cand_indices.append(i)
                com_cache[i] = c
                for e in f.Edges:
                    k = _edge_key(e)
                    if k is not None:
                        if k not in edge_to_faces:
                            edge_to_faces[k] = (e, [])
                        edge_to_faces[k][1].append(i)

        face_neighbors = {}
        for edge_k, (edge_obj, f_ids) in edge_to_faces.items():
            if len(f_ids) >= 2:
                for i in f_ids:
                    if i not in face_neighbors:
                        face_neighbors[i] = []
                    for j in f_ids:
                        if i != j:
                            face_neighbors[i].append(j)

        f_norm = get_norm(f_idx)
        is_parallel = abs(abs(f_norm.dot(normal)) - 1.0) < 0.15
        dist_from_back = (back_center - com_cache.get(f_idx, f_click.CenterOfMass)).dot(normal)

        target_floor_faces = []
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
            cavity_faces = []
            while queue:
                curr = queue.pop(0)
                cavity_faces.append(curr)
                for nbr in face_neighbors.get(curr, []):
                    if nbr not in visited:
                        visited.add(nbr)
                        fn = get_norm(nbr)
                        if fn:
                            on_back = (fn.dot(normal) > 0.85) and ((back_center - com_cache[nbr]).dot(normal) < 0.2)
                            if not on_back:
                                queue.append(nbr)

            floors_by_depth = {}
            for c_idx in cavity_faces:
                fn = get_norm(c_idx)
                if fn and abs(abs(fn.dot(normal)) - 1.0) < 0.15:
                    d = round((back_center - com_cache[c_idx]).dot(normal), 1)
                    if d > 0.3:
                        if d not in floors_by_depth:
                            floors_by_depth[d] = []
                        floors_by_depth[d].append(shape_faces[c_idx])

            if floors_by_depth:
                sorted_depths = sorted(floors_by_depth.keys())
                floor_depth = sorted_depths[0]
                target_floor_faces = floors_by_depth[floor_depth]
                extrude_dir = normal

        # Case C: Clicked on the back plane near a hole / recess rim
        elif is_parallel and abs(dist_from_back) <= 0.3:
            rim_edges = []
            for k, (edge_obj, f_indices) in edge_to_faces.items():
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
                        best_w = min(closed_wires, key=lambda w: (w.BoundBox.Center - click_pnt).Length)
                        bb = best_w.BoundBox
                        dia = max(bb.XLength, bb.YLength, bb.ZLength)
                        c = bb.Center
                        ordered_pts = get_ordered_wire_points(best_w)
                        w_pts = [[float(v.x), float(v.y), float(v.z)] for v in ordered_pts]
                        return {
                            "center": [float(c.x), float(c.y), float(c.z)],
                            "diameter": round(float(dia), 2),
                            "radius": round(float(dia / 2.0), 2),
                            "depth": 5.0,
                            "shape_type": f"polygon ({len(w_pts)}-sided)",
                            "wire_points": w_pts,
                            "extrude_vector": [float(-normal.x * 5.0), float(-normal.y * 5.0), float(-normal.z * 5.0)]
                        }
                except Exception:
                    pass

        # If floor faces were identified (from floor or cavity wall search), extract their boundary wire
        if target_floor_faces:
            b_map = {}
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
                        outer_wire = sorted(closed_wires, key=lambda w: w.BoundBox.DiagonalLength, reverse=True)[0]
                        bb = outer_wire.BoundBox
                        dia = max(bb.XLength, bb.YLength, bb.ZLength)
                        c = bb.Center
                        c_proj = c + normal * floor_depth
                        ordered_pts = get_ordered_wire_points(outer_wire)
                        w_pts = [[float(v.x), float(v.y), float(v.z)] for v in ordered_pts]
                        return {
                            "center": [float(c_proj.x), float(c_proj.y), float(c_proj.z)],
                            "diameter": round(float(dia), 2),
                            "radius": round(float(dia / 2.0), 2),
                            "depth": round(float(floor_depth), 2),
                            "shape_type": f"polygon ({len(w_pts)}-sided)",
                            "wire_points": w_pts,
                            "extrude_vector": [float(extrude_dir.x * floor_depth), float(extrude_dir.y * floor_depth), float(extrude_dir.z * floor_depth)]
                        }
                except Exception:
                    pass

    # 4. Fallback search across nearby vertices
    nearby_pts = []
    if hasattr(shape, "Vertexes"):
        for v in shape.Vertexes:
            pt = v.Point
            if (pt - click_pnt).Length <= search_r:
                nearby_pts.append(pt)

    if not nearby_pts:
        p_proj = click_pnt - normal * ((click_pnt - back_center).dot(normal))
        return {
            "center": [float(p_proj.x), float(p_proj.y), float(p_proj.z)],
            "diameter": 6.0,
            "radius": 3.0,
            "depth": 5.0,
            "shape_type": "cylinder"
        }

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

    return {
        "center": [float(center_pnt.x), float(center_pnt.y), float(center_pnt.z)],
        "diameter": round(float(dia), 2),
        "radius": round(float(dia / 2.0), 2),
        "depth": round(float(depth), 2),
        "shape_type": "cylinder"
    }


def fill_selected_recesses(base_shape, normal, back_center, fills_list):
    """
    Fills specific user-selected recesses or holes by generating solid plugs
    and fusing them cleanly into base_shape, leveled flush with the back plane.
    Supports:
    - Boundary polygon extrusions for hexagonal, rectangular, slot, or irregular recesses.
    - Accurately oriented cylindrical plugs for circular holes and CAD edges.
    """
    if not fills_list:
        return base_shape

    normal = normal.normalize()
    diag = max(base_shape.BoundBox.DiagonalLength * 1.5, 50.0)

    for item in fills_list:
        try:
            plug = None
            through = bool(item.get("through", False))
            depth = float(item.get("depth", 5.0))
            if through or depth <= 0.0:
                plug_depth = diag
            else:
                plug_depth = depth

            # Attempt polygon extrusion if wire_points are available
            wire_pts = item.get("wire_points", None)
            if wire_pts and len(wire_pts) >= 3:
                try:
                    pts = [FreeCAD.Vector(float(p[0]), float(p[1]), float(p[2])) for p in wire_pts]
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

                    ext_v_raw = item.get("extrude_vector", None)
                    if ext_v_raw and len(ext_v_raw) == 3 and not through:
                        raw_v = FreeCAD.Vector(float(ext_v_raw[0]), float(ext_v_raw[1]), float(ext_v_raw[2]))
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
                    FreeCAD.Console.PrintWarning(f"StlBackGrid: Extruding polygon wire failed ({ex_poly}), using cylinder\n")
                    plug = None

            # Fallback to cylinder plug
            if plug is None or plug.isNull() or not plug.isValid():
                dia = float(item.get("diameter", 6.0))
                r = max(0.05, dia / 2.0)
                c_raw = item.get("center", [back_center.x, back_center.y, back_center.z])
                center = FreeCAD.Vector(float(c_raw[0]), float(c_raw[1]), float(c_raw[2]))
                c_proj = center - normal * ((center - back_center).dot(normal))
                plug_start = c_proj
                plug = Part.makeCylinder(r, plug_depth, plug_start, -normal)

            if plug and not plug.isNull() and plug.isValid():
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
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"StlBackGrid: Failed to fill recess at {item} ({e})\n")

    return base_shape


def compute_grid_points(center, u_axis, v_axis, rows, cols,
                        row_spacing=20.0, col_spacing=40.0,
                        offset_x=0.0, offset_y=0.0, center_grid=True,
                        grid_type=None, skadis_row_dist=1, skadis_col_dist=1,
                        stagger=True):
    """
    Generates 2D grid coordinates on the plane specified by center, u_axis, and v_axis.
    Supports:
    - "Skadis": Spacing fixed to the Skadis pegboard grid (row pitch 20mm, col pitch 40mm).
      Row and column distances are specified as integer grid counts (skadis_row_dist, skadis_col_dist).
      Alternate rows can be staggered by 20mm in X.
    - "Custom" or None: User-specified row_spacing and col_spacing in mm.
    """
    rows = max(1, int(rows))
    cols = max(1, int(cols))

    local_pts = []
    if grid_type == "Skadis":
        row_dist = max(1, int(skadis_row_dist))
        col_dist = max(1, int(skadis_col_dist))
        for r in range(rows):
            y = r * row_dist * 20.0
            shift_x = 20.0 if (stagger and ((r * row_dist) % 2 != 0)) else 0.0
            for c in range(cols):
                x = c * col_dist * 40.0 + shift_x
                local_pts.append((x, y))
    else:
        for r in range(rows):
            for c in range(cols):
                local_pts.append((c * float(col_spacing), r * float(row_spacing)))

    if center_grid and local_pts:
        min_x = min(p[0] for p in local_pts)
        max_x = max(p[0] for p in local_pts)
        min_y = min(p[1] for p in local_pts)
        max_y = max(p[1] for p in local_pts)
        mid_x = (min_x + max_x) / 2.0
        mid_y = (min_y + max_y) / 2.0
    else:
        mid_x = 0.0
        mid_y = 0.0

    points = []
    for lx, ly in local_pts:
        xi = lx - mid_x + float(offset_x)
        yj = ly - mid_y + float(offset_y)
        pt = center + u_axis * xi + v_axis * yj
        points.append(pt)
    return points


def load_guide_file(filepath, scale=1.0):
    """Loads a STEP or STL file as a Part.Shape."""
    if not filepath or not os.path.exists(filepath):
        return None
    try:
        if filepath.lower().endswith((".step", ".stp")):
            s = Part.Shape()
            s.read(filepath)
            if scale != 1.0 and scale > 0.0:
                s.scale(scale)
            return s
        else:
            return load_stl_as_shape(filepath, scale=scale)
    except Exception as e:
        FreeCAD.Console.PrintError(f"StlBackGrid: Failed to load guide file '{filepath}': {e}\n")
        return None


def load_stl_as_shape(filepath, scale=1.0):
    """
    Loads an STL mesh file, normalizes its origin (centered in X and Y, bottom at Z=0),
    and converts it to a solid/shape.
    """
    if not filepath or not os.path.exists(filepath):
        return None

    try:
        mesh = Mesh.Mesh(filepath)
        if mesh.CountFacets == 0:
            return None

        if scale != 1.0 and scale > 0.0:
            scale_mat = FreeCAD.Matrix()
            scale_mat.scale(scale, scale, scale)
            mesh.transform(scale_mat)

        bb = mesh.BoundBox
        # Center in X and Y, align bottom at Z=0
        dx = -(bb.XMin + bb.XMax) / 2.0
        dy = -(bb.YMin + bb.YMax) / 2.0
        dz = -bb.ZMin
        mesh.translate(dx, dy, dz)

        shape = Part.Shape()
        shape.makeShapeFromMesh(mesh.Topology, 0.05)
        try:
            solid = Part.Solid(shape)
            if solid.isValid() and solid.Volume > 1e-6:
                return solid
        except Exception:
            pass
        return shape
    except Exception as e:
        FreeCAD.Console.PrintError(f"StlBackGrid: Failed to load STL '{filepath}': {e}\n")
        return None


def load_alignment_guide(guide_type, custom_file=None, scale=1.0):
    """
    Resolves and loads the alignment guide model or custom STL.
    Returns (shape, guide_kind), where guide_kind in ('vertical', 'horizontal', 'top', 'custom').
    """
    if guide_type == "Vertical (Side)":
        for ext in (".step", ".stl"):
            p = os.path.join(GUIDES_DIR, f"alignment-guide-side-vertical{ext}")
            if os.path.isfile(p):
                s = load_guide_file(p, scale)
                if s:
                    return s, "vertical"
    elif guide_type == "Horizontal (Side)":
        for ext in (".step", ".stl"):
            p = os.path.join(GUIDES_DIR, f"alignment-guide-side-horizontal{ext}")
            if os.path.isfile(p):
                s = load_guide_file(p, scale)
                if s:
                    return s, "horizontal"
    elif guide_type == "Top":
        for ext in (".step", ".stl"):
            p = os.path.join(GUIDES_DIR, f"alignment-guide-top{ext}")
            if os.path.isfile(p):
                s = load_guide_file(p, scale)
                if s:
                    return s, "top"
    elif guide_type == "Custom STL":
        if custom_file and os.path.isfile(custom_file):
            s = load_guide_file(custom_file, scale=scale)
            if s:
                return s, "custom"
    return None, None


def create_guide_oval_cutter(guide_kind, recess_depth=0.8, scale=1.0, clearance=0.0, margin=0.5):
    """
    Creates an oval (stadium / slot) prismatic solid cutter matching the complete
    outer boundary of the alignment guide footprint, suitable for cutting a glue-in
    pocket into the mounting surface.
    The cutter extends from -margin (proud of surface) to +recess_depth (into the part).
    """
    recess_depth = float(recess_depth)
    scale = float(scale)
    clearance = float(clearance)
    margin = float(margin)
    depth_total = recess_depth + margin

    if guide_kind == "vertical":
        # Vertical guide base: 6.6mm width (X in [-3.3, 3.3]), 16.6mm length (Z in [-8.3, 8.3])
        # Two semicircular ends of radius 3.3mm centered at Z = -5.0 and Z = +5.0 in XZ plane (Y=0).
        # Local space: +Y maps to -normal (into part).
        r = (3.3 + clearance) * scale
        d = 5.0 * scale
        arc1 = Part.Arc(FreeCAD.Vector(r, 0, -d), FreeCAD.Vector(0, 0, -d - r), FreeCAD.Vector(-r, 0, -d)).toShape()
        line1 = Part.LineSegment(FreeCAD.Vector(-r, 0, -d), FreeCAD.Vector(-r, 0, d)).toShape()
        arc2 = Part.Arc(FreeCAD.Vector(-r, 0, d), FreeCAD.Vector(0, 0, d + r), FreeCAD.Vector(r, 0, d)).toShape()
        line2 = Part.LineSegment(FreeCAD.Vector(r, 0, d), FreeCAD.Vector(r, 0, -d)).toShape()
        wire = Part.Wire([arc1, line1, arc2, line2])
        face = Part.Face(wire)
        face.translate(FreeCAD.Vector(0, -margin, 0))
        return face.extrude(FreeCAD.Vector(0, depth_total, 0))

    elif guide_kind == "horizontal":
        # Horizontal guide base: 16.6mm length (X in [-8.3, 8.3]), 6.6mm width (Z in [-3.3, 3.3])
        # Two semicircular ends of radius 3.3mm centered at X = -5.0 and X = +5.0 in XZ plane (Y=0).
        r = (3.3 + clearance) * scale
        d = 5.0 * scale
        arc1 = Part.Arc(FreeCAD.Vector(-d, 0, r), FreeCAD.Vector(-d - r, 0, 0), FreeCAD.Vector(-d, 0, -r)).toShape()
        line1 = Part.LineSegment(FreeCAD.Vector(-d, 0, -r), FreeCAD.Vector(d, 0, -r)).toShape()
        arc2 = Part.Arc(FreeCAD.Vector(d, 0, -r), FreeCAD.Vector(d + r, 0, 0), FreeCAD.Vector(d, 0, r)).toShape()
        line2 = Part.LineSegment(FreeCAD.Vector(d, 0, r), FreeCAD.Vector(-d, 0, r)).toShape()
        wire = Part.Wire([arc1, line1, arc2, line2])
        face = Part.Face(wire)
        face.translate(FreeCAD.Vector(0, -margin, 0))
        return face.extrude(FreeCAD.Vector(0, depth_total, 0))

    elif guide_kind == "top":
        # Top guide base: 6.3mm width (X in [-3.15, 3.15]), 16.3mm length (Y in [-8.15, 8.15])
        # Two semicircular ends of radius 3.15mm centered at Y = -5.0 and Y = +5.0 in XY plane (Z=0).
        # Local space: -Z maps to -normal (into part).
        r = (3.15 + clearance) * scale
        d = 5.0 * scale
        arc1 = Part.Arc(FreeCAD.Vector(r, -d, 0), FreeCAD.Vector(0, -d - r, 0), FreeCAD.Vector(-r, -d, 0)).toShape()
        line1 = Part.LineSegment(FreeCAD.Vector(-r, -d, 0), FreeCAD.Vector(-r, d, 0)).toShape()
        arc2 = Part.Arc(FreeCAD.Vector(-r, d, 0), FreeCAD.Vector(0, d + r, 0), FreeCAD.Vector(r, d, 0)).toShape()
        line2 = Part.LineSegment(FreeCAD.Vector(r, d, 0), FreeCAD.Vector(r, -d, 0)).toShape()
        wire = Part.Wire([arc1, line1, arc2, line2])
        face = Part.Face(wire)
        face.translate(FreeCAD.Vector(0, 0, margin))
        return face.extrude(FreeCAD.Vector(0, 0, -depth_total))

    return None


def place_guide_on_plane(shape, guide_kind, point, normal, u_axis, v_axis,
                         sink_depth=0.2, rotation_deg=0.0):
    """
    Places an alignment guide or custom STL onto a plane at `point`,
    with thickness protruding along +normal, sunk into surface by `sink_depth`.
    """
    sink_depth = float(sink_depth)
    p_sunk = point - normal * sink_depth

    # Apply in-plane rotation by rotating u_axis and v_axis around normal
    if rotation_deg != 0.0:
        rad = math.radians(float(rotation_deg))
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        u_rot = (u_axis * cos_a + v_axis * sin_a).normalize()
        v_rot = (normal.cross(u_rot)).normalize()
        u_axis = u_rot
        v_axis = v_rot

    if guide_kind == "vertical":
        # local: X (width) -> u_axis, Z (length 16.6mm) -> v_axis, -Y (thickness 0.8mm) -> normal
        mat = FreeCAD.Matrix(
            u_axis.x, -normal.x, v_axis.x, p_sunk.x,
            u_axis.y, -normal.y, v_axis.y, p_sunk.y,
            u_axis.z, -normal.z, v_axis.z, p_sunk.z,
            0.0, 0.0, 0.0, 1.0
        )
    elif guide_kind == "horizontal":
        # local: X (length 16.6mm) -> u_axis, Z (width) -> v_axis, -Y (thickness 0.8mm) -> normal
        mat = FreeCAD.Matrix(
            u_axis.x, -normal.x, v_axis.x, p_sunk.x,
            u_axis.y, -normal.y, v_axis.y, p_sunk.y,
            u_axis.z, -normal.z, v_axis.z, p_sunk.z,
            0.0, 0.0, 0.0, 1.0
        )
    elif guide_kind == "top":
        # local: X (width) -> u_axis, Y (length 16.3mm) -> v_axis, Z (thickness 4.0mm) -> normal
        mat = FreeCAD.Matrix(
            u_axis.x, v_axis.x, normal.x, p_sunk.x,
            u_axis.y, v_axis.y, normal.y, p_sunk.y,
            u_axis.z, v_axis.z, normal.z, p_sunk.z,
            0.0, 0.0, 0.0, 1.0
        )
    else:  # custom
        mat = FreeCAD.Matrix(
            u_axis.x, v_axis.x, normal.x, p_sunk.x,
            u_axis.y, v_axis.y, normal.y, p_sunk.y,
            u_axis.z, v_axis.z, normal.z, p_sunk.z,
            0.0, 0.0, 0.0, 1.0
        )

    base_plc = FreeCAD.Placement(mat)
    instance = shape.copy()
    instance.Placement = base_plc
    return instance


def place_shape_on_plane(shape, point, normal, u_axis, v_axis, rotation_deg=0.0):
    """
    Backwards-compatible wrapper around place_guide_on_plane for custom shapes/STLs.
    Places a shape onto a plane at `point`, with +Z along `normal`,
    +X along `u_axis`, +Y along `v_axis`, plus optional in-plane rotation.
    """
    return place_guide_on_plane(
        shape=shape,
        guide_kind="custom",
        point=point,
        normal=normal,
        u_axis=u_axis,
        v_axis=v_axis,
        sink_depth=0.0,
        rotation_deg=rotation_deg
    )


class StlBackGridFeature:
    """
    Parametric feature that modifies a base part (e.g. from an STL or solid):
    1. Identifies the user-selected back panel (including on imported STL meshes).
    2. Fills holes and recesses on the back panel.
    3. Cuts protrusions and flattens/levels the back surface.
    4. Attaches a Skadis alignment guide (vertical/horizontal/top or custom STL)
       sunk into the surface in a configurable 2D grid.
    5. Drills mounting holes (M2 / M2.5 clearance) at the grid positions.
    """

    def __init__(self, obj):
        obj.Proxy = self
        self.initProperties(obj)

    def initProperties(self, obj):
        # Base geometry
        if not hasattr(obj, "BaseObject"):
            obj.addProperty("App::PropertyLink", "BaseObject", "Base", "Base object to modify")
        if not hasattr(obj, "BackFace"):
            obj.addProperty("App::PropertyString", "BackFace", "Base", "Sub-element name of the back face (e.g. Face1)")
        if not hasattr(obj, "PickPoint"):
            obj.addProperty("App::PropertyVector", "PickPoint", "Base", "3D surface pick point on back face")
            obj.PickPoint = FreeCAD.Vector(0.0, 0.0, 0.0)
        if not hasattr(obj, "FlipNormal"):
            obj.addProperty("App::PropertyBool", "FlipNormal", "Base", "Flip normal direction of back plane")
            obj.FlipNormal = False

        # Surface processing
        if not hasattr(obj, "FillHoles"):
            obj.addProperty("App::PropertyBool", "FillHoles", "Surface Processing", "Fill holes/recesses on back surface")
            obj.FillHoles = False
        if not hasattr(obj, "FillDepth"):
            obj.addProperty("App::PropertyLength", "FillDepth", "Surface Processing", "Hole fill depth (0 = auto)")
            obj.FillDepth = 0.0
        if not hasattr(obj, "FilledHolesList"):
            obj.addProperty("App::PropertyString", "FilledHolesList", "Surface Processing", "JSON list of interactive filled hole/recess specifications")
            obj.FilledHolesList = "[]"
        if not hasattr(obj, "CutProtrusions"):
            obj.addProperty("App::PropertyBool", "CutProtrusions", "Surface Processing", "Trim protrusions / level back plane")
            obj.CutProtrusions = False

        # Alignment Guide / Second STL Attachment
        if not hasattr(obj, "AttachmentStyle"):
            obj.addProperty("App::PropertyEnumeration", "AttachmentStyle", "Alignment Guide", "Attachment style for alignment guides")
            obj.AttachmentStyle = ["Fuse Guide", "Cut Recess", "None"]
            obj.AttachmentStyle = "Fuse Guide"
        if not hasattr(obj, "RecessDepth"):
            obj.addProperty("App::PropertyLength", "RecessDepth", "Alignment Guide", "Depth of cut recess for glue-in alignment")
            obj.RecessDepth = 0.8
        if not hasattr(obj, "RecessClearance"):
            obj.addProperty("App::PropertyLength", "RecessClearance", "Alignment Guide", "Perimeter clearance added to the cut recess pocket for glue-in fit")
            obj.RecessClearance = 0.0
        if not hasattr(obj, "GuideType"):
            obj.addProperty("App::PropertyEnumeration", "GuideType", "Alignment Guide", "Skadis alignment guide type")
            obj.GuideType = ["Vertical (Side)", "Horizontal (Side)", "Top", "Custom STL", "None"]
            obj.GuideType = "Vertical (Side)"
        if not hasattr(obj, "HardwareVersion"):
            obj.addProperty("App::PropertyEnumeration", "HardwareVersion", "Alignment Guide", "Hardware screw version (M2 or M2.5)")
            obj.HardwareVersion = ["M2.5", "M2"]
            obj.HardwareVersion = "M2.5"
        if not hasattr(obj, "SinkDepth"):
            obj.addProperty("App::PropertyLength", "SinkDepth", "Alignment Guide", "Depth to sink guide into surface")
            obj.SinkDepth = 0.2
        if not hasattr(obj, "SecondStlFile"):
            obj.addProperty("App::PropertyFile", "SecondStlFile", "Alignment Guide", "Path to custom STL file")
            obj.SecondStlFile = ""
        if not hasattr(obj, "AttachSecondStl"):
            obj.addProperty("App::PropertyBool", "AttachSecondStl", "Alignment Guide", "Attach guide/STL onto back surface")
            obj.AttachSecondStl = True
        if not hasattr(obj, "SecondStlScale"):
            obj.addProperty("App::PropertyFloat", "SecondStlScale", "Alignment Guide", "Scale factor for custom STL")
            obj.SecondStlScale = 1.0
        if not hasattr(obj, "SecondStlRotation"):
            obj.addProperty("App::PropertyFloat", "SecondStlRotation", "Alignment Guide", "Rotation angle around normal (deg)")
            obj.SecondStlRotation = 0.0

        # Grid Pattern
        if not hasattr(obj, "GridType"):
            obj.addProperty("App::PropertyEnumeration", "GridType", "Grid", "Grid spacing calculation type")
            obj.GridType = ["Skadis", "Custom"]
            obj.GridType = "Skadis"
        if not hasattr(obj, "Rows"):
            obj.addProperty("App::PropertyInteger", "Rows", "Grid", "Number of grid rows")
            obj.Rows = 2
        if not hasattr(obj, "Columns"):
            obj.addProperty("App::PropertyInteger", "Columns", "Grid", "Number of grid columns")
            obj.Columns = 2
        if not hasattr(obj, "SkadisRowSpacing"):
            obj.addProperty("App::PropertyInteger", "SkadisRowSpacing", "Grid", "Row distance in Skadis rows (1 row = 20mm)")
            obj.SkadisRowSpacing = 1
        if not hasattr(obj, "SkadisColSpacing"):
            obj.addProperty("App::PropertyInteger", "SkadisColSpacing", "Grid", "Column distance in Skadis cols (1 col = 40mm)")
            obj.SkadisColSpacing = 1
        if not hasattr(obj, "StaggerRows"):
            obj.addProperty("App::PropertyBool", "StaggerRows", "Grid", "Stagger alternate rows (Skadis 20mm shift)")
            obj.StaggerRows = True
        if not hasattr(obj, "RowSpacing"):
            obj.addProperty("App::PropertyLength", "RowSpacing", "Grid", "Custom spacing between rows (Y in mm)")
            obj.RowSpacing = 20.0
        if not hasattr(obj, "ColumnSpacing"):
            obj.addProperty("App::PropertyLength", "ColumnSpacing", "Grid", "Custom spacing between columns (X in mm)")
            obj.ColumnSpacing = 20.0
        if not hasattr(obj, "OffsetX"):
            obj.addProperty("App::PropertyDistance", "OffsetX", "Grid", "Grid offset along X axis")
            obj.OffsetX = 0.0
        if not hasattr(obj, "OffsetY"):
            obj.addProperty("App::PropertyDistance", "OffsetY", "Grid", "Grid offset along Y axis")
            obj.OffsetY = 0.0
        if not hasattr(obj, "CenterGrid"):
            obj.addProperty("App::PropertyBool", "CenterGrid", "Grid", "Center grid on back face")
            obj.CenterGrid = True

        # Hole Drilling
        if not hasattr(obj, "DrillHoles"):
            obj.addProperty("App::PropertyBool", "DrillHoles", "Drilling", "Drill holes at grid positions")
            obj.DrillHoles = True
        if not hasattr(obj, "HoleDiameter"):
            obj.addProperty("App::PropertyLength", "HoleDiameter", "Drilling", "Diameter of drilled holes")
            obj.HoleDiameter = 2.8  # Default for M2.5
        if not hasattr(obj, "HoleDepth"):
            obj.addProperty("App::PropertyLength", "HoleDepth", "Drilling", "Depth of drilled holes")
            obj.HoleDepth = 10.0
        if not hasattr(obj, "HoleThrough"):
            obj.addProperty("App::PropertyBool", "HoleThrough", "Drilling", "Drill through the entire part")
            obj.HoleThrough = False
        if not hasattr(obj, "Counterbore"):
            obj.addProperty("App::PropertyBool", "Counterbore", "Drilling", "Drill counterbore for mounting holes")
            obj.Counterbore = False
        if not hasattr(obj, "CounterboreDiameter"):
            obj.addProperty("App::PropertyLength", "CounterboreDiameter", "Drilling", "Diameter of counterbore")
            obj.CounterboreDiameter = 5.5
        if not hasattr(obj, "CounterboreDepth"):
            obj.addProperty("App::PropertyLength", "CounterboreDepth", "Drilling", "Depth of counterbore")
            obj.CounterboreDepth = 2.5
        if not hasattr(obj, "CounterboreOtherSide"):
            obj.addProperty("App::PropertyBool", "CounterboreOtherSide", "Drilling", "Drill counterbore from opposite side of part")
            obj.CounterboreOtherSide = True

    def execute(self, obj):
        if not hasattr(obj, "BaseObject") or obj.BaseObject is None:
            return

        base_shape = get_base_shape(obj.BaseObject)
        if base_shape is None or not hasattr(base_shape, "Faces") or not base_shape.Faces:
            return

        # Find back face
        face = None
        sub = str(getattr(obj, "BackFace", "")).strip()
        pick_pt = getattr(obj, "PickPoint", None)
        if pick_pt is not None:
            pick_pt = _to_vector(pick_pt)
        has_pick_pt = pick_pt is not None and hasattr(pick_pt, "Length") and pick_pt.Length > 1e-6

        # If no back face or pick point has been specified yet, leave base shape completely intact
        if not sub and not has_pick_pt:
            obj.Shape = base_shape
            return

        # 1. If pick_pt is provided, resolve face on base_shape using 3D pick coordinates
        if has_pick_pt:
            best_f, best_idx, dist = find_face_at_point(base_shape, pick_pt)
            if best_f is not None and dist < 5.0:
                face = best_f

        # 2. If face not resolved by pick_pt, check sub name
        if (face is None or face.isNull()) and sub:
            try:
                face = base_shape.getElement(sub)
            except Exception:
                face = None
            if face is None or face.isNull():
                if sub.startswith("Face"):
                    try:
                        idx = int(sub[4:]) - 1
                        if 0 <= idx < len(base_shape.Faces):
                            face = base_shape.Faces[idx]
                    except Exception:
                        pass
                elif sub.startswith("Facet"):
                    try:
                        idx = int(sub[5:]) - 1
                        if 0 <= idx < len(base_shape.Faces):
                            face = base_shape.Faces[idx]
                    except Exception:
                        pass

        # 3. Fallback to closest face if still none
        if (face is None or face.isNull()) and has_pick_pt:
            best_f, best_idx, dist = find_face_at_point(base_shape, pick_pt)
            if best_f is not None:
                face = best_f

        if face is None or face.isNull():
            obj.Shape = base_shape
            return

        flip_norm = bool(getattr(obj, "FlipNormal", False))
        normal, center, u_axis, v_axis = get_face_coordinate_system(base_shape, face, flip_normal=flip_norm)

        # 1. Cut protrusions / level back plane
        if getattr(obj, "CutProtrusions", False):
            base_shape = cut_protrusions_from_plane(base_shape, center, normal)

        # 2. Fill holes on back surface (auto-fill inner wires)
        if getattr(obj, "FillHoles", False):
            depth = float(getattr(obj, "FillDepth", 0.0))
            base_shape = fill_holes_on_face(base_shape, face, center, normal, depth=depth)

        # 2b. Interactive filled recesses / holes
        fills_json = str(getattr(obj, "FilledHolesList", "[]")).strip()
        if fills_json:
            try:
                fills_list = json.loads(fills_json)
                if isinstance(fills_list, list) and len(fills_list) > 0:
                    base_shape = fill_selected_recesses(base_shape, normal, center, fills_list)
            except Exception as e:
                FreeCAD.Console.PrintWarning(f"StlBackGrid: Failed to apply interactive hole fills ({e})\n")

        # 3. Compute 2D grid coordinates
        rows = max(1, int(getattr(obj, "Rows", 2)))
        cols = max(1, int(getattr(obj, "Columns", 1)))
        grid_type = str(getattr(obj, "GridType", "Skadis"))
        skadis_row_sp = int(getattr(obj, "SkadisRowSpacing", 1))
        skadis_col_sp = int(getattr(obj, "SkadisColSpacing", 1))
        stagger = bool(getattr(obj, "StaggerRows", True))
        row_sp = float(getattr(obj, "RowSpacing", 20.0))
        col_sp = float(getattr(obj, "ColumnSpacing", 40.0))
        off_x = float(getattr(obj, "OffsetX", 0.0))
        off_y = float(getattr(obj, "OffsetY", 0.0))
        center_grid = bool(getattr(obj, "CenterGrid", True))

        grid_points = compute_grid_points(
            center=center,
            u_axis=u_axis,
            v_axis=v_axis,
            rows=rows,
            cols=cols,
            row_spacing=row_sp,
            col_spacing=col_sp,
            offset_x=off_x,
            offset_y=off_y,
            center_grid=center_grid,
            grid_type=grid_type,
            skadis_row_dist=skadis_row_sp,
            skadis_col_dist=skadis_col_sp,
            stagger=stagger
        )

        # 4. Attach Alignment Guide / Second STL
        att_style = str(getattr(obj, "AttachmentStyle", "Fuse Guide"))
        attach_second = bool(getattr(obj, "AttachSecondStl", True)) and (att_style != "None")
        if attach_second:
            guide_type = str(getattr(obj, "GuideType", "Vertical (Side)"))
            custom_stl = str(getattr(obj, "SecondStlFile", "")).strip()
            scale = float(getattr(obj, "SecondStlScale", 1.0))
            rot_deg = float(getattr(obj, "SecondStlRotation", 0.0))
            sink_depth = float(getattr(obj, "SinkDepth", 0.2))
            recess_depth = float(getattr(obj, "RecessDepth", 0.8))

            if guide_type != "None":
                guide_shape, guide_kind = load_alignment_guide(guide_type, custom_file=custom_stl, scale=scale)
                if guide_shape and not guide_shape.isNull():
                    if att_style == "Cut Recess":
                        clearance = float(getattr(obj, "RecessClearance", 0.0))
                        cutter_shape = create_guide_oval_cutter(
                            guide_kind=guide_kind,
                            recess_depth=recess_depth,
                            scale=scale,
                            clearance=clearance,
                            margin=0.5
                        )
                        if cutter_shape is None and guide_shape and not guide_shape.isNull():
                            # Fallback for custom guide shapes
                            f_footprints = []
                            for f in guide_shape.Faces:
                                if type(f.Surface).__name__ == "Plane":
                                    fn = f.normalAt(0, 0)
                                    if abs(fn.z - 1.0) < 0.05 and abs(f.CenterOfMass.z) < 0.01:
                                        f_footprints.append(f)
                            if f_footprints:
                                cut_len = recess_depth + 0.5
                                cutters = [f.extrude(FreeCAD.Vector(0, 0, -cut_len)) for f in f_footprints]
                                cutter_shape = cutters[0]
                                for c in cutters[1:]:
                                    try:
                                        cutter_shape = cutter_shape.fuse(c)
                                    except Exception:
                                        pass
                            else:
                                cutter_shape = guide_shape

                        if cutter_shape and not cutter_shape.isNull():
                            guide_cutters = []
                            for pt in grid_points:
                                inst = place_guide_on_plane(
                                    shape=cutter_shape,
                                    guide_kind=guide_kind,
                                    point=pt,
                                    normal=normal,
                                    u_axis=u_axis,
                                    v_axis=v_axis,
                                    sink_depth=0.0,
                                    rotation_deg=rot_deg
                                )
                                guide_cutters.append(inst)

                            if guide_cutters:
                                for c_inst in guide_cutters:
                                    try:
                                        base_shape = base_shape.cut(c_inst)
                                    except Exception as e:
                                        FreeCAD.Console.PrintWarning(f"StlBackGrid: Failed to cut alignment recess ({e})\n")
                    else:
                        guide_instances = []
                        for pt in grid_points:
                            inst = place_guide_on_plane(
                                shape=guide_shape,
                                guide_kind=guide_kind,
                                point=pt,
                                normal=normal,
                                u_axis=u_axis,
                                v_axis=v_axis,
                                sink_depth=sink_depth,
                                rotation_deg=rot_deg
                            )
                            guide_instances.append(inst)

                        if guide_instances:
                            fused_guides = guide_instances[0]
                            for inst in guide_instances[1:]:
                                try:
                                    fused_guides = fused_guides.fuse(inst)
                                except Exception:
                                    pass
                            try:
                                base_shape = base_shape.fuse(fused_guides)
                            except Exception as e:
                                FreeCAD.Console.PrintWarning(f"StlBackGrid: Failed to fuse alignment guides ({e})\n")

        # 5. Drill holes
        if getattr(obj, "DrillHoles", True):
            dia = max(0.01, float(getattr(obj, "HoleDiameter", 2.8)))
            radius = dia / 2.0
            through = bool(getattr(obj, "HoleThrough", False))
            if through or float(getattr(obj, "HoleDepth", 10.0)) <= 0.0:
                drill_depth = base_shape.BoundBox.DiagonalLength * 1.5 + 50.0
            else:
                drill_depth = float(getattr(obj, "HoleDepth", 10.0))

            has_counterbore = bool(getattr(obj, "Counterbore", False))
            cb_dia = max(dia, float(getattr(obj, "CounterboreDiameter", 5.5)))
            cb_radius = cb_dia / 2.0
            cb_depth = max(0.1, float(getattr(obj, "CounterboreDepth", 2.5)))
            cb_other_side = bool(getattr(obj, "CounterboreOtherSide", True))

            # If counterbore is requested from the other side, find the exit points on the opposite surface
            exit_points = {}
            if has_counterbore and cb_other_side:
                max_search = base_shape.BoundBox.DiagonalLength * 1.5 + 50.0
                for idx_pt, pt in enumerate(grid_points):
                    try:
                        line = Part.LineSegment(pt + normal * 2.0, pt - normal * max_search).toShape()
                        sec = base_shape.section(line)
                        sec_pts = []
                        for v in sec.Vertexes:
                            d = (v.Point - pt).dot(-normal)
                            if d > 0.05:
                                sec_pts.append((d, v.Point))
                        if sec_pts:
                            sec_pts.sort(key=lambda item: item[0])
                            if through:
                                exit_d, exit_p = sec_pts[-1]
                            else:
                                matching = [item for item in sec_pts if item[0] <= drill_depth + 1.0]
                                if matching:
                                    exit_d, exit_p = matching[-1]
                                else:
                                    exit_d, exit_p = sec_pts[0]
                            exit_points[idx_pt] = (exit_d, exit_p)
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(f"StlBackGrid: Failed finding exit point for {pt} ({e})\n")

            # Drill starts 6mm above surface along +normal to cleanly bore through the guide
            for idx_pt, pt in enumerate(grid_points):
                drill_start = pt + normal * 6.0
                pt_exit = exit_points.get(idx_pt, None)
                if pt_exit is not None:
                    exit_d, exit_p = pt_exit
                    hole_len = max(drill_depth, exit_d + 2.0)
                else:
                    hole_len = drill_depth

                # 1. Drill clearance hole
                try:
                    cyl = Part.makeCylinder(radius, hole_len + 6.0, drill_start, -normal)
                    base_shape = base_shape.cut(cyl)
                except Exception as e:
                    FreeCAD.Console.PrintWarning(f"StlBackGrid: Failed to drill hole at {pt} ({e})\n")

                # 2. Cut counterbore
                if has_counterbore:
                    try:
                        if cb_other_side and pt_exit is not None:
                            exit_d, exit_p = pt_exit
                            eff_depth = min(cb_depth, max(0.2, exit_d - 0.5)) if exit_d > 0.5 else cb_depth
                            cb_start = exit_p - normal * 1.0
                            cb_cyl = Part.makeCylinder(cb_radius, eff_depth + 1.0, cb_start, normal)
                        else:
                            cb_cyl = Part.makeCylinder(cb_radius, cb_depth + 6.0, drill_start, -normal)
                        base_shape = base_shape.cut(cb_cyl)
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(f"StlBackGrid: Failed to counterbore hole at {pt} ({e})\n")

        obj.Shape = base_shape

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


class ViewProviderStlBackGrid:
    """ViewProvider for StlBackGrid feature."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.ViewObject = vobj

    def updateData(self, fp, prop):
        pass

    def getDisplayModes(self, obj):
        return ["Shaded", "Wireframe", "Points"]

    def getDefaultDisplayMode(self):
        return "Shaded"

    def setDisplayMode(self, mode):
        return mode

    def getIcon(self):
        if os.path.exists(ICON_PATH):
            return ICON_PATH
        return ":/icons/Part_Feature.svg"

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def makeStlBackGridFeature(name="StlBackGrid", doc=None, base_obj=None, back_face=""):
    """Factory function to instantiate and register a StlBackGrid feature in the document."""
    if doc is None:
        doc = FreeCAD.ActiveDocument
    if doc is None:
        doc = FreeCAD.newDocument()

    obj = doc.addObject("Part::FeaturePython", name)
    StlBackGridFeature(obj)
    if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
        ViewProviderStlBackGrid(obj.ViewObject)

    if base_obj is not None:
        obj.BaseObject = base_obj
    if back_face:
        obj.BackFace = back_face

    doc.recompute()
    return obj
