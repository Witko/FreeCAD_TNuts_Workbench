"""Shape extraction, face lookup, and coordinate system utilities."""

from __future__ import annotations

from typing import Any

import FreeCAD
import Part

from freecad.tnuts_workbench.core.utils import to_vector


def get_base_shape(base_obj: Any) -> Part.Shape | None:
    """
    Extracts or converts a BaseObject (Part::Feature, Mesh::Feature, PartDesign::Body, etc.)
    into a Part.Shape solid.
    """
    if not base_obj:
        return None
    # If base_obj is inside a PartDesign Body, resolve to the parent Body
    if hasattr(base_obj, "getParentGeoFeatureGroup") and base_obj.getParentGeoFeatureGroup():
        parent_group = base_obj.getParentGeoFeatureGroup()
        if hasattr(parent_group, "Shape") and not parent_group.Shape.isNull():
            base_obj = parent_group
    # If base_obj has a Tip (PartDesign::Body)
    if (
        hasattr(base_obj, "Tip")
        and base_obj.Tip
        and hasattr(base_obj.Tip, "Shape")
        and not base_obj.Tip.Shape.isNull()
    ):
        return base_obj.Tip.Shape.copy()
    if hasattr(base_obj, "Shape") and not base_obj.Shape.isNull():
        return base_obj.Shape.copy()
    if hasattr(base_obj, "Mesh"):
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


def find_face_at_point(
    shape: Part.Shape, pt: Any, tol: float = 1e-3
) -> tuple[Part.Face | None, int, float]:
    """
    Finds the face in `shape` that contains or is closest to 3D point `pt`.
    Uses two-pass bounding-box pruning for fast sub-millisecond lookup.
    Returns (face, face_index, distance).
    """
    vec_pt = to_vector(pt)
    if vec_pt is None or not hasattr(shape, "Faces") or not shape.Faces:
        return None, -1, float("inf")
    v_pt = Part.Vertex(vec_pt)
    min_d = float("inf")
    best_face = None
    best_idx = -1

    # Pass 1: check faces whose bounding box is within 2.0 mm
    margin = 2.0
    for i, f in enumerate(shape.Faces):
        bb = f.BoundBox
        if (
            bb.XMin - margin <= vec_pt.x <= bb.XMax + margin
            and bb.YMin - margin <= vec_pt.y <= bb.YMax + margin
            and bb.ZMin - margin <= vec_pt.z <= bb.ZMax + margin
        ):
            d, _, _ = f.distToShape(v_pt)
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
        dx = max(bb.XMin - vec_pt.x, 0.0, vec_pt.x - bb.XMax)
        dy = max(bb.YMin - vec_pt.y, 0.0, vec_pt.y - bb.YMax)
        dz = max(bb.ZMin - vec_pt.z, 0.0, vec_pt.z - bb.ZMax)
        d_box_sq = dx * dx + dy * dy + dz * dz
        if d_box_sq < min_d * min_d:
            d, _, _ = f.distToShape(v_pt)
            if d < min_d:
                min_d = d
                best_face = f
                best_idx = i
                if d < tol:
                    break

    return best_face, best_idx, min_d


def get_face_coordinate_system(
    shape_or_face: Any, face: Any = None, flip_normal: bool = False
) -> tuple[FreeCAD.Vector, FreeCAD.Vector, FreeCAD.Vector, FreeCAD.Vector]:
    """
    Computes a stable orthonormal coordinate frame (normal, center, u_axis, v_axis)
    for a given face. If the face is part of a mesh/tessellated shape with multiple coplanar
    facets, finds all coplanar facets to locate the true geometric center and bounds
    of the back panel.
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
                if fnorm.dot(normal) > 0.95:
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
