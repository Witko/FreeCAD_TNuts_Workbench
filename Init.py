# FreeCAD T-Nuts / STL Back Grid Workbench
# Console / Headless Initialization

import FreeCAD

FreeCAD.Console.PrintLog("Loading FreeCAD T-Nuts / StlBackGrid Workbench (console mode)...\n")

try:
    import freecad.tnuts_workbench.feature.back_grid  # noqa: F401
except Exception as e:
    FreeCAD.Console.PrintError(f"Error loading freecad.tnuts_workbench.feature.back_grid: {e}\n")
