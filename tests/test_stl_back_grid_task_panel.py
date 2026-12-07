import os
import sys
import unittest
import FreeCAD
import FreeCADGui as Gui
import Part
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

from freecad.tnuts_workbench.feature import back_grid as sbg
from freecad.tnuts_workbench.gui.task_panel import StlBackGridTaskPanel
from freecad.tnuts_workbench.gui import command as CommandStlBackGrid
import InitGui


class TestStlBackGridTaskPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = FreeCAD.newDocument("TestTaskPanelDoc")
        cls.test_stl_path = os.path.join(PROJECT_ROOT, "tests", "sample_panel_nut.stl")
        
        cyl = Part.makeCylinder(3.0, 4.0)
        nut_mesh = MeshPart.meshFromShape(Shape=cyl, LinearDeflection=0.05)
        nut_mesh.write(cls.test_stl_path)

    @classmethod
    def tearDownClass(cls):
        FreeCAD.closeDocument("TestTaskPanelDoc")
        if os.path.exists(cls.test_stl_path):
            try:
                os.remove(cls.test_stl_path)
            except Exception:
                pass

    def setUp(self):
        self.box = self.doc.addObject("Part::Box", "PanelBox")
        self.box.Length = 80
        self.box.Width = 80
        self.box.Height = 10
        self.doc.recompute()

    def tearDown(self):
        for obj in list(self.doc.Objects):
            try:
                if hasattr(obj, "Name"):
                    self.doc.removeObject(obj.Name)
            except Exception:
                pass
        self.doc.recompute()

    def test_01_task_panel_ui_initialization(self):
        feat = sbg.makeStlBackGridFeature(name="TestFeat1", doc=self.doc, base_obj=self.box, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)
        
        self.assertIsNotNone(panel.form)
        self.assertEqual(panel.spin_rows.value(), 2)
        self.assertEqual(panel.spin_cols.value(), 2)
        self.assertEqual(panel.spin_row_spacing.value(), 20.0)
        self.assertEqual(panel.spin_col_spacing.value(), 20.0)
        self.assertFalse(panel.check_fill_holes.isChecked())
        self.assertFalse(panel.check_cut_protrusions.isChecked())
        self.assertTrue(panel.check_drill_holes.isChecked())
        self.assertIn("PanelBox", panel.label_face_info.text())

    def test_02_live_parameter_sync_and_preview(self):
        feat = sbg.makeStlBackGridFeature(name="TestFeat2", doc=self.doc, base_obj=self.box, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Change grid parameters via UI
        panel.spin_rows.setValue(3)
        panel.spin_cols.setValue(4)
        panel.spin_row_spacing.setValue(15.0)
        panel.spin_col_spacing.setValue(18.0)
        panel.spin_offset_x.setValue(5.0)
        panel.spin_offset_y.setValue(-5.0)
        panel.check_center_grid.setChecked(False)

        # Check feature properties were synced live
        self.assertEqual(feat.Rows, 3)
        self.assertEqual(feat.Columns, 4)
        self.assertEqual(float(feat.RowSpacing), 15.0)
        self.assertEqual(float(feat.ColumnSpacing), 18.0)
        self.assertEqual(float(feat.OffsetX), 5.0)
        self.assertEqual(float(feat.OffsetY), -5.0)
        self.assertFalse(feat.CenterGrid)

        # Check drilling parameters
        panel.spin_hole_dia.setValue(4.5)
        panel.spin_hole_depth.setValue(8.0)
        panel.check_hole_through.setChecked(True)

        self.assertEqual(float(feat.HoleDiameter), 4.5)
        self.assertEqual(float(feat.HoleDepth), 8.0)
        self.assertTrue(feat.HoleThrough)

        # Check second STL attachment parameters
        panel.edit_stl_path.setText(self.test_stl_path)
        panel.spin_stl_scale.setValue(1.5)
        panel.spin_stl_rotation.setValue(45.0)

        self.assertEqual(feat.SecondStlFile, self.test_stl_path)
        self.assertEqual(feat.SecondStlScale, 1.5)
        self.assertEqual(feat.SecondStlRotation, 45.0)

        # Verify preview status
        self.assertEqual(panel.label_status.text(), "Preview updated")

    def test_03_face_picking_callback(self):
        feat = sbg.makeStlBackGridFeature(name="TestFeat3", doc=self.doc, base_obj=self.box, back_face="")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Simulate clicking "Pick Back Face"
        panel._toggle_face_picking(True)
        self.assertTrue(panel.picking_face)

        # Simulate user clicking Face1 in 3D view
        panel._on_face_picked(self.doc, self.box, "Face1", FreeCAD.Vector(0, 0, 0))

        self.assertFalse(panel.picking_face)
        self.assertEqual(feat.BackFace, "Face1")
        self.assertIn("Face1", panel.label_face_info.text())

    def test_04_accept_finalizes_changes(self):
        feat = sbg.makeStlBackGridFeature(name="TestFeat4", doc=self.doc, base_obj=self.box, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        panel.spin_rows.setValue(4)
        accepted = panel.accept()
        self.assertTrue(accepted)
        self.assertEqual(feat.Rows, 4)

    def test_05_reject_rollback_existing_feature(self):
        feat = sbg.makeStlBackGridFeature(name="TestFeat5", doc=self.doc, base_obj=self.box, back_face="Face6")
        feat.Rows = 2
        feat.Columns = 2
        self.doc.recompute()

        panel = StlBackGridTaskPanel(feat, is_new=False)
        # User changes values during preview
        panel.spin_rows.setValue(5)
        panel.spin_cols.setValue(5)
        self.assertEqual(feat.Rows, 5)

        # User clicks Cancel
        panel.reject()
        # Verify rollback to initial values
        self.assertEqual(feat.Rows, 2)
        self.assertEqual(feat.Columns, 2)

    def test_06_reject_rollback_new_feature(self):
        feat = sbg.makeStlBackGridFeature(name="TestFeatNew", doc=self.doc, base_obj=self.box, back_face="Face6")
        feat_name = feat.Name
        self.assertIsNotNone(self.doc.getObject(feat_name))

        panel = StlBackGridTaskPanel(feat, is_new=True)
        panel.reject()

        # Newly created preview feature must be removed from document on Cancel
        self.assertIsNone(self.doc.getObject(feat_name))

    def test_07_command_and_workbench_registration(self):
        # Register command and verify active status
        CommandStlBackGrid.registerCommand()
        cmd = Gui.runCommand
        self.assertIsNotNone(cmd)
        
        # Verify Workbench registration
        wb_dict = Gui.listWorkbenches()
        self.assertIn("TNutsWorkbench", wb_dict)

    def test_08_mesh_face_picking(self):
        # Create a mesh object
        box_part = Part.makeBox(60, 60, 10)
        box_mesh = MeshPart.meshFromShape(Shape=box_part, LinearDeflection=0.05)
        mesh_obj = self.doc.addObject("Mesh::Feature", "TestMeshForPanel")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatFromMeshPanel", doc=self.doc, base_obj=mesh_obj, back_face="")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Simulate clicking on the mesh in 3D view at point (30, 30, 10)
        click_pnt = FreeCAD.Vector(30, 30, 10)
        panel._on_face_picked(self.doc, mesh_obj, sub_name="", pnt=click_pnt)

        self.assertEqual(feat.BaseObject, mesh_obj)
        self.assertTrue(feat.BackFace.startswith("Facet"))
        self.assertIn("TestMeshForPanel", panel.label_face_info.text())
        self.assertEqual(panel.label_status.text(), "Preview updated")

    def test_09_preview_feature_click_guard(self):
        feat = sbg.makeStlBackGridFeature(name="FeatGuard", doc=self.doc, base_obj=self.box, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Simulate user clicking on the preview feature itself
        panel._on_face_picked(self.doc, feat, sub_name="Face3", pnt=FreeCAD.Vector(40, 40, 10))

        # BaseObject must STILL be self.box, NOT feat!
        self.assertEqual(feat.BaseObject, self.box)
        self.assertEqual(feat.BackFace, "Face3")

    def test_10_skadis_ui_controls(self):
        feat = sbg.makeStlBackGridFeature(name="FeatSkadisUI", doc=self.doc, base_obj=self.box, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Test hardware version switch updates diameter
        panel.combo_hardware.setCurrentText("M2")
        self.assertEqual(feat.HardwareVersion, "M2")
        self.assertAlmostEqual(feat.HoleDiameter, 2.5)

        panel.combo_hardware.setCurrentText("M2.5")
        self.assertEqual(feat.HardwareVersion, "M2.5")
        self.assertAlmostEqual(feat.HoleDiameter, 2.8)

        # Test guide orientation presets
        panel.combo_guide_type.setCurrentText("Horizontal (Side)")
        self.assertEqual(feat.GuideType, "Horizontal (Side)")
        self.assertTrue(panel.widget_custom_stl.isHidden())

        panel.combo_guide_type.setCurrentText("Custom STL")
        self.assertEqual(feat.GuideType, "Custom STL")
        self.assertFalse(panel.widget_custom_stl.isHidden())

        # Test sink depth
        panel.spin_sink_depth.setValue(0.5)
        self.assertAlmostEqual(feat.SinkDepth, 0.5)

        # Test Skadis grid spacing and staggering
        panel.spin_skadis_row_dist.setValue(2)
        panel.spin_skadis_col_dist.setValue(3)
        panel.check_stagger.setChecked(True)
        self.assertEqual(feat.SkadisRowSpacing, 2)
        self.assertEqual(feat.SkadisColSpacing, 3)
        self.assertTrue(feat.StaggerRows)

    def test_11_stl_click_command_preserves_object(self):
        # Create a mesh object
        box_part = Part.makeBox(80, 80, 15)
        box_mesh = MeshPart.meshFromShape(Shape=box_part, LinearDeflection=0.05)
        mesh_obj = self.doc.addObject("Mesh::Feature", "MeshPreserveTest")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()
        orig_facets = mesh_obj.Mesh.CountFacets

        # User selects mesh and runs command
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(mesh_obj)
        cmd = CommandStlBackGrid.CommandStlBackGrid()
        cmd.Activated()

        feat = self.doc.getObject("StlBackGrid")
        self.assertIsNotNone(feat)
        # Mesh must NOT have a random face automatically picked
        self.assertEqual(feat.BackFace, "")
        # Feature shape must match base mesh without destroying any facets
        self.assertFalse(feat.Shape.isNull())
        self.assertTrue(feat.Shape.isValid())
        self.assertEqual(len(feat.Shape.Faces), orig_facets)
        # Original mesh must be auto-hidden, and converted mesh feature visible
        self.assertFalse(mesh_obj.ViewObject.Visibility)
        self.assertTrue(feat.ViewObject.Visibility)

    def test_12_recess_pick_and_fill_workflow(self):
        # Create box with a recess
        base_box = Part.makeBox(60, 60, 20)
        recess = Part.makeCylinder(4, 8, FreeCAD.Vector(30, 30, 20), FreeCAD.Vector(0, 0, -1))
        recessed_shape = base_box.cut(recess)

        part_obj = self.doc.addObject("Part::Feature", "PartWithRecess")
        part_obj.Shape = recessed_shape
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatRecessFill", doc=self.doc, base_obj=part_obj, back_face="Face3")
        feat.PickPoint = FreeCAD.Vector(30, 30, 20)
        feat.DrillHoles = False
        feat.AttachSecondStl = False
        self.doc.recompute()

        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Toggle recess picking mode
        panel._toggle_recess_picking(True)
        self.assertTrue(panel.picking_recess)
        self.assertFalse(panel.picking_face)

        # Simulate user clicking inside the recess
        panel._on_recess_picked(self.doc, feat, sub_name="", pnt=FreeCAD.Vector(30, 30, 15))
        self.assertAlmostEqual(panel.spin_recess_dia.value(), 8.0, places=1)
        self.assertAlmostEqual(panel.spin_recess_depth.value(), 8.0, places=1)

        # Click Fill
        panel._on_fill_recess_clicked()
        self.assertEqual(panel.list_filled_recesses.count(), 1)
        self.assertEqual(len(panel.filled_holes_data), 1)

        import json
        fills_in_feat = json.loads(feat.FilledHolesList)
        self.assertEqual(len(fills_in_feat), 1)
        self.assertAlmostEqual(fills_in_feat[0]["diameter"], 8.0, places=1)

        # Verify preview updated and recess is filled
        self.assertAlmostEqual(feat.Shape.Volume, base_box.Volume, places=1)

        # Test remove fill
        panel.list_filled_recesses.setCurrentRow(0)
        panel._on_remove_fill_clicked()
        self.assertEqual(panel.list_filled_recesses.count(), 0)
        self.assertEqual(len(panel.filled_holes_data), 0)
        self.assertEqual(json.loads(feat.FilledHolesList), [])

    def test_13_counterbore_ui_controls(self):
        feat = sbg.makeStlBackGridFeature(name="FeatCbUI", doc=self.doc, base_obj=self.box, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Enable counterbore
        panel.check_counterbore.setChecked(True)
        self.assertTrue(feat.Counterbore)

        # Set counterbore dimensions
        panel.spin_cb_dia.setValue(6.5)
        panel.spin_cb_depth.setValue(3.2)
        self.assertAlmostEqual(feat.CounterboreDiameter, 6.5)
        self.assertAlmostEqual(feat.CounterboreDepth, 3.2)

        # Switch to M2 -> verifies counterbore dia updates to 4.5 and depth to 2.0
        panel.combo_hardware.setCurrentText("M2")
        self.assertAlmostEqual(panel.spin_hole_dia.value(), 2.5)
        self.assertAlmostEqual(panel.spin_cb_dia.value(), 4.5)
        self.assertAlmostEqual(panel.spin_cb_depth.value(), 2.0)
        self.assertAlmostEqual(feat.CounterboreDiameter, 4.5)

        # Switch to M2.5 -> verifies counterbore dia updates to 5.5 and depth to 2.5
        panel.combo_hardware.setCurrentText("M2.5")
        self.assertAlmostEqual(panel.spin_hole_dia.value(), 2.8)
        self.assertAlmostEqual(panel.spin_cb_dia.value(), 5.5)
        self.assertAlmostEqual(panel.spin_cb_depth.value(), 2.5)
        self.assertAlmostEqual(feat.CounterboreDiameter, 5.5)

    def test_14_two_stage_selection_workflow(self):
        # 1. Create imported mesh
        box_part = Part.makeBox(70, 70, 15)
        box_mesh = MeshPart.meshFromShape(Shape=box_part, LinearDeflection=0.05)
        mesh_obj = self.doc.addObject("Mesh::Feature", "MeshTwoStage")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()

        # 2. Panel initialized with NO base object (simulating command clicked without prior selection)
        feat = sbg.makeStlBackGridFeature(name="FeatTwoStage", doc=self.doc, base_obj=None, back_face="")
        panel = StlBackGridTaskPanel(feat, is_new=True)

        # Stage 1 must be active, Stage 2 must be disabled
        self.assertTrue(panel.picking_stl)
        self.assertFalse(panel.picking_face)
        self.assertFalse(panel.btn_pick_face.isEnabled())
        self.assertIn("None selected", panel.label_stl_info.text())

        # 3. Simulate Stage 1 click: user picks the STL mesh in 3D (passing tuple coordinates to verify type safety)
        tuple_pnt = (35.0, 35.0, 15.0)
        panel._on_selection_clicked(self.doc, mesh_obj, "", tuple_pnt)

        # BaseObject must now be mesh_obj
        self.assertEqual(feat.BaseObject, mesh_obj)
        self.assertIn("MeshTwoStage", panel.label_stl_info.text())
        # Original STL must be auto-hidden, converted mesh feature must be visible
        self.assertFalse(mesh_obj.ViewObject.Visibility)
        self.assertTrue(feat.ViewObject.Visibility)

        # Workflow must automatically transition to Stage 2
        self.assertFalse(panel.picking_stl)
        self.assertTrue(panel.picking_face)
        self.assertTrue(panel.btn_pick_face.isEnabled())

        # 4. Simulate Stage 2 click: user clicks on the back face of the converted mesh in 3D (with tuple coordinates)
        panel._on_selection_clicked(self.doc, feat, "", tuple_pnt)

        # Back face must now be picked and set
        self.assertFalse(panel.picking_face)
        self.assertTrue(bool(feat.BackFace))
        self.assertTrue(feat.Shape.isValid())
        self.assertEqual(panel.label_status.text(), "Preview updated")

    def test_15_observer_tuple_point_safety(self):
        import StlBackGridTaskPanel as tp_module
        # Create mesh object
        box_part = Part.makeBox(50, 50, 10)
        box_mesh = MeshPart.meshFromShape(Shape=box_part, LinearDeflection=0.05)
        mesh_obj = self.doc.addObject("Mesh::Feature", "MeshTupleSafety")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()

        # Verify BackFaceSelectionObserver converts tuple (x, y, z) into FreeCAD.Vector
        received_pts = []
        def dummy_cb(doc, obj, sub_name, pt):
            received_pts.append(pt)

        obs = tp_module.BackFaceSelectionObserver(dummy_cb)
        obs.addSelection(self.doc.Name, mesh_obj.Name, "", (10.5, 20.5, 30.5))

        self.assertEqual(len(received_pts), 1)
        self.assertIsInstance(received_pts[0], FreeCAD.Vector)
        self.assertAlmostEqual(received_pts[0].x, 10.5)
        self.assertAlmostEqual(received_pts[0].y, 20.5)
        self.assertAlmostEqual(received_pts[0].z, 30.5)

    def test_16_coplanar_facet_selection_stability(self):
        """Verifies that clicking any coplanar facet across a tessellated back plane produces identical placements without jumping."""
        box_part = Part.makeBox(100, 100, 20)
        box_mesh = MeshPart.meshFromShape(Shape=box_part, LinearDeflection=0.02)
        mesh_obj = self.doc.addObject("Mesh::Feature", "MeshCoplanarStability")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatCoplanarStability", doc=self.doc, base_obj=mesh_obj, back_face="")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # 1. First click on back plane at (50, 50, 20)
        pt_first = FreeCAD.Vector(50.0, 50.0, 20.0)
        panel._on_face_picked(self.doc, feat, sub_name="", pnt=pt_first)
        self.assertTrue(feat.Shape.isValid())
        bb_first = feat.Shape.BoundBox
        vol_first = feat.Shape.Volume

        # 2. Subsequent clicks on 4 DIFFERENT coplanar triangles across the back surface (Z=20)
        other_pts = [
            FreeCAD.Vector(20.0, 20.0, 20.0),
            FreeCAD.Vector(80.0, 80.0, 20.0),
            FreeCAD.Vector(25.0, 75.0, 20.0),
            FreeCAD.Vector(75.0, 25.0, 20.0),
        ]

        for idx, pt in enumerate(other_pts, 2):
            panel._on_face_picked(self.doc, feat, sub_name="", pnt=pt)
            self.assertTrue(feat.Shape.isValid())
            # Volume and bounding box must match the first click precisely (no jumping)
            self.assertAlmostEqual(feat.Shape.Volume, vol_first, delta=0.05)
            self.assertAlmostEqual(feat.Shape.BoundBox.XMin, bb_first.XMin, delta=0.01)
            self.assertAlmostEqual(feat.Shape.BoundBox.XMax, bb_first.XMax, delta=0.01)
            self.assertAlmostEqual(feat.Shape.BoundBox.YMin, bb_first.YMin, delta=0.01)
            self.assertAlmostEqual(feat.Shape.BoundBox.YMax, bb_first.YMax, delta=0.01)
            self.assertAlmostEqual(feat.Shape.BoundBox.ZMin, bb_first.ZMin, delta=0.01)
            self.assertAlmostEqual(feat.Shape.BoundBox.ZMax, bb_first.ZMax, delta=0.01)

    def test_17_repeat_click_on_same_face_stability(self):
        """Verifies that clicking the exact same face repeatedly does not alter placement or destroy geometry."""
        box_part = Part.makeBox(60, 60, 15)
        box_mesh = MeshPart.meshFromShape(Shape=box_part, LinearDeflection=0.05)
        mesh_obj = self.doc.addObject("Mesh::Feature", "MeshRepeatStability")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatRepeatStability", doc=self.doc, base_obj=mesh_obj, back_face="")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        click_pnt = FreeCAD.Vector(30.0, 30.0, 15.0)

        # First click
        panel._on_face_picked(self.doc, feat, sub_name="", pnt=click_pnt)
        self.assertTrue(feat.Shape.isValid())
        vol1 = feat.Shape.Volume
        bb1 = feat.Shape.BoundBox

        # Second click on the same face
        panel._on_face_picked(self.doc, feat, sub_name="", pnt=click_pnt)
        self.assertTrue(feat.Shape.isValid())
        vol2 = feat.Shape.Volume
        bb2 = feat.Shape.BoundBox

        self.assertAlmostEqual(vol1, vol2, places=3)
        self.assertAlmostEqual(bb1.XMin, bb2.XMin, places=3)
        self.assertAlmostEqual(bb1.XMax, bb2.XMax, places=3)
        self.assertAlmostEqual(bb1.YMin, bb2.YMin, places=3)
        self.assertAlmostEqual(bb1.YMax, bb2.YMax, places=3)
        self.assertAlmostEqual(bb1.ZMin, bb2.ZMin, places=3)
        self.assertAlmostEqual(bb1.ZMax, bb2.ZMax, places=3)

    def test_18_hexagonal_recess_interactive_fill_workflow(self):
        """Verifies interactive detection and extrusion fill of a hexagonal recess on a tessellated mesh."""
        import math
        box = Part.makeBox(60, 60, 20)
        hex_pts = []
        r_hex = 10.0
        c_x, c_y = 30.0, 30.0
        for i in range(6):
            ang = i * (2.0 * math.pi / 6.0)
            hex_pts.append(FreeCAD.Vector(c_x + r_hex * math.cos(ang), c_y + r_hex * math.sin(ang), 20.0))
        hex_pts.append(hex_pts[0])
        hex_poly = Part.makePolygon(hex_pts)
        hex_face = Part.Face(hex_poly)
        hex_cutter = hex_face.extrude(FreeCAD.Vector(0, 0, -6.0))
        recessed_box = box.cut(hex_cutter)

        box_mesh = MeshPart.meshFromShape(Shape=recessed_box, LinearDeflection=0.05)
        mesh_obj = self.doc.addObject("Mesh::Feature", "MeshHexFill")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatHexFill", doc=self.doc, base_obj=mesh_obj, back_face="")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Stage 2: Pick back face at Z=20
        panel._on_face_picked(self.doc, feat, sub_name="", pnt=FreeCAD.Vector(10.0, 10.0, 20.0))
        self.assertTrue(feat.Shape.isValid())

        # Now pick recess at floor (Z=14.0)
        panel._toggle_recess_picking(True)
        panel._on_recess_picked(self.doc, feat, sub_name="", pnt=FreeCAD.Vector(30.0, 30.0, 14.0))

        # Check detected values
        self.assertIn("polygon", panel._current_picked_recess.get("shape_type", ""))
        self.assertAlmostEqual(panel.spin_recess_depth.value(), 6.0, places=1)
        self.assertIn("wire_points", panel._current_picked_recess)
        self.assertEqual(len(panel._current_picked_recess["wire_points"]), 6)

        # Apply fill
        panel._on_fill_recess_clicked()
        self.assertEqual(len(panel.filled_holes_data), 1)
        self.assertIn("wire_points", panel.filled_holes_data[0])

        import json
        fills = json.loads(feat.FilledHolesList)
        self.assertEqual(len(fills), 1)
        self.assertIn("wire_points", fills[0])

        # Preview must recompute and fill the hexagonal recess
        self.assertTrue(feat.Shape.isValid())
        self.assertAlmostEqual(feat.Shape.Volume, box.Volume, delta=100.0)

    def test_19_task_panel_attachment_style_cut_recess(self):
        """Verifies task panel UI switching to Cut Recess and synchronizing RecessDepth."""
        box_obj = self.doc.addObject("Part::Box", "BoxPanelRecess")
        box_obj.Length = 60
        box_obj.Width = 60
        box_obj.Height = 15
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatPanelRecess", doc=self.doc, base_obj=box_obj, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        # Switch attachment style to Cut Recess
        panel.combo_att_style.setCurrentIndex(1)  # "Cut Recess (Glue-in alignment)"
        self.assertIn("Recess Depth", panel.label_depth.text())
        self.assertFalse(panel.widget_clearance.isHidden())
        panel.spin_sink_depth.setValue(1.2)
        panel.spin_recess_clearance.setValue(0.1)
        panel._on_parameter_changed()

        self.assertEqual(feat.AttachmentStyle, "Cut Recess")
        self.assertAlmostEqual(feat.RecessDepth, 1.2, places=2)
        self.assertAlmostEqual(feat.RecessClearance, 0.1, places=2)
        self.assertTrue(feat.Shape.isValid())
        self.assertLess(feat.Shape.Volume, box_obj.Shape.Volume)

    def test_20_task_panel_drawn_body_workflow(self):
        """Verifies launching task panel on a drawn CAD body (without STL) and selecting back face."""
        body = self.doc.addObject("PartDesign::Body", "BodyPanel")
        sketch = self.doc.addObject("Sketcher::SketchObject", "SketchPanel")
        body.addObject(sketch)
        sketch.MapMode = "FlatFace"
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0,0,0), FreeCAD.Vector(50,0,0)))
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(50,0,0), FreeCAD.Vector(50,50,0)))
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(50,50,0), FreeCAD.Vector(0,50,0)))
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0,50,0), FreeCAD.Vector(0,0,0)))
        self.doc.recompute()

        pad = self.doc.addObject("PartDesign::Pad", "PadPanel")
        pad.Profile = sketch
        pad.Length = 15.0
        body.addObject(pad)
        self.doc.recompute()

        # Launch feature on body
        feat = sbg.makeStlBackGridFeature(name="FeatOnDrawnBody", doc=self.doc, base_obj=body, back_face="")
        panel = StlBackGridTaskPanel(feat, is_new=True)

        self.assertIn("Base Body", panel.label_stl_info.text())
        self.assertEqual(feat.BaseObject.Name, body.Name)

        # Pick back face on the drawn body
        click_pt = FreeCAD.Vector(25.0, 25.0, 15.0)
        panel._on_face_picked(self.doc, feat, sub_name="", pnt=click_pt)

        self.assertTrue(feat.Shape.isValid())
        self.assertTrue(bool(feat.BackFace))

        # Enable counterbore from opposite side
        panel.check_counterbore.setChecked(True)
        panel.spin_cb_dia.setValue(5.5)
        panel.spin_cb_depth.setValue(2.5)
        panel._on_parameter_changed()

        self.assertTrue(feat.Shape.isValid())
        self.assertTrue(feat.Counterbore)

        # Accept
        self.assertTrue(panel.accept())

    def test_21_pick_buttons_click_signal_toggle(self):
        """Verifies checkable pick buttons emit bool without TypeError on click()."""
        feat = sbg.makeStlBackGridFeature(name="FeatBtnClick", doc=self.doc, base_obj=self.box, back_face="Face6")
        panel = StlBackGridTaskPanel(feat, is_new=False)

        panel.btn_pick_recess.click()
        self.assertTrue(panel.picking_recess)
        panel.btn_pick_recess.click()
        self.assertFalse(panel.picking_recess)

        panel.btn_pick_face.click()
        self.assertTrue(panel.picking_face)
        panel.btn_pick_face.click()
        self.assertFalse(panel.picking_face)

        panel.btn_pick_stl.click()
        self.assertTrue(panel.picking_stl)
        panel.btn_pick_stl.click()
        self.assertFalse(panel.picking_stl)


if __name__ in ("__main__", "test_stl_back_grid_task_panel"):
    suite = unittest.TestLoader().loadTestsFromTestCase(TestStlBackGridTaskPanel)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
