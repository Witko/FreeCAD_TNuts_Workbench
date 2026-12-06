# FreeCAD T-Nuts / STL Back Grid Workbench
# Console / Headless Initialization

import FreeCAD

FreeCAD.Console.PrintLog("Loading FreeCAD T-Nuts / StlBackGrid Workbench (console mode)...\n")

try:
    import StlBackGridFeature
except Exception as e:
    FreeCAD.Console.PrintError(f"Error loading StlBackGridFeature: {e}\n")
