"""Alignment guide loading, cutter creation, and plane placement."""

from __future__ import annotations

import math
import os

import FreeCAD
import Mesh
import Part

from freecad.tnuts_workbench.core.utils import GUIDES_DIR


def load_guide_file(filepath: str | None, scale: float = 1.0) -> Part.Shape | None:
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
        return load_stl_as_shape(filepath, scale=scale)
    except Exception as e:
        FreeCAD.Console.PrintError(
            f"StlBackGrid: Failed to load guide file '{filepath}': {e}\n"
        )
        return None


def load_stl_as_shape(filepath: str | None, scale: float = 1.0) -> Part.Shape | None:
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
        FreeCAD.Console.PrintError(
            f"StlBackGrid: Failed to load STL '{filepath}': {e}\n"
        )
        return None


_GUIDE_SHAPE_CACHE: dict[tuple[str, str, float], tuple[Part.Shape, str]] = {}


def load_alignment_guide(
    guide_type: str, custom_file: str | None = None, scale: float = 1.0
) -> tuple[Part.Shape | None, str | None]:
    """
    Resolves and loads the alignment guide model or custom STL.
    Returns (shape, guide_kind), where guide_kind in ('vertical', 'horizontal', 'top', 'custom').
    """
    cache_key = (guide_type, custom_file or "", float(scale))
    if cache_key in _GUIDE_SHAPE_CACHE:
        cached_shape, cached_kind = _GUIDE_SHAPE_CACHE[cache_key]
        return cached_shape.copy(), cached_kind

    result: tuple[Part.Shape, str] | None = None
    if guide_type == "Vertical (Side)":
        for ext in (".step", ".stl"):
            p = os.path.join(GUIDES_DIR, f"alignment-guide-side-vertical{ext}")
            if os.path.isfile(p):
                s = load_guide_file(p, scale)
                if s:
                    result = (s, "vertical")
                    break
    elif guide_type == "Horizontal (Side)":
        for ext in (".step", ".stl"):
            p = os.path.join(GUIDES_DIR, f"alignment-guide-side-horizontal{ext}")
            if os.path.isfile(p):
                s = load_guide_file(p, scale)
                if s:
                    result = (s, "horizontal")
                    break
    elif guide_type == "Top":
        for ext in (".step", ".stl"):
            p = os.path.join(GUIDES_DIR, f"alignment-guide-top{ext}")
            if os.path.isfile(p):
                s = load_guide_file(p, scale)
                if s:
                    result = (s, "top")
                    break
    elif guide_type == "Custom STL":
        if custom_file and os.path.isfile(custom_file):
            s = load_guide_file(custom_file, scale=scale)
            if s:
                result = (s, "custom")

    if result is not None:
        if len(_GUIDE_SHAPE_CACHE) > 32:
            _GUIDE_SHAPE_CACHE.clear()
        _GUIDE_SHAPE_CACHE[cache_key] = (result[0].copy(), result[1])
        return result[0], result[1]
    return None, None


def create_guide_oval_cutter(
    guide_kind: str,
    recess_depth: float = 0.8,
    scale: float = 1.0,
    clearance: float = 0.0,
    margin: float = 0.5,
) -> Part.Shape | None:
    """
    Creates a 20 x 10 mm oval (stadium / slot) prismatic solid cutter (5 mm end radii
    connected by 10 mm straight sides) suitable for cutting a glue-in pocket into
    the mounting surface.
    """
    recess_depth = float(recess_depth)
    scale = float(scale)
    clearance = float(clearance)
    margin = float(margin)
    depth_total = recess_depth + margin

    if guide_kind == "vertical":
        r = (5.0 + clearance) * scale
        d = 5.0 * scale
        arc1 = Part.Arc(
            FreeCAD.Vector(r, 0, -d),
            FreeCAD.Vector(0, 0, -d - r),
            FreeCAD.Vector(-r, 0, -d),
        ).toShape()
        line1 = Part.LineSegment(
            FreeCAD.Vector(-r, 0, -d), FreeCAD.Vector(-r, 0, d)
        ).toShape()
        arc2 = Part.Arc(
            FreeCAD.Vector(-r, 0, d),
            FreeCAD.Vector(0, 0, d + r),
            FreeCAD.Vector(r, 0, d),
        ).toShape()
        line2 = Part.LineSegment(
            FreeCAD.Vector(r, 0, d), FreeCAD.Vector(r, 0, -d)
        ).toShape()
        wire = Part.Wire([arc1, line1, arc2, line2])
        face = Part.Face(wire)
        face.translate(FreeCAD.Vector(0, -margin, 0))
        return face.extrude(FreeCAD.Vector(0, depth_total, 0))

    if guide_kind == "horizontal":
        r = (5.0 + clearance) * scale
        d = 5.0 * scale
        arc1 = Part.Arc(
            FreeCAD.Vector(-d, 0, r),
            FreeCAD.Vector(-d - r, 0, 0),
            FreeCAD.Vector(-d, 0, -r),
        ).toShape()
        line1 = Part.LineSegment(
            FreeCAD.Vector(-d, 0, -r), FreeCAD.Vector(d, 0, -r)
        ).toShape()
        arc2 = Part.Arc(
            FreeCAD.Vector(d, 0, -r),
            FreeCAD.Vector(d + r, 0, 0),
            FreeCAD.Vector(d, 0, r),
        ).toShape()
        line2 = Part.LineSegment(
            FreeCAD.Vector(d, 0, r), FreeCAD.Vector(-d, 0, r)
        ).toShape()
        wire = Part.Wire([arc1, line1, arc2, line2])
        face = Part.Face(wire)
        face.translate(FreeCAD.Vector(0, -margin, 0))
        return face.extrude(FreeCAD.Vector(0, depth_total, 0))

    if guide_kind == "top":
        r = (5.0 + clearance) * scale
        d = 5.0 * scale
        arc1 = Part.Arc(
            FreeCAD.Vector(r, -d, 0),
            FreeCAD.Vector(0, -d - r, 0),
            FreeCAD.Vector(-r, -d, 0),
        ).toShape()
        line1 = Part.LineSegment(
            FreeCAD.Vector(-r, -d, 0), FreeCAD.Vector(-r, d, 0)
        ).toShape()
        arc2 = Part.Arc(
            FreeCAD.Vector(-r, d, 0),
            FreeCAD.Vector(0, d + r, 0),
            FreeCAD.Vector(r, d, 0),
        ).toShape()
        line2 = Part.LineSegment(
            FreeCAD.Vector(r, d, 0), FreeCAD.Vector(r, -d, 0)
        ).toShape()
        wire = Part.Wire([arc1, line1, arc2, line2])
        face = Part.Face(wire)
        face.translate(FreeCAD.Vector(0, 0, margin))
        return face.extrude(FreeCAD.Vector(0, 0, -depth_total))

    return None


def create_custom_guide_cutter(
    guide_shape: Part.Shape | None,
    recess_depth: float = 0.8,
    clearance: float = 0.0,
    margin: float = 0.5,
) -> Part.Shape | None:
    """
    Creates a prismatic solid cutter matching the outer XY footprint of a custom
    alignment guide shape, expanded by `clearance`.
    """
    if not guide_shape or guide_shape.isNull():
        return None

    recess_depth = float(recess_depth)
    clearance = float(clearance)
    margin = float(margin)
    depth_total = recess_depth + margin

    bb = guide_shape.BoundBox
    height = max(0.0, bb.ZMax - bb.ZMin)

    def _outer_faces_at_z(z_val: float) -> list[Part.Face]:
        try:
            wires = guide_shape.slice(FreeCAD.Vector(0, 0, 1), z_val)
        except Exception:
            return []
        raw_faces: list[Part.Face] = []
        for w in wires:
            if w.isClosed():
                w_flat = w.copy()
                w_flat.translate(FreeCAD.Vector(0, 0, -z_val))
                try:
                    f = Part.Face(w_flat)
                    if f.isValid() and f.Area > 1e-4:
                        raw_faces.append(f)
                except Exception:
                    pass
        raw_faces.sort(key=lambda f: f.Area, reverse=True)
        outer: list[Part.Face] = []
        for f in raw_faces:
            com = f.CenterOfMass
            com_2d = FreeCAD.Vector(com.x, com.y, 0.0)
            is_hole = False
            for parent in outer:
                try:
                    if parent.isInside(com_2d, 1e-3, True):
                        is_hole = True
                        break
                except Exception:
                    pass
            if not is_hole:
                outer.append(f)
        return outer

    best_faces: list[Part.Face] = []
    best_area = 0.0
    if height > 1e-4:
        z_candidates = [bb.ZMin + min(0.05, height * 0.1)]
        if height > 0.2:
            z_candidates.append(bb.ZMin + min(0.25, height * 0.5))
            z_candidates.append(
                bb.ZMin + min(max(recess_depth * 0.8, 0.1), height * 0.8)
            )
        seen_z: set[float] = set()
        for z_c in z_candidates:
            z_key = round(z_c, 4)
            if z_key in seen_z:
                continue
            seen_z.add(z_key)
            cand_faces = _outer_faces_at_z(z_c)
            area_sum = sum(f.Area for f in cand_faces)
            if area_sum > best_area:
                best_area = area_sum
                best_faces = cand_faces

    cutters: list[Part.Shape] = []
    for f in best_faces:
        f_clr = f.copy()
        if clearance > 1e-5:
            offset_ok = False
            try:
                off = f_clr.makeOffset2D(clearance)
                if off and not off.isNull():
                    if off.Faces:
                        f_clr = off.Faces[0]
                        offset_ok = True
                    elif off.Wires:
                        f_clr = Part.Face(off.Wires[0])
                        offset_ok = f_clr.isValid()
            except Exception:
                offset_ok = False

            if not offset_ok:
                fbb = f_clr.BoundBox
                w_x = max(1e-3, fbb.XMax - fbb.XMin)
                w_y = max(1e-3, fbb.YMax - fbb.YMin)
                cx = (fbb.XMin + fbb.XMax) / 2.0
                cy = (fbb.YMin + fbb.YMax) / 2.0
                mat = FreeCAD.Matrix()
                mat.move(FreeCAD.Vector(-cx, -cy, 0))
                mat.scale(
                    (w_x + 2.0 * clearance) / w_x,
                    (w_y + 2.0 * clearance) / w_y,
                    1.0,
                )
                mat.move(FreeCAD.Vector(cx, cy, 0))
                f_clr = f_clr.transformGeometry(mat)

        z_shift = margin - f_clr.BoundBox.ZMin
        f_clr.translate(FreeCAD.Vector(0, 0, z_shift))
        cutters.append(f_clr.extrude(FreeCAD.Vector(0, 0, -depth_total)))

    if cutters:
        cutter_shape = cutters[0]
        for c in cutters[1:]:
            try:
                cutter_shape = cutter_shape.fuse(c)
            except Exception:
                pass
        return cutter_shape

    w_x = max(0.1, (bb.XMax - bb.XMin) + 2.0 * clearance)
    w_y = max(0.1, (bb.YMax - bb.YMin) + 2.0 * clearance)
    return Part.makeBox(
        w_x,
        w_y,
        depth_total,
        FreeCAD.Vector(bb.XMin - clearance, bb.YMin - clearance, -recess_depth),
    )


def place_guide_on_plane(
    shape: Part.Shape,
    guide_kind: str,
    point: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    u_axis: FreeCAD.Vector,
    v_axis: FreeCAD.Vector,
    sink_depth: float = 0.2,
    rotation_deg: float = 0.0,
) -> Part.Shape:
    """
    Places an alignment guide or custom STL onto a plane at `point`,
    with thickness protruding along +normal, sunk into surface by `sink_depth`.
    """
    sink_depth = float(sink_depth)
    p_sunk = point - normal * sink_depth

    if rotation_deg != 0.0:
        rad = math.radians(float(rotation_deg))
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        u_rot = (u_axis * cos_a + v_axis * sin_a).normalize()
        v_rot = (normal.cross(u_rot)).normalize()
        u_axis = u_rot
        v_axis = v_rot

    if guide_kind in ("vertical", "horizontal"):
        mat = FreeCAD.Matrix(
            u_axis.x, -normal.x, v_axis.x, p_sunk.x,
            u_axis.y, -normal.y, v_axis.y, p_sunk.y,
            u_axis.z, -normal.z, v_axis.z, p_sunk.z,
            0.0, 0.0, 0.0, 1.0,
        )
    else:
        mat = FreeCAD.Matrix(
            u_axis.x, v_axis.x, normal.x, p_sunk.x,
            u_axis.y, v_axis.y, normal.y, p_sunk.y,
            u_axis.z, v_axis.z, normal.z, p_sunk.z,
            0.0, 0.0, 0.0, 1.0,
        )

    base_plc = FreeCAD.Placement(mat)
    instance = shape.copy()
    instance.Placement = base_plc
    return instance


def place_shape_on_plane(
    shape: Part.Shape,
    point: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    u_axis: FreeCAD.Vector,
    v_axis: FreeCAD.Vector,
    rotation_deg: float = 0.0,
) -> Part.Shape:
    """Backwards-compatible wrapper around place_guide_on_plane for custom shapes/STLs."""
    return place_guide_on_plane(
        shape=shape,
        guide_kind="custom",
        point=point,
        normal=normal,
        u_axis=u_axis,
        v_axis=v_axis,
        sink_depth=0.0,
        rotation_deg=rotation_deg,
    )
