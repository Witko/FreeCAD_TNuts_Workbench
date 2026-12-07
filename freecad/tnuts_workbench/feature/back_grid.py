"""FreeCAD FeaturePython proxy and ViewProvider for StlBackGrid."""

from __future__ import annotations

import os
from typing import Any

import FreeCAD
import Part

from freecad.tnuts_workbench.core.grid import compute_grid_points
from freecad.tnuts_workbench.core.guides import (
    create_custom_guide_cutter,
    create_guide_oval_cutter,
    load_alignment_guide,
    place_guide_on_plane,
)
from freecad.tnuts_workbench.core.recess import fill_selected_recesses
from freecad.tnuts_workbench.core.shape_utils import (
    find_face_at_point,
    get_base_shape,
    get_face_coordinate_system,
)
from freecad.tnuts_workbench.core.surface_ops import (
    cut_protrusions_from_plane,
    fill_holes_on_face,
)
from freecad.tnuts_workbench.core.utils import ICON_PATH, to_vector
from freecad.tnuts_workbench.models import parse_recess_list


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

    def __init__(self, obj: Any) -> None:
        self._mesh_cache: tuple[Any, Part.Shape] | None = None
        obj.Proxy = self
        self.initProperties(obj)

    def initProperties(self, obj: Any) -> None:
        # Base geometry
        if not hasattr(obj, "BaseObject"):
            obj.addProperty("App::PropertyLink", "BaseObject", "Base", "Base object to modify")
        if not hasattr(obj, "BackFace"):
            obj.addProperty(
                "App::PropertyString",
                "BackFace",
                "Base",
                "Sub-element name of the back face (e.g. Face1)",
            )
        if not hasattr(obj, "PickPoint"):
            obj.addProperty(
                "App::PropertyVector",
                "PickPoint",
                "Base",
                "3D surface pick point on back face",
            )
            obj.PickPoint = FreeCAD.Vector(0.0, 0.0, 0.0)
        if not hasattr(obj, "FlipNormal"):
            obj.addProperty(
                "App::PropertyBool",
                "FlipNormal",
                "Base",
                "Flip normal direction of back plane",
            )
            obj.FlipNormal = False

        # Surface processing
        if not hasattr(obj, "FillHoles"):
            obj.addProperty(
                "App::PropertyBool",
                "FillHoles",
                "Surface Processing",
                "Fill holes/recesses on back surface",
            )
            obj.FillHoles = False
        if not hasattr(obj, "FillDepth"):
            obj.addProperty(
                "App::PropertyLength",
                "FillDepth",
                "Surface Processing",
                "Hole fill depth (0 = auto)",
            )
            obj.FillDepth = 0.0
        if not hasattr(obj, "FilledHolesList"):
            obj.addProperty(
                "App::PropertyString",
                "FilledHolesList",
                "Surface Processing",
                "JSON list of interactive filled hole/recess specifications",
            )
            obj.FilledHolesList = "[]"
        if not hasattr(obj, "CutProtrusions"):
            obj.addProperty(
                "App::PropertyBool",
                "CutProtrusions",
                "Surface Processing",
                "Trim protrusions / level back plane",
            )
            obj.CutProtrusions = False

        # Alignment Guide / Second STL Attachment
        if not hasattr(obj, "AttachmentStyle"):
            obj.addProperty(
                "App::PropertyEnumeration",
                "AttachmentStyle",
                "Alignment Guide",
                "Attachment style for alignment guides",
            )
            obj.AttachmentStyle = ["Fuse Guide", "Cut Recess", "None"]
            obj.AttachmentStyle = "Fuse Guide"
        if not hasattr(obj, "RecessDepth"):
            obj.addProperty(
                "App::PropertyLength",
                "RecessDepth",
                "Alignment Guide",
                "Depth of cut recess for glue-in alignment",
            )
            obj.RecessDepth = 0.8
        if not hasattr(obj, "RecessClearance"):
            obj.addProperty(
                "App::PropertyLength",
                "RecessClearance",
                "Alignment Guide",
                "Perimeter clearance added to the cut recess pocket for glue-in fit",
            )
            obj.RecessClearance = 0.0
        if not hasattr(obj, "GuideType"):
            obj.addProperty(
                "App::PropertyEnumeration",
                "GuideType",
                "Alignment Guide",
                "Skadis alignment guide type",
            )
            obj.GuideType = ["Vertical (Side)", "Horizontal (Side)", "Top", "Custom STL", "None"]
            obj.GuideType = "Vertical (Side)"
        if not hasattr(obj, "HardwareVersion"):
            obj.addProperty(
                "App::PropertyEnumeration",
                "HardwareVersion",
                "Alignment Guide",
                "Hardware screw version (M2 or M2.5)",
            )
            obj.HardwareVersion = ["M2.5", "M2"]
            obj.HardwareVersion = "M2.5"
        if not hasattr(obj, "SinkDepth"):
            obj.addProperty(
                "App::PropertyLength",
                "SinkDepth",
                "Alignment Guide",
                "Depth to sink guide into surface",
            )
            obj.SinkDepth = 0.2
        if not hasattr(obj, "SecondStlFile"):
            obj.addProperty(
                "App::PropertyFile",
                "SecondStlFile",
                "Alignment Guide",
                "Path to custom STL file",
            )
            obj.SecondStlFile = ""
        if not hasattr(obj, "AttachSecondStl"):
            obj.addProperty(
                "App::PropertyBool",
                "AttachSecondStl",
                "Alignment Guide",
                "Attach guide/STL onto back surface",
            )
            obj.AttachSecondStl = True
        if not hasattr(obj, "SecondStlScale"):
            obj.addProperty(
                "App::PropertyFloat",
                "SecondStlScale",
                "Alignment Guide",
                "Scale factor for custom STL",
            )
            obj.SecondStlScale = 1.0
        if not hasattr(obj, "SecondStlRotation"):
            obj.addProperty(
                "App::PropertyFloat",
                "SecondStlRotation",
                "Alignment Guide",
                "Rotation angle around normal (deg)",
            )
            obj.SecondStlRotation = 0.0

        # Grid Pattern
        if not hasattr(obj, "GridType"):
            obj.addProperty(
                "App::PropertyEnumeration",
                "GridType",
                "Grid",
                "Grid spacing calculation type",
            )
            obj.GridType = ["Skadis", "Custom"]
            obj.GridType = "Skadis"
        if not hasattr(obj, "Rows"):
            obj.addProperty("App::PropertyInteger", "Rows", "Grid", "Number of grid rows")
            obj.Rows = 2
        if not hasattr(obj, "Columns"):
            obj.addProperty("App::PropertyInteger", "Columns", "Grid", "Number of grid columns")
            obj.Columns = 2
        if not hasattr(obj, "SkadisRowSpacing"):
            obj.addProperty(
                "App::PropertyInteger",
                "SkadisRowSpacing",
                "Grid",
                "Row distance in Skadis rows (1 row = 20mm)",
            )
            obj.SkadisRowSpacing = 1
        if not hasattr(obj, "SkadisColSpacing"):
            obj.addProperty(
                "App::PropertyInteger",
                "SkadisColSpacing",
                "Grid",
                "Column distance in Skadis cols (1 col = 40mm)",
            )
            obj.SkadisColSpacing = 1
        if not hasattr(obj, "StaggerRows"):
            obj.addProperty(
                "App::PropertyBool",
                "StaggerRows",
                "Grid",
                "Stagger alternate rows (Skadis 20mm shift)",
            )
            obj.StaggerRows = True
        if not hasattr(obj, "RowSpacing"):
            obj.addProperty(
                "App::PropertyLength",
                "RowSpacing",
                "Grid",
                "Custom spacing between rows (Y in mm)",
            )
            obj.RowSpacing = 20.0
        if not hasattr(obj, "ColumnSpacing"):
            obj.addProperty(
                "App::PropertyLength",
                "ColumnSpacing",
                "Grid",
                "Custom spacing between columns (X in mm)",
            )
            obj.ColumnSpacing = 20.0
        if not hasattr(obj, "OffsetX"):
            obj.addProperty(
                "App::PropertyDistance", "OffsetX", "Grid", "Grid offset along X axis"
            )
            obj.OffsetX = 0.0
        if not hasattr(obj, "OffsetY"):
            obj.addProperty(
                "App::PropertyDistance", "OffsetY", "Grid", "Grid offset along Y axis"
            )
            obj.OffsetY = 0.0
        if not hasattr(obj, "CenterGrid"):
            obj.addProperty(
                "App::PropertyBool", "CenterGrid", "Grid", "Center grid on back face"
            )
            obj.CenterGrid = True

        # Hole Drilling
        if not hasattr(obj, "DrillHoles"):
            obj.addProperty(
                "App::PropertyBool",
                "DrillHoles",
                "Drilling",
                "Drill holes at grid positions",
            )
            obj.DrillHoles = True
        if not hasattr(obj, "HoleDiameter"):
            obj.addProperty(
                "App::PropertyLength",
                "HoleDiameter",
                "Drilling",
                "Diameter of drilled holes",
            )
            obj.HoleDiameter = 2.8  # Default for M2.5
        if not hasattr(obj, "HoleDepth"):
            obj.addProperty(
                "App::PropertyLength", "HoleDepth", "Drilling", "Depth of drilled holes"
            )
            obj.HoleDepth = 10.0
        if not hasattr(obj, "HoleThrough"):
            obj.addProperty(
                "App::PropertyBool",
                "HoleThrough",
                "Drilling",
                "Drill through the entire part",
            )
            obj.HoleThrough = False
        if not hasattr(obj, "Counterbore"):
            obj.addProperty(
                "App::PropertyBool",
                "Counterbore",
                "Drilling",
                "Drill counterbore for mounting holes",
            )
            obj.Counterbore = False
        if not hasattr(obj, "CounterboreDiameter"):
            obj.addProperty(
                "App::PropertyLength",
                "CounterboreDiameter",
                "Drilling",
                "Diameter of counterbore",
            )
            obj.CounterboreDiameter = 5.5
        if not hasattr(obj, "CounterboreDepth"):
            obj.addProperty(
                "App::PropertyLength",
                "CounterboreDepth",
                "Drilling",
                "Depth of counterbore",
            )
            obj.CounterboreDepth = 2.5
        if not hasattr(obj, "CounterboreOtherSide"):
            obj.addProperty(
                "App::PropertyBool",
                "CounterboreOtherSide",
                "Drilling",
                "Drill counterbore from opposite side of part",
            )
            obj.CounterboreOtherSide = True

    def _resolve_back_face(
        self, obj: Any, base_shape: Part.Shape
    ) -> Part.Face | None:
        sub = str(getattr(obj, "BackFace", "")).strip()
        pick_pt = to_vector(getattr(obj, "PickPoint", None))
        has_pick_pt = (
            pick_pt is not None and hasattr(pick_pt, "Length") and pick_pt.Length > 1e-6
        )

        if not sub and not has_pick_pt:
            return None

        face = None
        if has_pick_pt:
            best_f, _, dist = find_face_at_point(base_shape, pick_pt)
            if best_f is not None and dist < 5.0:
                face = best_f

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

        if (face is None or face.isNull()) and has_pick_pt:
            best_f, _, _ = find_face_at_point(base_shape, pick_pt)
            if best_f is not None:
                face = best_f

        if face is None or face.isNull():
            return None
        return face

    def _apply_surface_processing(
        self,
        obj: Any,
        base_shape: Part.Shape,
        face: Part.Face,
        normal: FreeCAD.Vector,
        center: FreeCAD.Vector,
    ) -> Part.Shape:
        if getattr(obj, "CutProtrusions", False):
            base_shape = cut_protrusions_from_plane(base_shape, center, normal)

        if getattr(obj, "FillHoles", False):
            depth = float(getattr(obj, "FillDepth", 0.0))
            base_shape = fill_holes_on_face(base_shape, face, center, normal, depth=depth)

        fills_json = str(getattr(obj, "FilledHolesList", "[]")).strip()
        if fills_json:
            try:
                specs = parse_recess_list(fills_json)
                if specs:
                    base_shape = fill_selected_recesses(base_shape, normal, center, specs)
            except Exception as e:
                FreeCAD.Console.PrintWarning(
                    f"StlBackGrid: Failed to apply interactive hole fills ({e})\n"
                )
        return base_shape

    def _compute_grid(
        self,
        obj: Any,
        center: FreeCAD.Vector,
        u_axis: FreeCAD.Vector,
        v_axis: FreeCAD.Vector,
    ) -> list[FreeCAD.Vector]:
        return compute_grid_points(
            center=center,
            u_axis=u_axis,
            v_axis=v_axis,
            rows=max(1, int(getattr(obj, "Rows", 2))),
            cols=max(1, int(getattr(obj, "Columns", 1))),
            row_spacing=float(getattr(obj, "RowSpacing", 20.0)),
            col_spacing=float(getattr(obj, "ColumnSpacing", 40.0)),
            offset_x=float(getattr(obj, "OffsetX", 0.0)),
            offset_y=float(getattr(obj, "OffsetY", 0.0)),
            center_grid=bool(getattr(obj, "CenterGrid", True)),
            grid_type=str(getattr(obj, "GridType", "Skadis")),
            skadis_row_dist=int(getattr(obj, "SkadisRowSpacing", 1)),
            skadis_col_dist=int(getattr(obj, "SkadisColSpacing", 1)),
            stagger=bool(getattr(obj, "StaggerRows", True)),
        )

    def _apply_guides(
        self,
        obj: Any,
        base_shape: Part.Shape,
        grid_points: list[FreeCAD.Vector],
        normal: FreeCAD.Vector,
        u_axis: FreeCAD.Vector,
        v_axis: FreeCAD.Vector,
    ) -> Part.Shape:
        att_style = str(getattr(obj, "AttachmentStyle", "Fuse Guide"))
        attach_second = bool(getattr(obj, "AttachSecondStl", True)) and (att_style != "None")
        if not attach_second:
            return base_shape

        guide_type = str(getattr(obj, "GuideType", "Vertical (Side)"))
        if guide_type == "None":
            return base_shape

        custom_stl = str(getattr(obj, "SecondStlFile", "")).strip()
        scale = float(getattr(obj, "SecondStlScale", 1.0))
        rot_deg = float(getattr(obj, "SecondStlRotation", 0.0))
        sink_depth = float(getattr(obj, "SinkDepth", 0.2))
        recess_depth = float(getattr(obj, "RecessDepth", 0.8))

        _BUILTIN_GUIDE_KINDS = {
            "Vertical (Side)": "vertical",
            "Horizontal (Side)": "horizontal",
            "Top": "top",
        }

        if att_style == "Cut Recess":
            clearance = float(getattr(obj, "RecessClearance", 0.0))
            guide_kind = _BUILTIN_GUIDE_KINDS.get(guide_type)
            cutter_shape: Part.Shape | None = None
            if guide_kind is not None:
                cutter_shape = create_guide_oval_cutter(
                    guide_kind=guide_kind,
                    recess_depth=recess_depth,
                    scale=scale,
                    clearance=clearance,
                    margin=0.5,
                )
            else:
                guide_shape, guide_kind = load_alignment_guide(
                    guide_type, custom_file=custom_stl, scale=scale
                )
                if guide_shape and not guide_shape.isNull() and guide_kind:
                    cutter_shape = create_custom_guide_cutter(
                        guide_shape=guide_shape,
                        recess_depth=recess_depth,
                        clearance=clearance,
                        margin=0.5,
                    )

            if cutter_shape and not cutter_shape.isNull() and guide_kind:
                cutter_instances = [
                    place_guide_on_plane(
                        shape=cutter_shape,
                        guide_kind=guide_kind,
                        point=pt,
                        normal=normal,
                        u_axis=u_axis,
                        v_axis=v_axis,
                        sink_depth=0.0,
                        rotation_deg=rot_deg,
                    )
                    for pt in grid_points
                ]
                if cutter_instances:
                    cut_ok = False
                    if len(cutter_instances) > 1:
                        try:
                            res = base_shape.cut(Part.Compound(cutter_instances))
                            if res and not res.isNull() and res.isValid():
                                base_shape = res
                                cut_ok = True
                        except Exception:
                            cut_ok = False
                    if not cut_ok:
                        for inst in cutter_instances:
                            try:
                                base_shape = base_shape.cut(inst)
                            except Exception as e:
                                FreeCAD.Console.PrintWarning(
                                    f"StlBackGrid: Failed to cut alignment recess ({e})\n"
                                )
        else:
            guide_shape, guide_kind = load_alignment_guide(
                guide_type, custom_file=custom_stl, scale=scale
            )
            if not guide_shape or guide_shape.isNull() or not guide_kind:
                return base_shape

            guide_instances = [
                place_guide_on_plane(
                    shape=guide_shape,
                    guide_kind=guide_kind,
                    point=pt,
                    normal=normal,
                    u_axis=u_axis,
                    v_axis=v_axis,
                    sink_depth=sink_depth,
                    rotation_deg=rot_deg,
                )
                for pt in grid_points
            ]
            if guide_instances:
                fused_ok = False
                try:
                    res = base_shape.fuse(Part.Compound(guide_instances))
                    if res and not res.isNull() and res.isValid():
                        base_shape = res
                        fused_ok = True
                except Exception:
                    fused_ok = False
                if not fused_ok:
                    fused_guides = guide_instances[0]
                    for inst in guide_instances[1:]:
                        try:
                            fused_guides = fused_guides.fuse(inst)
                        except Exception:
                            pass
                    try:
                        base_shape = base_shape.fuse(fused_guides)
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(
                            f"StlBackGrid: Failed to fuse alignment guides ({e})\n"
                        )
        return base_shape

    def _apply_drilling(
        self,
        obj: Any,
        base_shape: Part.Shape,
        grid_points: list[FreeCAD.Vector],
        normal: FreeCAD.Vector,
    ) -> Part.Shape:
        if not getattr(obj, "DrillHoles", True):
            return base_shape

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

        exit_points: dict[int, tuple[float, FreeCAD.Vector]] = {}
        if has_counterbore and cb_other_side:
            max_search = base_shape.BoundBox.DiagonalLength * 1.5 + 50.0
            for idx_pt, pt in enumerate(grid_points):
                try:
                    line = Part.LineSegment(
                        pt + normal * 2.0, pt - normal * max_search
                    ).toShape()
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
                            matching = [
                                item for item in sec_pts if item[0] <= drill_depth + 1.0
                            ]
                            if matching:
                                exit_d, exit_p = matching[-1]
                            else:
                                exit_d, exit_p = sec_pts[0]
                        exit_points[idx_pt] = (exit_d, exit_p)
                except Exception as e:
                    FreeCAD.Console.PrintWarning(
                        f"StlBackGrid: Failed finding exit point for {pt} ({e})\n"
                    )

        cutters: list[Part.Shape] = []
        for idx_pt, pt in enumerate(grid_points):
            drill_start = pt + normal * 6.0
            pt_exit = exit_points.get(idx_pt)
            if pt_exit is not None:
                exit_d, _ = pt_exit
                hole_len = max(drill_depth, exit_d + 2.0)
            else:
                hole_len = drill_depth

            try:
                cyl = Part.makeCylinder(radius, hole_len + 6.0, drill_start, -normal)
                cutters.append(cyl)
            except Exception as e:
                FreeCAD.Console.PrintWarning(
                    f"StlBackGrid: Failed to create drill cylinder at {pt} ({e})\n"
                )

            if has_counterbore:
                try:
                    if cb_other_side and pt_exit is not None:
                        exit_d, exit_p = pt_exit
                        eff_depth = (
                            min(cb_depth, max(0.2, exit_d - 0.5))
                            if exit_d > 0.5
                            else cb_depth
                        )
                        cb_start = exit_p - normal * 1.0
                        cb_cyl = Part.makeCylinder(
                            cb_radius, eff_depth + 1.0, cb_start, normal
                        )
                    else:
                        cb_cyl = Part.makeCylinder(
                            cb_radius, cb_depth + 6.0, drill_start, -normal
                        )
                    cutters.append(cb_cyl)
                except Exception as e:
                    FreeCAD.Console.PrintWarning(
                        f"StlBackGrid: Failed to create counterbore cylinder at {pt} ({e})\n"
                    )

        if cutters:
            cut_ok = False
            if len(cutters) > 1:
                try:
                    res = base_shape.cut(Part.Compound(cutters))
                    if res and not res.isNull() and res.isValid():
                        base_shape = res
                        cut_ok = True
                except Exception:
                    cut_ok = False
            if not cut_ok:
                for cutter in cutters:
                    try:
                        base_shape = base_shape.cut(cutter)
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(
                            f"StlBackGrid: Failed to drill/counterbore ({e})\n"
                        )

        return base_shape

    def _get_cached_base_shape(self, base_obj: Any) -> Part.Shape | None:
        if hasattr(base_obj, "Mesh"):
            m = base_obj.Mesh
            bb = m.BoundBox
            cache_key = (
                getattr(base_obj, "Name", ""),
                m.CountFacets,
                m.CountPoints,
                round(bb.XMin, 3),
                round(bb.YMin, 3),
                round(bb.ZMin, 3),
                round(bb.XMax, 3),
                round(bb.YMax, 3),
                round(bb.ZMax, 3),
            )
            cached = getattr(self, "_mesh_cache", None)
            if cached is not None and cached[0] == cache_key:
                return cached[1].copy()
            shape = get_base_shape(base_obj)
            if shape is not None:
                self._mesh_cache = (cache_key, shape.copy())
            return shape
        return get_base_shape(base_obj)

    def execute(self, obj: Any) -> None:
        if not hasattr(obj, "BaseObject") or obj.BaseObject is None:
            return

        base_shape = self._get_cached_base_shape(obj.BaseObject)
        if base_shape is None or not hasattr(base_shape, "Faces") or not base_shape.Faces:
            return

        face = self._resolve_back_face(obj, base_shape)
        if face is None:
            obj.Shape = base_shape
            return

        flip_norm = bool(getattr(obj, "FlipNormal", False))
        normal, center, u_axis, v_axis = get_face_coordinate_system(
            base_shape, face, flip_normal=flip_norm
        )

        base_shape = self._apply_surface_processing(obj, base_shape, face, normal, center)
        grid_points = self._compute_grid(obj, center, u_axis, v_axis)
        base_shape = self._apply_guides(obj, base_shape, grid_points, normal, u_axis, v_axis)
        base_shape = self._apply_drilling(obj, base_shape, grid_points, normal)

        obj.Shape = base_shape

    def __getstate__(self) -> None:
        return None

    def __setstate__(self, state: Any) -> None:
        return None


class ViewProviderStlBackGrid:
    """ViewProvider for StlBackGrid feature."""

    def __init__(self, vobj: Any) -> None:
        vobj.Proxy = self

    def attach(self, vobj: Any) -> None:
        self.ViewObject = vobj

    def updateData(self, fp: Any, prop: str) -> None:
        pass

    def getDisplayModes(self, obj: Any) -> list[str]:
        return ["Shaded", "Wireframe", "Points"]

    def getDefaultDisplayMode(self) -> str:
        return "Shaded"

    def setDisplayMode(self, mode: str) -> str:
        return mode

    def getIcon(self) -> str:
        if os.path.exists(ICON_PATH):
            return ICON_PATH
        return ":/icons/Part_Feature.svg"

    def __getstate__(self) -> None:
        return None

    def __setstate__(self, state: Any) -> None:
        return None


def makeStlBackGridFeature(
    name: str = "StlBackGrid",
    doc: Any = None,
    base_obj: Any = None,
    back_face: str = "",
) -> Any:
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
