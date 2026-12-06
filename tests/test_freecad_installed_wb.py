import sys
import FreeCAD
import FreeCADGui as Gui

print("Testing FreeCAD installed workbench...")
wbs = Gui.listWorkbenches()
print("Available workbenches in FreeCAD:", list(wbs.keys()))

if "TNutsWorkbench" not in wbs:
    print("FAIL: TNutsWorkbench was not detected by FreeCAD!")
    sys.exit(1)

print("Activating TNutsWorkbench...")
Gui.activateWorkbench("TNutsWorkbench")
print("Active workbench is now:", Gui.activeWorkbench().name())
assert Gui.activeWorkbench().name() == "TNutsWorkbench"

print("SUCCESS: FreeCAD successfully detected and activated TNutsWorkbench!")
sys.exit(0)
