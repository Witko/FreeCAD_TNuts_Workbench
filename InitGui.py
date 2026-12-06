import os
import FreeCAD
import FreeCADGui as Gui


class TNutsWorkbench(Gui.Workbench):
    """FreeCAD T-Nuts & Parametric STL Back Grid Workbench."""

    import os
    import CommandStlBackGrid

    _wb_dir = os.path.dirname(CommandStlBackGrid.__file__)
    Icon = os.path.join(_wb_dir, "resources", "icons", "StlBackGrid.svg")

    MenuText = "T-Nuts / STL Back Grid"
    ToolTip = "Parametrically modify STL back panels with 2D grid attachments and holes"

    def Initialize(self):
        import CommandStlBackGrid
        CommandStlBackGrid.registerCommand()

        self.appendToolbar("STL Back Grid", ["StlBackGrid_Create"])
        self.appendMenu("STL Back Grid", ["StlBackGrid_Create"])

    def Activated(self):
        FreeCAD.Console.PrintLog("T-Nuts / STL Back Grid Workbench activated\n")

    def Deactivated(self):
        FreeCAD.Console.PrintLog("T-Nuts / STL Back Grid Workbench deactivated\n")

    def ContextMenu(self, recipient):
        self.appendContextMenu("STL Back Grid", ["StlBackGrid_Create"])

    def GetClassName(self):
        return "Gui::PythonWorkbench"


if "TNutsWorkbench" not in Gui.listWorkbenches():
    Gui.addWorkbench(TNutsWorkbench())
