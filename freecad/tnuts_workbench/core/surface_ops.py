"""Surface processing operations (protrusion trimming and automatic hole filling)."""

from __future__ import annotations

import FreeCAD
import Part


def cut_protrusions_from_plane(
    shape: Part.Shape, center: FreeCAD.Vector, normal: FreeCAD.Vector
) -> Part.Shape:
    """
    Trims anything extending past the back plane, flattening/leveling
    the back surface to a clean plane.
    Constructs a cutting box extending outwards in the direction of +normal.
    """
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
        0.0, 0.0, 0.0, 1.0,
    )
    cutter = Part.makeBox(diag, diag, diag)
    cutter.Placement = FreeCAD.Placement(mat)

    try:
        trimmed = shape.cut(cutter)
        if trimmed and not trimmed.isNull() and trimmed.Volume > 1e-6:
            return trimmed
    except Exception as e:
        FreeCAD.Console.PrintWarning(
            f"StlBackGrid: Protrusion cut failed ({e}), keeping base shape.\n"
        )
    return shape


def fill_holes_on_face(
    shape: Part.Shape,
    face: Part.Face,
    center: FreeCAD.Vector,
    normal: FreeCAD.Vector,
    depth: float = 0.0,
) -> Part.Shape:
    """
    Fills existing through-holes or recesses on the back panel.
    Only fills inner hole wires; if no holes exist on the face, leaves shape untouched.
    """
    if not face.Wires or len(face.Wires) <= 1:
        return shape

    wires = sorted(face.Wires, key=lambda w: w.BoundBox.DiagonalLength, reverse=True)
    inner_wires = wires[1:]

    plugs = []
    bb = shape.BoundBox
    corners = [
        FreeCAD.Vector(x, y, z)
        for x in (bb.XMin, bb.XMax)
        for y in (bb.YMin, bb.YMax)
        for z in (bb.ZMin, bb.ZMax)
    ]
    n_projs = [c.dot(normal) for c in corners]
    bb_thickness = max(max(n_projs) - min(n_projs), 1.0)
    max_ray = max(bb.DiagonalLength + 20.0, 100.0)

    for hole_wire in inner_wires:
        try:
            hole_face = Part.Face(hole_wire)
            if depth <= 0.0:
                fill_dist = bb_thickness
                try:
                    hc = hole_face.CenterOfMass
                    line = Part.LineSegment(
                        hc + normal * 0.5, hc - normal * max_ray
                    ).toShape()
                    sec = shape.section(line)
                    floor_ds = [
                        (center - v.Point).dot(normal)
                        for v in sec.Vertexes
                        if (center - v.Point).dot(normal) > 0.1
                    ]
                    if floor_ds:
                        fill_dist = min(floor_ds)
                except Exception:
                    pass
            else:
                fill_dist = float(depth)
            plug = hole_face.extrude(-normal * fill_dist)
            plugs.append(plug)
        except Exception:
            pass

    if plugs:
        fused_ok = False
        if len(plugs) > 1:
            try:
                fused = shape.fuse(Part.Compound(plugs))
                if fused and fused.isValid() and getattr(fused, "Volume", 0) > 1e-6:
                    shape = fused
                    fused_ok = True
            except Exception:
                fused_ok = False
        if not fused_ok:
            for plug in plugs:
                try:
                    shape = shape.fuse(plug)
                except Exception:
                    pass
    return shape
