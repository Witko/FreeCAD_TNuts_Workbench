import os
import sys
import unittest
import FreeCAD
import Part
import Mesh
import MeshPart

# Add project root to sys.path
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

import freecad.tnuts_workbench.core as sbg
from freecad.tnuts_workbench.feature import back_grid as sbg_feature

sbg.makeStlBackGridFeature = sbg_feature.makeStlBackGridFeature


class TestStlBackGridFeature(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = FreeCAD.newDocument("TestFeatureDoc")
        cls.test_stl_path = os.path.join(PROJECT_ROOT, "tests", "sample_attachment.stl")
        
        # Create a sample STL representing a mounting boss / T-nut
        cyl = Part.makeCylinder(4.0, 5.0)
        hole = Part.makeCylinder(2.0, 5.0)
        nut = cyl.cut(hole)
        nut_mesh = MeshPart.meshFromShape(Shape=nut, LinearDeflection=0.05)
        nut_mesh.write(cls.test_stl_path)

    @classmethod
    def tearDownClass(cls):
        FreeCAD.closeDocument("TestFeatureDoc")
        if os.path.exists(cls.test_stl_path):
            try:
                os.remove(cls.test_stl_path)
            except Exception:
                pass

    def test_01_coordinate_system(self):
        box = Part.makeBox(20, 30, 10)
        top_face = box.Faces[5]
        normal, center, u_axis, v_axis = sbg.get_face_coordinate_system(top_face)
        
        self.assertAlmostEqual(normal.z, 1.0, places=4)
        self.assertAlmostEqual(u_axis.dot(normal), 0.0, places=4)
        self.assertAlmostEqual(v_axis.dot(normal), 0.0, places=4)
        self.assertAlmostEqual(u_axis.dot(v_axis), 0.0, places=4)

        # Test flipped normal
        norm_flip, _, _, _ = sbg.get_face_coordinate_system(top_face, flip_normal=True)
        self.assertAlmostEqual(norm_flip.z, -1.0, places=4)

    def test_02_cut_protrusions(self):
        # Base box 50x50x10, protrusion 10x10x5 sticking out above z=10
        base = Part.makeBox(50, 50, 10)
        protrusion = Part.makeBox(10, 10, 5)
        protrusion.translate(FreeCAD.Vector(20, 20, 10))
        part_with_bump = base.fuse(protrusion)
        self.assertGreater(part_with_bump.BoundBox.ZMax, 10.1)

        trimmed = sbg.cut_protrusions_from_plane(
            part_with_bump,
            center=FreeCAD.Vector(25, 25, 10),
            normal=FreeCAD.Vector(0, 0, 1)
        )
        self.assertAlmostEqual(trimmed.BoundBox.ZMax, 10.0, places=4)
        self.assertAlmostEqual(trimmed.Volume, base.Volume, places=2)

    def test_03_fill_holes(self):
        # Base box 50x50x10 with a through-hole
        base = Part.makeBox(50, 50, 10)
        hole = Part.makeCylinder(5, 10, FreeCAD.Vector(25, 25, 0), FreeCAD.Vector(0, 0, 1))
        part_with_hole = base.cut(hole)
        self.assertLess(part_with_hole.Volume, base.Volume - 50)

        # Identify back face at z = 10 (which now has an inner wire from the hole)
        back_face = None
        for f in part_with_hole.Faces:
            if abs(f.CenterOfMass.z - 10.0) < 1e-3 and abs(f.normalAt(0, 0).z - 1.0) < 1e-3:
                back_face = f
                break
        self.assertIsNotNone(back_face)
        self.assertGreaterEqual(len(back_face.Wires), 2)

        filled = sbg.fill_holes_on_face(
            part_with_hole,
            face=back_face,
            center=FreeCAD.Vector(25, 25, 10),
            normal=FreeCAD.Vector(0, 0, 1),
            depth=10.0
        )
        self.assertAlmostEqual(filled.Volume, base.Volume, places=2)

    def test_04_grid_points(self):
        center = FreeCAD.Vector(50, 50, 0)
        u = FreeCAD.Vector(1, 0, 0)
        v = FreeCAD.Vector(0, 1, 0)
        
        # 2x2 grid centered, spacing 20
        pts = sbg.compute_grid_points(center, u, v, rows=2, cols=2, row_spacing=20.0, col_spacing=20.0, center_grid=True)
        self.assertEqual(len(pts), 4)
        expected_x = [40.0, 60.0]
        expected_y = [40.0, 60.0]
        for p in pts:
            self.assertIn(round(p.x, 2), expected_x)
            self.assertIn(round(p.y, 2), expected_y)

        # Non-centered grid
        pts_non_centered = sbg.compute_grid_points(center, u, v, rows=2, cols=2, row_spacing=20.0, col_spacing=20.0, center_grid=False)
        self.assertEqual(len(pts_non_centered), 4)
        self.assertAlmostEqual(pts_non_centered[0].x, 50.0)
        self.assertAlmostEqual(pts_non_centered[0].y, 50.0)

    def test_05_load_stl_and_placement(self):
        shape = sbg.load_stl_as_shape(self.test_stl_path, scale=1.0)
        self.assertIsNotNone(shape)
        bb = shape.BoundBox
        self.assertAlmostEqual(bb.ZMin, 0.0, places=2)

        # Place on tilted plane
        pt = FreeCAD.Vector(10, 20, 30)
        norm = FreeCAD.Vector(0, 0, 1)
        u = FreeCAD.Vector(1, 0, 0)
        v = FreeCAD.Vector(0, 1, 0)
        placed = sbg.place_shape_on_plane(shape, pt, norm, u, v, rotation_deg=45.0)
        self.assertAlmostEqual(placed.BoundBox.ZMin, 30.0, places=2)

    def test_06_feature_execution_full_pipeline(self):
        # Create base box
        box_obj = self.doc.addObject("Part::Box", "TestBox")
        box_obj.Length = 100
        box_obj.Width = 100
        box_obj.Height = 10
        self.doc.recompute()

        # Create StlBackGrid feature
        feat = sbg.makeStlBackGridFeature(name="StlGridFeat", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat.SecondStlFile = self.test_stl_path
        feat.AttachSecondStl = True
        feat.DrillHoles = True
        feat.HoleDiameter = 3.0
        feat.HoleDepth = 5.0
        feat.Rows = 2
        feat.Columns = 2
        feat.RowSpacing = 40.0
        feat.ColumnSpacing = 40.0
        feat.FillHoles = True
        feat.CutProtrusions = True
        self.doc.recompute()

        self.assertIsNotNone(feat.Shape)
        self.assertFalse(feat.Shape.isNull())
        self.assertTrue(feat.Shape.isValid())
        self.assertGreater(feat.Shape.Volume, 0)

        # Modify parameters and test recompute
        feat.Rows = 3
        feat.Columns = 3
        feat.RowSpacing = 25.0
        feat.ColumnSpacing = 25.0
        feat.HoleThrough = True
        self.doc.recompute()
        self.assertTrue(feat.Shape.isValid())

    def test_07_skadis_grid_pattern(self):
        center = FreeCAD.Vector(100, 100, 0)
        u = FreeCAD.Vector(1, 0, 0)
        v = FreeCAD.Vector(0, 1, 0)

        # 2 rows, 2 cols, staggered
        pts = sbg.compute_grid_points(
            center, u, v, rows=2, cols=2,
            grid_type="Skadis", skadis_row_dist=1, skadis_col_dist=1,
            stagger=True, center_grid=True
        )
        self.assertEqual(len(pts), 4)
        # Row 0 has y = 0, x = 0, 40
        # Row 1 has y = 20, x = 20, 60 (staggered by 20mm)
        # Bounding box is X[0, 60], Y[0, 20] -> center is X=30, Y=10
        # Centered around (100, 100):
        # Row 0: (100 - 30, 100 - 10) = (70, 90), (100 + 10, 100 - 10) = (110, 90)
        # Row 1: (100 - 10, 100 + 10) = (90, 110), (100 + 30, 100 + 10) = (130, 110)
        pts_coords = [(round(p.x, 1), round(p.y, 1)) for p in pts]
        self.assertIn((70.0, 90.0), pts_coords)
        self.assertIn((110.0, 90.0), pts_coords)
        self.assertIn((90.0, 110.0), pts_coords)
        self.assertIn((130.0, 110.0), pts_coords)

    def test_08_alignment_guides_vertical_horizontal_top(self):
        box_obj = self.doc.addObject("Part::Box", "BoxForGuides")
        box_obj.Length = 120
        box_obj.Width = 120
        box_obj.Height = 10
        self.doc.recompute()

        # Test Vertical (Side) guide
        feat_v = sbg.makeStlBackGridFeature(name="FeatVertical", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat_v.GuideType = "Vertical (Side)"
        feat_v.SinkDepth = 0.3
        feat_v.Rows = 1
        feat_v.Columns = 1
        feat_v.DrillHoles = True
        self.doc.recompute()
        self.assertTrue(feat_v.Shape.isValid())
        self.assertGreater(feat_v.Shape.Volume, box_obj.Shape.Volume - 50)

        # Test Horizontal (Side) guide
        feat_h = sbg.makeStlBackGridFeature(name="FeatHorizontal", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat_h.GuideType = "Horizontal (Side)"
        feat_h.SinkDepth = 0.2
        feat_h.Rows = 1
        feat_h.Columns = 2
        feat_h.SkadisColSpacing = 1
        self.doc.recompute()
        self.assertTrue(feat_h.Shape.isValid())

        # Test Top guide
        feat_t = sbg.makeStlBackGridFeature(name="FeatTop", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat_t.GuideType = "Top"
        feat_t.SinkDepth = 0.4
        feat_t.Rows = 2
        feat_t.Columns = 1
        feat_t.SkadisRowSpacing = 2
        self.doc.recompute()
        self.assertTrue(feat_t.Shape.isValid())

    def test_09_mesh_feature_as_base_object(self):
        # Create an imported Mesh::Feature
        box_part = Part.makeBox(80, 80, 10)
        box_mesh = MeshPart.meshFromShape(Shape=box_part, LinearDeflection=0.05)
        
        mesh_obj = self.doc.addObject("Mesh::Feature", "ImportedMeshBase")
        mesh_obj.Mesh = box_mesh
        self.doc.recompute()

        # Create StlBackGrid feature on top of the Mesh::Feature
        feat = sbg.makeStlBackGridFeature(name="FeatFromMesh", doc=self.doc, base_obj=mesh_obj, back_face="Facet1")
        feat.PickPoint = FreeCAD.Vector(40, 40, 10)
        feat.GuideType = "Vertical (Side)"
        feat.Rows = 2
        feat.Columns = 1
        feat.DrillHoles = True
        feat.HoleDiameter = 2.8
        self.doc.recompute()

        self.assertIsNotNone(feat.Shape)
        self.assertFalse(feat.Shape.isNull())
        self.assertTrue(feat.Shape.isValid())
        self.assertGreater(feat.Shape.Volume, 0)

    def test_10_hardware_versions_m2_m25(self):
        box_obj = self.doc.addObject("Part::Box", "BoxHw")
        box_obj.Length = 60
        box_obj.Width = 60
        box_obj.Height = 10
        self.doc.recompute()

        feat_m2 = sbg.makeStlBackGridFeature(name="FeatM2", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat_m2.HardwareVersion = "M2"
        feat_m2.HoleDiameter = 2.5
        feat_m2.Rows = 1
        feat_m2.Columns = 1
        self.doc.recompute()
        self.assertTrue(feat_m2.Shape.isValid())

        feat_m25 = sbg.makeStlBackGridFeature(name="FeatM25", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat_m25.HardwareVersion = "M2.5"
        feat_m25.HoleDiameter = 2.8
        feat_m25.Rows = 1
        feat_m25.Columns = 1
        self.doc.recompute()
        self.assertTrue(feat_m25.Shape.isValid())
        # M2.5 hole (dia 2.8) removes slightly more material than M2 hole (dia 2.5)
        self.assertLess(feat_m25.Shape.Volume, feat_m2.Shape.Volume)

    def test_11_detect_recess_and_interactive_fill(self):
        # Create a box with two distinct recesses on top face (Z=20)
        box = Part.makeBox(80, 80, 20)
        r1 = Part.makeCylinder(4, 10, FreeCAD.Vector(25, 40, 20), FreeCAD.Vector(0, 0, -1))
        r2 = Part.makeCylinder(6, 8, FreeCAD.Vector(55, 40, 20), FreeCAD.Vector(0, 0, -1))
        part_recessed = box.cut(r1).cut(r2)

        box_feat = self.doc.addObject("Part::Feature", "RecessedPart")
        box_feat.Shape = part_recessed
        self.doc.recompute()

        # Test detection of recess 1
        normal = FreeCAD.Vector(0, 0, 1)
        center = FreeCAD.Vector(40, 40, 20)
        click_r1 = FreeCAD.Vector(25, 40, 12)
        det_r1 = sbg.detect_recess_or_hole(part_recessed, click_r1, normal, center)
        self.assertAlmostEqual(det_r1["diameter"], 8.0, places=1)
        self.assertAlmostEqual(det_r1["depth"], 10.0, places=1)
        self.assertAlmostEqual(det_r1["center"][0], 25.0, places=1)
        self.assertAlmostEqual(det_r1["center"][1], 40.0, places=1)

        # Test detection of recess 2
        click_r2 = FreeCAD.Vector(55, 40, 15)
        det_r2 = sbg.detect_recess_or_hole(part_recessed, click_r2, normal, center)
        self.assertAlmostEqual(det_r2["diameter"], 12.0, places=1)
        self.assertAlmostEqual(det_r2["depth"], 8.0, places=1)

        # Test interactive fill via feature FilledHolesList
        feat = sbg.makeStlBackGridFeature(name="FeatFillHoles", doc=self.doc, base_obj=box_feat, back_face="Face3")
        feat.PickPoint = FreeCAD.Vector(40, 40, 20)
        feat.DrillHoles = False
        feat.AttachSecondStl = False
        import json
        feat.FilledHolesList = json.dumps([
            {"center": [25.0, 40.0, 20.0], "diameter": 8.0, "depth": 10.0, "through": False},
            {"center": [55.0, 40.0, 20.0], "diameter": 12.0, "depth": 8.0, "through": False}
        ])
        self.doc.recompute()

        self.assertTrue(feat.Shape.isValid())
        # Volume should be fully restored to 80*80*20 = 128000
        self.assertAlmostEqual(feat.Shape.Volume, box.Volume, places=1)

    def test_12_counterbore_holes(self):
        box_obj = self.doc.addObject("Part::Box", "BoxCb")
        box_obj.Length = 60
        box_obj.Width = 60
        box_obj.Height = 20
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatCb", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat.AttachSecondStl = False
        feat.DrillHoles = True
        feat.Rows = 1
        feat.Columns = 1
        feat.HoleDiameter = 2.8
        feat.HoleDepth = 15.0
        feat.Counterbore = True
        feat.CounterboreDiameter = 6.0
        feat.CounterboreDepth = 3.0
        self.doc.recompute()

        self.assertTrue(feat.Shape.isValid())
        # Check that cylindrical faces include counterbore radius (3.0) and main hole radius (1.4)
        cyl_radii = [round(f.Surface.Radius, 1) for f in feat.Shape.Faces if type(f.Surface).__name__ == "Cylinder"]
        self.assertIn(1.4, cyl_radii)
        self.assertIn(3.0, cyl_radii)
        # Verify counterbore was drilled from the OTHER side (Z=0 side, not Z=20 side)
        cb_faces = [f for f in feat.Shape.Faces if type(f.Surface).__name__ == "Cylinder" and abs(f.Surface.Radius - 3.0) < 0.1]
        self.assertTrue(len(cb_faces) > 0)
        for f in cb_faces:
            self.assertLess(f.CenterOfMass.z, 5.0, "Counterbore should be cut from the opposite side near Z=0")

    def test_14_cut_recess_glue_in_alignment(self):
        box_obj = self.doc.addObject("Part::Box", "BoxRecess")
        box_obj.Length = 60
        box_obj.Width = 60
        box_obj.Height = 10
        self.doc.recompute()

        feat = sbg.makeStlBackGridFeature(name="FeatRecess", doc=self.doc, base_obj=box_obj, back_face="Face6")
        feat.AttachmentStyle = "Cut Recess"
        feat.GuideType = "Vertical (Side)"
        feat.RecessDepth = 0.8
        feat.Rows = 1
        feat.Columns = 1
        feat.DrillHoles = False
        self.doc.recompute()

        self.assertTrue(feat.Shape.isValid())
        # Volume should be strictly less than original box volume because recess was cut
        self.assertLess(feat.Shape.Volume, box_obj.Shape.Volume)
        # Complete 20x10mm oval footprint: area ~178.54 mm2 * 0.8mm depth = ~142.83 mm3 cut volume
        self.assertAlmostEqual(box_obj.Shape.Volume - feat.Shape.Volume, 142.83, delta=1.5)
        # Check that the bottom of the cut pocket is a single oval face with 4 edges (2 arcs, 2 straight lines)
        pocket_bottoms = [f for f in feat.Shape.Faces if abs(f.CenterOfMass.z - 9.2) < 0.05]
        self.assertEqual(len(pocket_bottoms), 1)
        self.assertEqual(len(pocket_bottoms[0].Edges), 4)
        self.assertAlmostEqual(pocket_bottoms[0].Area, 178.54, delta=1.0)
        pbb = pocket_bottoms[0].BoundBox
        self.assertAlmostEqual(pbb.XLength, 10.0, delta=0.05)
        self.assertAlmostEqual(pbb.YLength, 20.0, delta=0.05)

    def test_15_drawn_body_part_design_support(self):
        # Test creating a PartDesign Body with an extruded pad
        body = self.doc.addObject("PartDesign::Body", "TestBody")
        sketch = self.doc.addObject("Sketcher::SketchObject", "TestSketch")
        body.addObject(sketch)
        sketch.MapMode = "FlatFace"
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0,0,0), FreeCAD.Vector(40,0,0)))
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(40,0,0), FreeCAD.Vector(40,40,0)))
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(40,40,0), FreeCAD.Vector(0,40,0)))
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0,40,0), FreeCAD.Vector(0,0,0)))
        self.doc.recompute()

        pad = self.doc.addObject("PartDesign::Pad", "TestPad")
        pad.Profile = sketch
        pad.Length = 12.0
        body.addObject(pad)
        self.doc.recompute()

        # Apply feature directly on the PartDesign Body without any STL
        feat = sbg.makeStlBackGridFeature(name="FeatOnBody", doc=self.doc, base_obj=body, back_face="Face6")
        feat.AttachmentStyle = "Cut Recess"
        feat.RecessDepth = 0.8
        feat.DrillHoles = True
        feat.Counterbore = True
        feat.CounterboreDiameter = 5.5
        feat.CounterboreDepth = 2.5
        self.doc.recompute()

        self.assertTrue(feat.Shape.isValid())
        self.assertTrue(feat.Shape.Volume > 0)
        self.assertLess(feat.Shape.Volume, body.Shape.Volume)

    def test_13_mesh_hexagonal_recess_detection_and_extrusion_fill(self):
        # 1. Test synthetic mesh with hexagonal recess
        box = Part.makeBox(60, 60, 20)
        # Create a hexagonal prism
        import math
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

        # Convert to mesh
        m = MeshPart.meshFromShape(Shape=recessed_box, LinearDeflection=0.05)
        mesh_shape = Part.Shape()
        mesh_shape.makeShapeFromMesh(m.Topology, 0.05)
        mesh_solid = Part.Solid(mesh_shape.Shells[0])

        normal = FreeCAD.Vector(0, 0, 1)
        center = FreeCAD.Vector(30, 30, 20)

        # Detect from floor face (depth 6.0mm)
        click_floor = FreeCAD.Vector(30, 30, 14.0)
        det_floor = sbg.detect_recess_or_hole(mesh_solid, click_floor, normal, center)
        self.assertIn("polygon", det_floor.get("shape_type", ""))
        self.assertAlmostEqual(det_floor["depth"], 6.0, places=1)
        self.assertAlmostEqual(det_floor["diameter"], 20.0, places=0)
        self.assertIn("wire_points", det_floor)
        self.assertEqual(len(det_floor["wire_points"]), 6)

        # Detect from rim (Z=20.0)
        click_rim = FreeCAD.Vector(30 + r_hex, 30, 20.0)
        det_rim = sbg.detect_recess_or_hole(mesh_solid, click_rim, normal, center)
        self.assertIn("wire_points", det_rim)

        # Fill via fill_selected_recesses
        fused = sbg.fill_selected_recesses(mesh_solid, normal, center, [det_floor])
        self.assertTrue(fused.isValid())
        # Volume should be fully restored to original box volume (60*60*20 = 72000)
        self.assertAlmostEqual(fused.Volume, box.Volume, delta=100.0)

        # 2. Test real-world housing STL if present
        import os
        housing_stl = "/tmp/4x4x105_housing.stl"
        if os.path.exists(housing_stl):
            m_h = Mesh.Mesh(housing_stl)
            s_h = Part.Shape()
            s_h.makeShapeFromMesh(m_h.Topology, 0.05)
            h_sol = Part.Solid(s_h.Shells[0])
            h_norm = FreeCAD.Vector(0, 1, 0)
            h_center = FreeCAD.Vector(76.5, 112.0, 42.0)
            # Hexagonal recess floor click
            h_click = FreeCAD.Vector(141.9, 107.0, 70.2)
            h_det = sbg.detect_recess_or_hole(h_sol, h_click, h_norm, h_center)
            self.assertIn("polygon", h_det.get("shape_type", ""))
            self.assertAlmostEqual(h_det["depth"], 5.0, places=1)
            self.assertEqual(len(h_det["wire_points"]), 6)
            h_fused = sbg.fill_selected_recesses(h_sol, h_norm, h_center, [h_det])
            self.assertTrue(h_fused.isValid())
            self.assertGreater(h_fused.Volume, h_sol.Volume)

    def test_16_custom_stl_cut_recess(self):
        import tempfile
        # Build a synthetic custom alignment guide STL with a 10x19.8mm flange at Z=[-0.2, 0.0],
        # a narrower 4.8x14.6mm peg at Z=[0.0, 3.0], and a 2.7mm center screw hole.
        r = 5.0
        d = 4.9
        arc1 = Part.Arc(FreeCAD.Vector(r, -d, 0), FreeCAD.Vector(0, -d - r, 0), FreeCAD.Vector(-r, -d, 0)).toShape()
        line1 = Part.LineSegment(FreeCAD.Vector(-r, -d, 0), FreeCAD.Vector(-r, d, 0)).toShape()
        arc2 = Part.Arc(FreeCAD.Vector(-r, d, 0), FreeCAD.Vector(0, d + r, 0), FreeCAD.Vector(r, d, 0)).toShape()
        line2 = Part.LineSegment(FreeCAD.Vector(r, d, 0), FreeCAD.Vector(r, -d, 0)).toShape()
        flange = Part.Face(Part.Wire([arc1, line1, arc2, line2])).extrude(FreeCAD.Vector(0, 0, 0.2))
        flange.translate(FreeCAD.Vector(0, 0, -0.2))
        peg = Part.makeBox(4.8, 14.6, 3.0, FreeCAD.Vector(-2.4, -7.3, 0.0))
        hole = Part.makeCylinder(1.35, 4.0, FreeCAD.Vector(0, 0, -0.5))
        guide_solid = flange.fuse(peg).cut(hole)

        guide_mesh = MeshPart.meshFromShape(Shape=guide_solid, LinearDeflection=0.05)
        with tempfile.NamedTemporaryFile(suffix=".stl", delete=False) as tf:
            stl_path = tf.name
        try:
            guide_mesh.write(stl_path)

            box_obj = self.doc.addObject("Part::Box", "BoxCustomRecess")
            box_obj.Length = 60
            box_obj.Width = 60
            box_obj.Height = 10
            self.doc.recompute()

            feat = sbg.makeStlBackGridFeature(name="FeatCustomRecess", doc=self.doc, base_obj=box_obj, back_face="Face6")
            feat.AttachmentStyle = "Cut Recess"
            feat.GuideType = "Custom STL"
            feat.SecondStlFile = stl_path
            feat.RecessDepth = 0.8
            feat.RecessClearance = 0.2
            feat.Rows = 1
            feat.Columns = 1
            feat.DrillHoles = False
            self.doc.recompute()

            self.assertTrue(feat.Shape.isValid())
            self.assertLess(feat.Shape.Volume, box_obj.Shape.Volume)
            pocket_bottoms = [f for f in feat.Shape.Faces if abs(f.CenterOfMass.z - 9.2) < 0.05]
            self.assertEqual(len(pocket_bottoms), 1)
            pb = pocket_bottoms[0]
            # Base flange is 10.0 x 19.8 mm; with 0.2mm clearance -> 10.4 x 20.2 mm
            self.assertAlmostEqual(pb.BoundBox.XMax - pb.BoundBox.XMin, 10.4, delta=0.15)
            self.assertAlmostEqual(pb.BoundBox.YMax - pb.BoundBox.YMin, 20.2, delta=0.15)
        finally:
            if os.path.exists(stl_path):
                os.remove(stl_path)

    def test_17_autofill_depth_detection_brep_and_mesh(self):
        # Wide shallow blind recess: 16mm dia, 3mm deep on 50x50x10 box
        box = Part.makeBox(50, 50, 10)
        recess = Part.makeCylinder(8.0, 3.0, FreeCAD.Vector(25, 25, 7.0), FreeCAD.Vector(0, 0, 1))
        brep_part = box.cut(recess)
        normal = FreeCAD.Vector(0, 0, 1)
        back_center = FreeCAD.Vector(25, 25, 10.0)

        det_rim = sbg.detect_recess_or_hole(brep_part, FreeCAD.Vector(33, 25, 10.0), normal, back_center)
        self.assertAlmostEqual(det_rim["diameter"], 16.0, places=1)
        self.assertAlmostEqual(det_rim["depth"], 3.0, places=1)
        self.assertFalse(det_rim.get("through", False))

        det_wall = sbg.detect_recess_or_hole(brep_part, FreeCAD.Vector(33, 25, 8.5), normal, back_center)
        self.assertAlmostEqual(det_wall["diameter"], 16.0, places=1)
        self.assertAlmostEqual(det_wall["depth"], 3.0, places=1)
        self.assertFalse(det_wall.get("through", False))

        # Through hole: 10mm dia on 50x50x10 box
        hole = Part.makeCylinder(5.0, 10.0, FreeCAD.Vector(25, 25, 0.0), FreeCAD.Vector(0, 0, 1))
        brep_through = box.cut(hole)
        det_through = sbg.detect_recess_or_hole(brep_through, FreeCAD.Vector(30, 25, 10.0), normal, back_center)
        self.assertAlmostEqual(det_through["diameter"], 10.0, places=1)
        self.assertAlmostEqual(det_through["depth"], 10.0, places=1)
        self.assertTrue(det_through.get("through", False))

        # Tessellated mesh rim click: 16mm dia, 3mm deep
        m = MeshPart.meshFromShape(Shape=brep_part, LinearDeflection=0.1, AngularDeflection=0.5)
        ms = Part.Shape()
        ms.makeShapeFromMesh(m.Topology, 0.05)
        det_mesh_rim = sbg.detect_recess_or_hole(ms, FreeCAD.Vector(33, 25, 10.0), normal, back_center)
        self.assertAlmostEqual(det_mesh_rim["depth"], 3.0, delta=0.2)
        self.assertFalse(det_mesh_rim.get("through", False))

        # Auto fill_holes_on_face (depth=0.0) on blind recess must not protrude past Z=0
        back_face = min(
            [f for f in brep_part.Faces if abs(f.CenterOfMass.z - 10.0) < 1e-3],
            key=lambda f: f.Area,
            default=None,
        )
        # Find the back face with inner wire
        back_faces = [
            f for f in brep_part.Faces
            if abs(f.CenterOfMass.z - 10.0) < 1e-3 and len(f.Wires) >= 2
        ]
        self.assertTrue(back_faces)
        filled_auto = sbg.fill_holes_on_face(brep_part, back_faces[0], back_center, normal, depth=0.0)
        self.assertAlmostEqual(filled_auto.BoundBox.ZMin, 0.0, places=3)
        self.assertAlmostEqual(filled_auto.Volume, box.Volume, places=2)


if __name__ in ("__main__", "test_stl_back_grid_feature"):
    suite = unittest.TestLoader().loadTestsFromTestCase(TestStlBackGridFeature)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
