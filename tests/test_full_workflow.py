import os
import sys
import FreeCAD
import FreeCADGui as Gui
import Part
import Mesh
import MeshPart
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
_fc_ns = os.path.join(PROJECT_ROOT, "freecad")
if "freecad" in sys.modules and hasattr(sys.modules["freecad"], "__path__"):
    if _fc_ns not in sys.modules["freecad"].__path__:
        sys.modules["freecad"].__path__.insert(0, _fc_ns)
for _mod_name in list(sys.modules):
    if _mod_name == "freecad.tnuts_workbench" or _mod_name.startswith("freecad.tnuts_workbench."):
        del sys.modules[_mod_name]

from freecad.tnuts_workbench.gui import command as CommandStlBackGrid
from freecad.tnuts_workbench.gui.task_panel import StlBackGridTaskPanel

mesh_path = "/tmp/test_workflow_mesh.stl"
if not os.path.exists(mesh_path):
    box = Part.makeBox(152, 112, 89, FreeCAD.Vector(0, 0, -5))
    cavity = Part.makeBox(140, 106, 80, FreeCAD.Vector(6, 0, 0))
    housing = box.cut(cavity)
    m_temp = MeshPart.meshFromShape(housing, LinearDeflection=0.1)
    m_temp.write(mesh_path)

doc = FreeCAD.newDocument("HousingTestDoc")
mesh_obj = doc.addObject("Mesh::Feature", "Housing")
mesh_obj.Mesh = Mesh.Mesh(mesh_path)
doc.recompute()

# 1. User selects mesh and clicks command
cmd = CommandStlBackGrid.CommandStlBackGrid()
Gui.Selection.clearSelection()
Gui.Selection.addSelection(mesh_obj)
cmd.Activated()

feat = doc.getObject("StlBackGrid")
panel = StlBackGridTaskPanel(feat, is_new=True)

print("Step 1: Command activated, before face selection:")
print("  mesh_obj.Visibility:", mesh_obj.ViewObject.Visibility)
print("  feat.Visibility:", feat.ViewObject.Visibility)
print("  feat.BackFace:", repr(feat.BackFace))
print("  feat.Shape Faces count:", len(feat.Shape.Faces))
assert not mesh_obj.ViewObject.Visibility, "Original STL mesh should be auto-hidden!"
assert feat.ViewObject.Visibility, "Converted mesh feature should be visible!"

# 2. User clicks on back surface of the visible mesh feature (Z=-5 face, e.g. at (76, 56, -5))
click_pt = FreeCAD.Vector(76.0, 56.0, -5.0)
panel._on_face_picked(doc, feat, sub_name="", pnt=click_pt)

print("Step 2: After picking back surface:")
print("  feat.BackFace:", feat.BackFace)
print("  feat.Shape isValid:", feat.Shape.isValid())
print("  feat.Shape Volume:", feat.Shape.Volume)
print("  feat.Shape Faces count:", len(feat.Shape.Faces))
print("  feat.Shape BoundBox:", feat.Shape.BoundBox)

# Check that volume is close to original mesh volume (+ guide volume - drilled hole volume)
orig_vol = getattr(mesh_obj.Mesh, "Volume", 287927.05)
if orig_vol <= 0:
    orig_vol = 287927.05
diff = abs(feat.Shape.Volume - orig_vol)
print(f"  Volume diff from original: {diff:.2f} mm3")
assert diff < 5000.0, f"Volume deviated too much! {feat.Shape.Volume} vs {orig_vol}"

# 3. User accepts
panel.accept()
print("Step 3: Accepted successfully!")

sys.exit(0)
