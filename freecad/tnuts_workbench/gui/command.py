"""FreeCAD GUI command registration for StlBackGrid."""

from __future__ import annotations

import os
from typing import Any

import FreeCAD
import FreeCADGui as Gui

from freecad.tnuts_workbench.core.utils import ICON_PATH
from freecad.tnuts_workbench.feature.back_grid import makeStlBackGridFeature
from freecad.tnuts_workbench.gui.task_panel import StlBackGridTaskPanel


class CommandStlBackGrid:
    """FreeCAD GUI Command to create and interactively configure a StlBackGrid feature."""

    def GetResources(self) -> dict[str, str]:
        return {
            "Pixmap": (
                ICON_PATH if os.path.exists(ICON_PATH) else ":/icons/Part_Feature.svg"
            ),
            "MenuText": "Skådis T-Nuts & Parametric Back Grid...",
            "ToolTip": (
                "Modify back face of body or STL for IKEA Skådis T-Nuts: level surface, "
                "fill holes, attach alignment guides, or cut glue-in recesses and drill holes"
            ),
        }

    def IsActive(self) -> bool:
        return FreeCAD.ActiveDocument is not None

    def Activated(self) -> None:
        doc = FreeCAD.ActiveDocument
        if not doc:
            FreeCAD.Console.PrintWarning(
                "StlBackGrid: Please create or open a document first.\n"
            )
            return

        sel = Gui.Selection.getSelectionEx()
        base_obj: Any = None
        back_face = ""
        if sel:
            base_obj = sel[0].Object
            if (
                hasattr(base_obj, "getParentGeoFeatureGroup")
                and base_obj.getParentGeoFeatureGroup()
            ):
                parent_group = base_obj.getParentGeoFeatureGroup()
                if hasattr(parent_group, "Shape") and not parent_group.Shape.isNull():
                    base_obj = parent_group
            for sub in sel[0].SubElementNames:
                if sub.startswith("Face") or sub.startswith("Facet"):
                    back_face = sub
                    break

        feature = makeStlBackGridFeature(
            name="StlBackGrid", doc=doc, base_obj=base_obj, back_face=back_face
        )
        panel = StlBackGridTaskPanel(feature, is_new=True)
        Gui.Control.showDialog(panel)


def registerCommand() -> None:
    Gui.addCommand("StlBackGrid_Create", CommandStlBackGrid())
