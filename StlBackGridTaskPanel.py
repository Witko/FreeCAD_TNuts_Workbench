import os
import json
import FreeCAD
import FreeCADGui as Gui
from StlBackGridFeature import (
    detect_recess_or_hole,
    get_face_coordinate_system,
    get_base_shape,
    find_face_at_point,
    _to_vector
)

try:
    from PySide import QtWidgets, QtCore, QtGui
except ImportError:
    try:
        from PySide6 import QtWidgets, QtCore, QtGui
    except ImportError:
        from PySide2 import QtWidgets, QtCore, QtGui


def _to_vector(p):
    if p is None:
        return None
    if isinstance(p, FreeCAD.Vector):
        return p
    try:
        return FreeCAD.Vector(float(p[0]), float(p[1]), float(p[2]))
    except Exception:
        return None


class BackFaceSelectionObserver:
    """Observer to intercept user clicks in the 3D view on shapes, faces, or meshes."""

    def __init__(self, callback):
        self.callback = callback
        self.enabled = True

    def addSelection(self, doc_name, obj_name, sub_name, pnt):
        if not self.enabled:
            return
        doc = FreeCAD.getDocument(doc_name)
        obj = doc.getObject(obj_name) if doc else None
        if obj:
            pt = _to_vector(pnt)
            self.callback(doc, obj, sub_name, pt)


class StlBackGridTaskPanel:
    """
    Qt Task Panel for StlBackGridFeature.
    Allows user to:
    - Pick back face interactively from 3D view on B-Rep shapes or imported STL meshes.
    - Select Skadis hardware version (M2 or M2.5) with automatic hole clearance sizing.
    - Choose Skadis alignment guide orientation (Vertical, Horizontal, Top, Custom STL, None).
    - Configure guide sinking depth into the surface.
    - Set up Skadis staggered pegboard grid pattern (rows, columns, row/col distance).
    - Configure hole drilling and surface planarization / hole filling.
    """

    def __init__(self, obj, is_new=False):
        self.feature = obj
        self.doc = obj.Document if obj and hasattr(obj, "Document") else FreeCAD.ActiveDocument
        self.is_new = is_new
        self.picking_stl = False
        self.picking_face = False
        self.picking_recess = False
        self.observer = None
        self._updating_ui = False
        self._current_picked_recess = None
        self.filled_holes_data = []

        # Backup properties for rollback on cancel/reject
        self.backup_state = self._record_state()

        # Build UI
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Skådis T-Nuts & Back Grid Configuration")
        self._create_ui()

        # Pre-populate from existing 3D selection if feature is not configured yet
        self._check_initial_selection()

        # Load values from feature into UI controls
        self._load_from_feature()

        # Initial preview recompute
        self.recompute_preview()

        # 2-Stage selection initialization:
        # If no BaseObject yet -> start in Stage 1 (pick STL)
        # If BaseObject is set but no BackFace -> start in Stage 2 (pick back face on mesh)
        if not getattr(self.feature, "BaseObject", None):
            self._toggle_stl_picking(True)
        elif not getattr(self.feature, "BackFace", ""):
            self._toggle_face_picking(True)

    def _record_state(self):
        state = {}
        if not self.feature:
            return state
        props = [
            "BaseObject", "BackFace", "PickPoint", "FlipNormal", "FillHoles", "FillDepth",
            "FilledHolesList", "CutProtrusions", "AttachmentStyle", "RecessDepth", "RecessClearance",
            "GuideType", "HardwareVersion", "SinkDepth",
            "SecondStlFile", "AttachSecondStl", "SecondStlScale", "SecondStlRotation",
            "GridType", "Rows", "Columns", "SkadisRowSpacing", "SkadisColSpacing",
            "StaggerRows", "RowSpacing", "ColumnSpacing",
            "OffsetX", "OffsetY", "CenterGrid", "DrillHoles", "HoleDiameter",
            "HoleDepth", "HoleThrough", "Counterbore", "CounterboreDiameter", "CounterboreDepth",
            "CounterboreOtherSide"
        ]
        for p in props:
            if hasattr(self.feature, p):
                val = getattr(self.feature, p)
                state[p] = val
        return state

    def _restore_state(self):
        if not self.feature:
            return
        for p, val in self.backup_state.items():
            try:
                setattr(self.feature, p, val)
            except Exception:
                pass

    def _create_ui(self):
        main_layout = QtWidgets.QVBoxLayout(self.form)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(10)

        # -------------------------------------------------------------
        # 1. Base Model / Body & Back Panel Setup (2 Stages)
        # -------------------------------------------------------------
        group_back = QtWidgets.QGroupBox("1. Base Body / STL & Back Panel Setup")
        layout_back = QtWidgets.QVBoxLayout(group_back)

        # Stage 1: Select Body / STL
        lbl_s1_header = QtWidgets.QLabel("Stage 1: Select Base Body / STL Object")
        lbl_s1_header.setStyleSheet("font-weight: bold; color: #2980b9;")
        layout_back.addWidget(lbl_s1_header)

        self.label_stl_info = QtWidgets.QLabel("Base Body: None selected")
        self.label_stl_info.setStyleSheet("font-weight: bold; color: #2c3e50;")
        layout_back.addWidget(self.label_stl_info)

        layout_stl_pick = QtWidgets.QHBoxLayout()
        self.combo_stl_objects = QtWidgets.QComboBox()
        self.combo_stl_objects.setToolTip("Select base body, part, or STL mesh from document")
        self._populate_stl_combobox()
        self.combo_stl_objects.currentIndexChanged.connect(self._on_stl_combo_changed)
        layout_stl_pick.addWidget(self.combo_stl_objects, 1)

        self.btn_pick_stl = QtWidgets.QPushButton("Pick Body / STL in 3D View")
        self.btn_pick_stl.setCheckable(True)
        self.btn_pick_stl.clicked.connect(self._toggle_stl_picking)
        layout_stl_pick.addWidget(self.btn_pick_stl)
        layout_back.addLayout(layout_stl_pick)

        line_stage_sep = QtWidgets.QFrame()
        line_stage_sep.setFrameShape(QtWidgets.QFrame.HLine)
        line_stage_sep.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout_back.addWidget(line_stage_sep)

        # Stage 2: Select Back Face on Body / Converted Mesh
        lbl_s2_header = QtWidgets.QLabel("Stage 2: Select Back Mounting Surface")
        lbl_s2_header.setStyleSheet("font-weight: bold; color: #27ae60;")
        layout_back.addWidget(lbl_s2_header)

        self.label_face_info = QtWidgets.QLabel("Back Face: None selected")
        self.label_face_info.setStyleSheet("font-weight: bold; color: #2c3e50;")
        layout_back.addWidget(self.label_face_info)

        self.btn_pick_face = QtWidgets.QPushButton("Pick Back Face in 3D View")
        self.btn_pick_face.setCheckable(True)
        self.btn_pick_face.clicked.connect(self._toggle_face_picking)
        layout_back.addWidget(self.btn_pick_face)

        self.check_flip_normal = QtWidgets.QCheckBox("Flip Plane Normal Direction")
        self.check_flip_normal.toggled.connect(self._on_parameter_changed)
        layout_back.addWidget(self.check_flip_normal)

        self.check_fill_holes = QtWidgets.QCheckBox("Fill holes / recesses on back surface")
        self.check_fill_holes.toggled.connect(self._on_parameter_changed)
        layout_back.addWidget(self.check_fill_holes)

        layout_fill_depth = QtWidgets.QHBoxLayout()
        layout_fill_depth.addWidget(QtWidgets.QLabel("Fill Depth (0 = auto):"))
        self.spin_fill_depth = QtWidgets.QDoubleSpinBox()
        self.spin_fill_depth.setRange(0.0, 10000.0)
        self.spin_fill_depth.setSingleStep(1.0)
        self.spin_fill_depth.setSuffix(" mm")
        self.spin_fill_depth.valueChanged.connect(self._on_parameter_changed)
        layout_fill_depth.addWidget(self.spin_fill_depth)
        layout_back.addLayout(layout_fill_depth)

        self.check_cut_protrusions = QtWidgets.QCheckBox("Cut protrusions / level surface to plane")
        self.check_cut_protrusions.toggled.connect(self._on_parameter_changed)
        layout_back.addWidget(self.check_cut_protrusions)

        # Interactive Hole / Recess Filling
        line_fill = QtWidgets.QFrame()
        line_fill.setFrameShape(QtWidgets.QFrame.HLine)
        line_fill.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout_back.addWidget(line_fill)

        lbl_fill_sub = QtWidgets.QLabel("Interactive Hole & Recess Filling (Click & Fill):")
        lbl_fill_sub.setStyleSheet("font-weight: bold; color: #34495e;")
        layout_back.addWidget(lbl_fill_sub)

        self.btn_pick_recess = QtWidgets.QPushButton("Pick Hole / Recess in 3D View")
        self.btn_pick_recess.setCheckable(True)
        self.btn_pick_recess.clicked.connect(self._toggle_recess_picking)
        layout_back.addWidget(self.btn_pick_recess)

        self.label_recess_info = QtWidgets.QLabel("Click a hole or recess in the 3D view")
        self.label_recess_info.setStyleSheet("color: #7f8c8d; font-style: italic;")
        layout_back.addWidget(self.label_recess_info)

        layout_recess_params = QtWidgets.QHBoxLayout()
        layout_recess_params.addWidget(QtWidgets.QLabel("Dia:"))
        self.spin_recess_dia = QtWidgets.QDoubleSpinBox()
        self.spin_recess_dia.setRange(0.1, 1000.0)
        self.spin_recess_dia.setSingleStep(0.5)
        self.spin_recess_dia.setSuffix(" mm")
        self.spin_recess_dia.setValue(6.0)
        layout_recess_params.addWidget(self.spin_recess_dia)

        layout_recess_params.addWidget(QtWidgets.QLabel("Depth:"))
        self.spin_recess_depth = QtWidgets.QDoubleSpinBox()
        self.spin_recess_depth.setRange(0.1, 10000.0)
        self.spin_recess_depth.setSingleStep(0.5)
        self.spin_recess_depth.setSuffix(" mm")
        self.spin_recess_depth.setValue(5.0)
        layout_recess_params.addWidget(self.spin_recess_depth)

        self.check_recess_through = QtWidgets.QCheckBox("Through")
        layout_recess_params.addWidget(self.check_recess_through)
        layout_back.addLayout(layout_recess_params)

        self.btn_fill_recess = QtWidgets.QPushButton("Fill Recess / Hole")
        self.btn_fill_recess.setStyleSheet("font-weight: bold;")
        self.btn_fill_recess.clicked.connect(self._on_fill_recess_clicked)
        layout_back.addWidget(self.btn_fill_recess)

        self.list_filled_recesses = QtWidgets.QListWidget()
        self.list_filled_recesses.setMaximumHeight(80)
        layout_back.addWidget(self.list_filled_recesses)

        layout_fill_btns = QtWidgets.QHBoxLayout()
        self.btn_remove_fill = QtWidgets.QPushButton("Remove Selected")
        self.btn_remove_fill.clicked.connect(self._on_remove_fill_clicked)
        layout_fill_btns.addWidget(self.btn_remove_fill)

        self.btn_clear_fills = QtWidgets.QPushButton("Clear All Fills")
        self.btn_clear_fills.clicked.connect(self._on_clear_fills_clicked)
        layout_fill_btns.addWidget(self.btn_clear_fills)
        layout_back.addLayout(layout_fill_btns)

        main_layout.addWidget(group_back)

        # -------------------------------------------------------------
        # 2. Skådis Alignment Guide / STL Attachment Group
        # -------------------------------------------------------------
        group_stl = QtWidgets.QGroupBox("2. Skådis Alignment Guide & Hardware")
        layout_stl = QtWidgets.QVBoxLayout(group_stl)

        layout_hw = QtWidgets.QHBoxLayout()
        layout_hw.addWidget(QtWidgets.QLabel("Hardware Version:"))
        self.combo_hardware = QtWidgets.QComboBox()
        self.combo_hardware.addItems(["M2.5", "M2"])
        self.combo_hardware.currentIndexChanged.connect(self._on_hardware_version_changed)
        layout_hw.addWidget(self.combo_hardware)
        layout_stl.addLayout(layout_hw)

        layout_att_style = QtWidgets.QHBoxLayout()
        layout_att_style.addWidget(QtWidgets.QLabel("Attachment Style:"))
        self.combo_att_style = QtWidgets.QComboBox()
        self.combo_att_style.addItems([
            "Fuse Guide (Print together)",
            "Cut Recess (Glue-in alignment)",
            "None"
        ])
        self.combo_att_style.currentIndexChanged.connect(self._on_att_style_changed)
        layout_att_style.addWidget(self.combo_att_style)
        layout_stl.addLayout(layout_att_style)

        layout_guide = QtWidgets.QHBoxLayout()
        layout_guide.addWidget(QtWidgets.QLabel("Guide Orientation:"))
        self.combo_guide_type = QtWidgets.QComboBox()
        self.combo_guide_type.addItems([
            "Vertical (Side)",
            "Horizontal (Side)",
            "Top",
            "Custom STL",
            "None"
        ])
        self.combo_guide_type.currentIndexChanged.connect(self._on_guide_type_changed)
        layout_guide.addWidget(self.combo_guide_type)
        layout_stl.addLayout(layout_guide)

        layout_sink = QtWidgets.QHBoxLayout()
        self.label_depth = QtWidgets.QLabel("Sink Depth into Surface:")
        layout_sink.addWidget(self.label_depth)
        self.spin_sink_depth = QtWidgets.QDoubleSpinBox()
        self.spin_sink_depth.setRange(0.0, 50.0)
        self.spin_sink_depth.setSingleStep(0.1)
        self.spin_sink_depth.setSuffix(" mm")
        self.spin_sink_depth.setValue(0.2)
        self.spin_sink_depth.setToolTip("Embeds alignment guide into surface (for fuse) or cuts pocket into surface (for glue-in)")
        self.spin_sink_depth.valueChanged.connect(self._on_parameter_changed)
        layout_sink.addWidget(self.spin_sink_depth)
        layout_stl.addLayout(layout_sink)

        self.widget_clearance = QtWidgets.QWidget()
        layout_clr = QtWidgets.QHBoxLayout(self.widget_clearance)
        layout_clr.setContentsMargins(0, 0, 0, 0)
        layout_clr.addWidget(QtWidgets.QLabel("Recess Clearance:"))
        self.spin_recess_clearance = QtWidgets.QDoubleSpinBox()
        self.spin_recess_clearance.setRange(0.0, 5.0)
        self.spin_recess_clearance.setSingleStep(0.05)
        self.spin_recess_clearance.setSuffix(" mm")
        self.spin_recess_clearance.setValue(0.0)
        self.spin_recess_clearance.setToolTip("Perimeter clearance added to the cut recess pocket for glue-in fit")
        self.spin_recess_clearance.valueChanged.connect(self._on_parameter_changed)
        layout_clr.addWidget(self.spin_recess_clearance)
        layout_stl.addWidget(self.widget_clearance)
        self.widget_clearance.setVisible(False)

        # Custom STL file layout
        self.widget_custom_stl = QtWidgets.QWidget()
        layout_custom = QtWidgets.QHBoxLayout(self.widget_custom_stl)
        layout_custom.setContentsMargins(0, 0, 0, 0)
        self.edit_stl_path = QtWidgets.QLineEdit()
        self.edit_stl_path.setPlaceholderText("Path to custom .stl file")
        self.edit_stl_path.textChanged.connect(self._on_parameter_changed)
        layout_custom.addWidget(self.edit_stl_path)

        self.btn_browse_stl = QtWidgets.QPushButton("Browse...")
        self.btn_browse_stl.clicked.connect(self._browse_stl_file)
        layout_custom.addWidget(self.btn_browse_stl)
        layout_stl.addWidget(self.widget_custom_stl)
        self.widget_custom_stl.setVisible(False)

        layout_stl_params = QtWidgets.QHBoxLayout()
        layout_stl_params.addWidget(QtWidgets.QLabel("Scale:"))
        self.spin_stl_scale = QtWidgets.QDoubleSpinBox()
        self.spin_stl_scale.setRange(0.01, 100.0)
        self.spin_stl_scale.setSingleStep(0.1)
        self.spin_stl_scale.setValue(1.0)
        self.spin_stl_scale.valueChanged.connect(self._on_parameter_changed)
        layout_stl_params.addWidget(self.spin_stl_scale)

        layout_stl_params.addWidget(QtWidgets.QLabel("Rotation:"))
        self.spin_stl_rotation = QtWidgets.QDoubleSpinBox()
        self.spin_stl_rotation.setRange(-360.0, 360.0)
        self.spin_stl_rotation.setSingleStep(15.0)
        self.spin_stl_rotation.setSuffix(" °")
        self.spin_stl_rotation.setValue(0.0)
        self.spin_stl_rotation.valueChanged.connect(self._on_parameter_changed)
        layout_stl_params.addWidget(self.spin_stl_rotation)
        layout_stl.addLayout(layout_stl_params)

        main_layout.addWidget(group_stl)

        # -------------------------------------------------------------
        # 3. 2D Grid Pattern Group
        # -------------------------------------------------------------
        group_grid = QtWidgets.QGroupBox("3. Skådis Pegboard Grid Configuration")
        layout_grid = QtWidgets.QVBoxLayout(group_grid)

        layout_grid_mode = QtWidgets.QHBoxLayout()
        layout_grid_mode.addWidget(QtWidgets.QLabel("Grid Mode:"))
        self.combo_grid_mode = QtWidgets.QComboBox()
        self.combo_grid_mode.addItems(["Skådis Pegboard Grid", "Custom Grid"])
        self.combo_grid_mode.currentIndexChanged.connect(self._on_grid_mode_changed)
        layout_grid_mode.addWidget(self.combo_grid_mode)
        layout_grid.addLayout(layout_grid_mode)

        # Count inputs
        layout_counts = QtWidgets.QHBoxLayout()
        layout_counts.addWidget(QtWidgets.QLabel("Rows Amount (Y):"))
        self.spin_rows = QtWidgets.QSpinBox()
        self.spin_rows.setRange(1, 100)
        self.spin_rows.setValue(2)
        self.spin_rows.valueChanged.connect(self._on_parameter_changed)
        layout_counts.addWidget(self.spin_rows)

        layout_counts.addWidget(QtWidgets.QLabel("Columns Amount (X):"))
        self.spin_cols = QtWidgets.QSpinBox()
        self.spin_cols.setRange(1, 100)
        self.spin_cols.setValue(1)
        self.spin_cols.valueChanged.connect(self._on_parameter_changed)
        layout_counts.addWidget(self.spin_cols)
        layout_grid.addLayout(layout_counts)

        # Skadis spacing inputs (in grid counts: 1 row = 20mm, 1 col = 40mm)
        self.widget_skadis_spacing = QtWidgets.QWidget()
        layout_skadis_sp = QtWidgets.QHBoxLayout(self.widget_skadis_spacing)
        layout_skadis_sp.setContentsMargins(0, 0, 0, 0)
        layout_skadis_sp.addWidget(QtWidgets.QLabel("Row Distance:"))
        self.spin_skadis_row_dist = QtWidgets.QSpinBox()
        self.spin_skadis_row_dist.setRange(1, 100)
        self.spin_skadis_row_dist.setValue(1)
        self.spin_skadis_row_dist.setSuffix(" rows (x20mm)")
        self.spin_skadis_row_dist.valueChanged.connect(self._on_parameter_changed)
        layout_skadis_sp.addWidget(self.spin_skadis_row_dist)

        layout_skadis_sp.addWidget(QtWidgets.QLabel("Col Distance:"))
        self.spin_skadis_col_dist = QtWidgets.QSpinBox()
        self.spin_skadis_col_dist.setRange(1, 100)
        self.spin_skadis_col_dist.setValue(1)
        self.spin_skadis_col_dist.setSuffix(" cols (x40mm)")
        self.spin_skadis_col_dist.valueChanged.connect(self._on_parameter_changed)
        layout_skadis_sp.addWidget(self.spin_skadis_col_dist)
        layout_grid.addWidget(self.widget_skadis_spacing)

        self.check_stagger = QtWidgets.QCheckBox("Stagger alternate rows (Skådis 20mm offset)")
        self.check_stagger.setChecked(True)
        self.check_stagger.toggled.connect(self._on_parameter_changed)
        layout_grid.addWidget(self.check_stagger)

        # Custom spacing inputs (in mm)
        self.widget_custom_spacing = QtWidgets.QWidget()
        layout_custom_sp = QtWidgets.QHBoxLayout(self.widget_custom_spacing)
        layout_custom_sp.setContentsMargins(0, 0, 0, 0)
        layout_custom_sp.addWidget(QtWidgets.QLabel("Row Spacing (Y):"))
        self.spin_row_spacing = QtWidgets.QDoubleSpinBox()
        self.spin_row_spacing.setRange(0.1, 10000.0)
        self.spin_row_spacing.setSingleStep(1.0)
        self.spin_row_spacing.setSuffix(" mm")
        self.spin_row_spacing.setValue(20.0)
        self.spin_row_spacing.valueChanged.connect(self._on_parameter_changed)
        layout_custom_sp.addWidget(self.spin_row_spacing)

        layout_custom_sp.addWidget(QtWidgets.QLabel("Col Spacing (X):"))
        self.spin_col_spacing = QtWidgets.QDoubleSpinBox()
        self.spin_col_spacing.setRange(0.1, 10000.0)
        self.spin_col_spacing.setSingleStep(1.0)
        self.spin_col_spacing.setSuffix(" mm")
        self.spin_col_spacing.setValue(20.0)
        self.spin_col_spacing.valueChanged.connect(self._on_parameter_changed)
        layout_custom_sp.addWidget(self.spin_col_spacing)
        layout_grid.addWidget(self.widget_custom_spacing)
        self.widget_custom_spacing.setVisible(False)

        # Offsets
        layout_offsets = QtWidgets.QHBoxLayout()
        layout_offsets.addWidget(QtWidgets.QLabel("Offset X:"))
        self.spin_offset_x = QtWidgets.QDoubleSpinBox()
        self.spin_offset_x.setRange(-10000.0, 10000.0)
        self.spin_offset_x.setSingleStep(1.0)
        self.spin_offset_x.setSuffix(" mm")
        self.spin_offset_x.setValue(0.0)
        self.spin_offset_x.valueChanged.connect(self._on_parameter_changed)
        layout_offsets.addWidget(self.spin_offset_x)

        layout_offsets.addWidget(QtWidgets.QLabel("Offset Y:"))
        self.spin_offset_y = QtWidgets.QDoubleSpinBox()
        self.spin_offset_y.setRange(-10000.0, 10000.0)
        self.spin_offset_y.setSingleStep(1.0)
        self.spin_offset_y.setSuffix(" mm")
        self.spin_offset_y.setValue(0.0)
        self.spin_offset_y.valueChanged.connect(self._on_parameter_changed)
        layout_offsets.addWidget(self.spin_offset_y)
        layout_grid.addLayout(layout_offsets)

        self.check_center_grid = QtWidgets.QCheckBox("Center Grid on Back Face")
        self.check_center_grid.setChecked(True)
        self.check_center_grid.toggled.connect(self._on_parameter_changed)
        layout_grid.addWidget(self.check_center_grid)

        main_layout.addWidget(group_grid)

        # -------------------------------------------------------------
        # 4. Hole Drilling Group
        # -------------------------------------------------------------
        group_holes = QtWidgets.QGroupBox("4. Mounting Hole Drilling")
        layout_holes = QtWidgets.QVBoxLayout(group_holes)

        self.check_drill_holes = QtWidgets.QCheckBox("Drill holes at grid positions")
        self.check_drill_holes.setChecked(True)
        self.check_drill_holes.toggled.connect(self._on_parameter_changed)
        layout_holes.addWidget(self.check_drill_holes)

        layout_hole_dims = QtWidgets.QHBoxLayout()
        layout_hole_dims.addWidget(QtWidgets.QLabel("Diameter:"))
        self.spin_hole_dia = QtWidgets.QDoubleSpinBox()
        self.spin_hole_dia.setRange(0.1, 1000.0)
        self.spin_hole_dia.setSingleStep(0.1)
        self.spin_hole_dia.setSuffix(" mm")
        self.spin_hole_dia.setValue(2.8)  # Default for M2.5
        self.spin_hole_dia.valueChanged.connect(self._on_parameter_changed)
        layout_hole_dims.addWidget(self.spin_hole_dia)

        layout_hole_dims.addWidget(QtWidgets.QLabel("Depth:"))
        self.spin_hole_depth = QtWidgets.QDoubleSpinBox()
        self.spin_hole_depth.setRange(0.1, 10000.0)
        self.spin_hole_depth.setSingleStep(1.0)
        self.spin_hole_depth.setSuffix(" mm")
        self.spin_hole_depth.setValue(10.0)
        self.spin_hole_depth.valueChanged.connect(self._on_parameter_changed)
        layout_hole_dims.addWidget(self.spin_hole_depth)
        layout_holes.addLayout(layout_hole_dims)

        self.check_hole_through = QtWidgets.QCheckBox("Drill through entire part")
        self.check_hole_through.toggled.connect(self._on_parameter_changed)
        layout_holes.addWidget(self.check_hole_through)

        # Counterbore controls
        self.check_counterbore = QtWidgets.QCheckBox("Add Counterbore to Holes (opposite side)")
        self.check_counterbore.setChecked(False)
        self.check_counterbore.toggled.connect(self._on_counterbore_toggled)
        layout_holes.addWidget(self.check_counterbore)

        self.widget_counterbore = QtWidgets.QWidget()
        layout_cb_dims = QtWidgets.QHBoxLayout(self.widget_counterbore)
        layout_cb_dims.setContentsMargins(0, 0, 0, 0)
        layout_cb_dims.addWidget(QtWidgets.QLabel("CB Dia:"))
        self.spin_cb_dia = QtWidgets.QDoubleSpinBox()
        self.spin_cb_dia.setRange(0.1, 1000.0)
        self.spin_cb_dia.setSingleStep(0.1)
        self.spin_cb_dia.setSuffix(" mm")
        self.spin_cb_dia.setValue(5.5)
        self.spin_cb_dia.valueChanged.connect(self._on_parameter_changed)
        layout_cb_dims.addWidget(self.spin_cb_dia)

        layout_cb_dims.addWidget(QtWidgets.QLabel("CB Depth:"))
        self.spin_cb_depth = QtWidgets.QDoubleSpinBox()
        self.spin_cb_depth.setRange(0.1, 1000.0)
        self.spin_cb_depth.setSingleStep(0.1)
        self.spin_cb_depth.setSuffix(" mm")
        self.spin_cb_depth.setValue(2.5)
        self.spin_cb_depth.valueChanged.connect(self._on_parameter_changed)
        layout_cb_dims.addWidget(self.spin_cb_depth)

        self.check_cb_other_side = QtWidgets.QCheckBox("Opposite Side")
        self.check_cb_other_side.setChecked(True)
        self.check_cb_other_side.setToolTip("Drill counterbore into the opposite (front/inside) surface of the part")
        self.check_cb_other_side.toggled.connect(self._on_parameter_changed)
        layout_cb_dims.addWidget(self.check_cb_other_side)
        layout_holes.addWidget(self.widget_counterbore)
        self.widget_counterbore.setVisible(False)

        main_layout.addWidget(group_holes)

        # -------------------------------------------------------------
        # 5. Interactive Preview Group
        # -------------------------------------------------------------
        group_preview = QtWidgets.QGroupBox("5. Interactive Preview")
        layout_preview = QtWidgets.QVBoxLayout(group_preview)

        layout_prev_controls = QtWidgets.QHBoxLayout()
        self.check_live_preview = QtWidgets.QCheckBox("Live Interactive Preview")
        self.check_live_preview.setChecked(True)
        self.check_live_preview.toggled.connect(self._on_parameter_changed)
        layout_prev_controls.addWidget(self.check_live_preview)

        self.btn_refresh_preview = QtWidgets.QPushButton("Refresh Preview")
        self.btn_refresh_preview.clicked.connect(self.recompute_preview)
        layout_prev_controls.addWidget(self.btn_refresh_preview)
        layout_preview.addLayout(layout_prev_controls)

        self.label_status = QtWidgets.QLabel("Ready")
        self.label_status.setStyleSheet("color: #7f8c8d; font-style: italic;")
        layout_preview.addWidget(self.label_status)

        main_layout.addWidget(group_preview)

        main_layout.addStretch()

    def _populate_stl_combobox(self):
        """Fills the Stage 1 STL object combo box with suitable objects in the document."""
        self.combo_stl_objects.clear()
        self.combo_stl_objects.addItem("-- Select Base Body / STL Object --", "")
        if not self.doc:
            return
        selected_idx = 0
        current_base = getattr(self.feature, "BaseObject", None)
        current_base_name = current_base.Name if current_base else ""
        for obj in self.doc.Objects:
            if obj == self.feature or (self.feature and obj.Name == self.feature.Name):
                continue
            if hasattr(obj, "Mesh") or (hasattr(obj, "Shape") and not obj.Shape.isNull()):
                item_label = f"{obj.Label} ({obj.TypeId})"
                self.combo_stl_objects.addItem(item_label, obj.Name)
                if current_base_name and obj.Name == current_base_name:
                    selected_idx = self.combo_stl_objects.count() - 1
        if selected_idx > 0:
            self.combo_stl_objects.setCurrentIndex(selected_idx)

    def _on_stl_combo_changed(self, index):
        """Called when user picks an object from the Stage 1 combo box."""
        if self._updating_ui:
            return
        obj_name = self.combo_stl_objects.itemData(index)
        if obj_name and self.doc:
            obj = self.doc.getObject(obj_name)
            if obj and obj != self.feature:
                self._set_base_stl_object(obj)

    def _check_initial_selection(self):
        """Inspects current FreeCAD 3D view selection to pre-fill base object and face."""
        if not Gui.Selection.getSelection():
            return
        sel_list = Gui.Selection.getSelectionEx()
        if not sel_list:
            return

        sel_item = sel_list[0]
        obj = sel_item.Object
        sub_elements = sel_item.SubElementNames

        # Guard against picking the preview feature itself
        if obj == self.feature or (self.feature and obj.Name == self.feature.Name):
            return

        if hasattr(obj, "getParentGeoFeatureGroup") and obj.getParentGeoFeatureGroup():
            parent_group = obj.getParentGeoFeatureGroup()
            if hasattr(parent_group, "Shape") and not parent_group.Shape.isNull():
                obj = parent_group

        if not hasattr(self.feature, "BaseObject") or self.feature.BaseObject is None:
            self.feature.BaseObject = obj

        if hasattr(sel_item, "PickedPoints") and sel_item.PickedPoints:
            pnt = _to_vector(sel_item.PickedPoints[0])
            if pnt:
                self.feature.PickPoint = pnt
                base_shape = get_base_shape(obj)
                if base_shape:
                    best_face, best_idx, dist = find_face_at_point(base_shape, pnt)
                    if best_face is not None:
                        self.feature.BackFace = f"Face{best_idx + 1}"
                        return

        if sub_elements:
            for sub in sub_elements:
                if sub.startswith("Face") or sub.startswith("Facet"):
                    self.feature.BackFace = sub
                    break
        else:
            self.feature.BackFace = ""

    def _on_hardware_version_changed(self, index):
        """Updates default hole diameter and counterbore dimensions when hardware version is switched."""
        ver = self.combo_hardware.currentText()
        if ver == "M2":
            self.spin_hole_dia.setValue(2.5)
            self.spin_cb_dia.setValue(4.5)
            self.spin_cb_depth.setValue(2.0)
        else:
            self.spin_hole_dia.setValue(2.8)
            self.spin_cb_dia.setValue(5.5)
            self.spin_cb_depth.setValue(2.5)
        self._on_parameter_changed()

    def _on_counterbore_toggled(self, checked):
        self.widget_counterbore.setVisible(checked)
        self._on_parameter_changed()

    def _on_att_style_changed(self, index):
        """Switches between sink depth (fuse) and recess depth (glue-in) labels."""
        style = self.combo_att_style.currentText()
        if "Cut Recess" in style:
            self.label_depth.setText("Recess Depth for Glue-in:")
            self.spin_sink_depth.setValue(float(getattr(self.feature, "RecessDepth", 0.8)))
            self.widget_clearance.setVisible(True)
        elif "Fuse" in style:
            self.label_depth.setText("Sink Depth into Surface:")
            self.spin_sink_depth.setValue(float(getattr(self.feature, "SinkDepth", 0.2)))
            self.widget_clearance.setVisible(False)
        else:
            self.widget_clearance.setVisible(False)
        self._on_parameter_changed()

    def _on_guide_type_changed(self, index):
        """Toggles custom STL path widget based on selected guide type."""
        gt = self.combo_guide_type.currentText()
        self.widget_custom_stl.setVisible(gt == "Custom STL")
        self._on_parameter_changed()

    def _on_grid_mode_changed(self, index):
        """Switches between Skådis grid and custom spacing widgets."""
        is_skadis = (self.combo_grid_mode.currentIndex() == 0)
        self.widget_skadis_spacing.setVisible(is_skadis)
        self.check_stagger.setVisible(is_skadis)
        self.widget_custom_spacing.setVisible(not is_skadis)
        self._on_parameter_changed()

    def _load_from_feature(self):
        """Loads property values from feature into UI controls."""
        self._updating_ui = True
        try:
            base_obj = getattr(self.feature, "BaseObject", None)
            back_face = getattr(self.feature, "BackFace", "")
            if base_obj:
                if hasattr(base_obj, "Mesh"):
                    self.label_stl_info.setText(f"STL Mesh: {base_obj.Label} (converted to solid)")
                else:
                    self.label_stl_info.setText(f"Base Body: {base_obj.Label} ({base_obj.TypeId})")
                self.btn_pick_face.setEnabled(True)
                if back_face:
                    face_desc = f"{base_obj.Label} ({back_face})"
                else:
                    face_desc = "None selected (click button below)"
                self.label_face_info.setText(f"Back Face: {face_desc}")
                for i in range(self.combo_stl_objects.count()):
                    if self.combo_stl_objects.itemData(i) == base_obj.Name:
                        self.combo_stl_objects.setCurrentIndex(i)
                        break
            else:
                self.label_stl_info.setText("Base Body: None selected")
                self.label_face_info.setText("Back Face: None selected (complete Stage 1 first)")
                self.btn_pick_face.setEnabled(False)

            self.check_flip_normal.setChecked(bool(getattr(self.feature, "FlipNormal", False)))
            self.check_fill_holes.setChecked(bool(getattr(self.feature, "FillHoles", False)))
            self.spin_fill_depth.setValue(float(getattr(self.feature, "FillDepth", 0.0)))
            self.check_cut_protrusions.setChecked(bool(getattr(self.feature, "CutProtrusions", False)))

            # Alignment Guide & Hardware
            hw_ver = str(getattr(self.feature, "HardwareVersion", "M2.5"))
            idx_hw = self.combo_hardware.findText(hw_ver)
            if idx_hw >= 0:
                self.combo_hardware.setCurrentIndex(idx_hw)

            att_style = str(getattr(self.feature, "AttachmentStyle", "Fuse Guide"))
            if not bool(getattr(self.feature, "AttachSecondStl", True)):
                att_style = "None"
            if att_style == "Cut Recess":
                self.combo_att_style.setCurrentIndex(1)
                self.label_depth.setText("Recess Depth for Glue-in:")
                self.spin_sink_depth.setValue(float(getattr(self.feature, "RecessDepth", 0.8)))
                self.spin_recess_clearance.setValue(float(getattr(self.feature, "RecessClearance", 0.0)))
                self.widget_clearance.setVisible(True)
            elif att_style == "None":
                self.combo_att_style.setCurrentIndex(2)
                self.widget_clearance.setVisible(False)
            else:
                self.combo_att_style.setCurrentIndex(0)
                self.label_depth.setText("Sink Depth into Surface:")
                self.spin_sink_depth.setValue(float(getattr(self.feature, "SinkDepth", 0.2)))
                self.widget_clearance.setVisible(False)

            guide_type = str(getattr(self.feature, "GuideType", "Vertical (Side)"))
            if not bool(getattr(self.feature, "AttachSecondStl", True)):
                guide_type = "None"
            idx_guide = self.combo_guide_type.findText(guide_type)
            if idx_guide >= 0:
                self.combo_guide_type.setCurrentIndex(idx_guide)
            self.widget_custom_stl.setVisible(guide_type == "Custom STL")

            if att_style == "Cut Recess":
                self.spin_sink_depth.setValue(float(getattr(self.feature, "RecessDepth", 0.8)))
            else:
                self.spin_sink_depth.setValue(float(getattr(self.feature, "SinkDepth", 0.2)))
            self.edit_stl_path.setText(str(getattr(self.feature, "SecondStlFile", "")))
            self.spin_stl_scale.setValue(float(getattr(self.feature, "SecondStlScale", 1.0)))
            self.spin_stl_rotation.setValue(float(getattr(self.feature, "SecondStlRotation", 0.0)))

            # Grid Pattern
            grid_type = str(getattr(self.feature, "GridType", "Skadis"))
            if grid_type == "Skadis":
                self.combo_grid_mode.setCurrentIndex(0)
                self.widget_skadis_spacing.setVisible(True)
                self.check_stagger.setVisible(True)
                self.widget_custom_spacing.setVisible(False)
            else:
                self.combo_grid_mode.setCurrentIndex(1)
                self.widget_skadis_spacing.setVisible(False)
                self.check_stagger.setVisible(False)
                self.widget_custom_spacing.setVisible(True)

            self.spin_rows.setValue(int(getattr(self.feature, "Rows", 2)))
            self.spin_cols.setValue(int(getattr(self.feature, "Columns", 1)))
            self.spin_skadis_row_dist.setValue(int(getattr(self.feature, "SkadisRowSpacing", 1)))
            self.spin_skadis_col_dist.setValue(int(getattr(self.feature, "SkadisColSpacing", 1)))
            self.check_stagger.setChecked(bool(getattr(self.feature, "StaggerRows", True)))

            self.spin_row_spacing.setValue(float(getattr(self.feature, "RowSpacing", 20.0)))
            self.spin_col_spacing.setValue(float(getattr(self.feature, "ColumnSpacing", 40.0)))
            self.spin_offset_x.setValue(float(getattr(self.feature, "OffsetX", 0.0)))
            self.spin_offset_y.setValue(float(getattr(self.feature, "OffsetY", 0.0)))
            self.check_center_grid.setChecked(bool(getattr(self.feature, "CenterGrid", True)))

            # Interactive recess fills
            fills_json = str(getattr(self.feature, "FilledHolesList", "[]")).strip()
            try:
                self.filled_holes_data = json.loads(fills_json) if fills_json else []
                if not isinstance(self.filled_holes_data, list):
                    self.filled_holes_data = []
            except Exception:
                self.filled_holes_data = []
            self._update_filled_recesses_ui()

            # Drilling & Counterbore
            self.check_drill_holes.setChecked(bool(getattr(self.feature, "DrillHoles", True)))
            self.spin_hole_dia.setValue(float(getattr(self.feature, "HoleDiameter", 2.8)))
            self.spin_hole_depth.setValue(float(getattr(self.feature, "HoleDepth", 10.0)))
            self.check_hole_through.setChecked(bool(getattr(self.feature, "HoleThrough", False)))

            has_cb = bool(getattr(self.feature, "Counterbore", False))
            self.check_counterbore.setChecked(has_cb)
            self.widget_counterbore.setVisible(has_cb)
            self.spin_cb_dia.setValue(float(getattr(self.feature, "CounterboreDiameter", 5.5)))
            self.spin_cb_depth.setValue(float(getattr(self.feature, "CounterboreDepth", 2.5)))
            if hasattr(self, "check_cb_other_side"):
                self.check_cb_other_side.setChecked(bool(getattr(self.feature, "CounterboreOtherSide", True)))
        finally:
            self._updating_ui = False

    def _sync_to_feature(self):
        """Transfers current UI input values into feature properties."""
        if not self.feature:
            return

        self.feature.FlipNormal = self.check_flip_normal.isChecked()
        self.feature.FillHoles = self.check_fill_holes.isChecked()
        self.feature.FillDepth = self.spin_fill_depth.value()
        self.feature.CutProtrusions = self.check_cut_protrusions.isChecked()
        self.feature.FilledHolesList = json.dumps(self.filled_holes_data)

        # Alignment Guide & Hardware
        self.feature.HardwareVersion = self.combo_hardware.currentText()
        att_text = self.combo_att_style.currentText()
        if "Cut Recess" in att_text:
            self.feature.AttachmentStyle = "Cut Recess"
            self.feature.RecessDepth = self.spin_sink_depth.value()
            if hasattr(self.feature, "RecessClearance"):
                self.feature.RecessClearance = self.spin_recess_clearance.value()
            self.feature.AttachSecondStl = True
        elif "None" in att_text:
            self.feature.AttachmentStyle = "None"
            self.feature.AttachSecondStl = False
        else:
            self.feature.AttachmentStyle = "Fuse Guide"
            self.feature.SinkDepth = self.spin_sink_depth.value()
            self.feature.AttachSecondStl = (self.combo_guide_type.currentText() != "None")

        self.feature.GuideType = self.combo_guide_type.currentText()
        if self.feature.GuideType == "None":
            self.feature.AttachSecondStl = False
        self.feature.SecondStlFile = self.edit_stl_path.text().strip()
        self.feature.SecondStlScale = self.spin_stl_scale.value()
        self.feature.SecondStlRotation = self.spin_stl_rotation.value()

        # Grid Pattern
        self.feature.GridType = "Skadis" if self.combo_grid_mode.currentIndex() == 0 else "Custom"
        self.feature.Rows = self.spin_rows.value()
        self.feature.Columns = self.spin_cols.value()
        self.feature.SkadisRowSpacing = self.spin_skadis_row_dist.value()
        self.feature.SkadisColSpacing = self.spin_skadis_col_dist.value()
        self.feature.StaggerRows = self.check_stagger.isChecked()

        self.feature.RowSpacing = self.spin_row_spacing.value()
        self.feature.ColumnSpacing = self.spin_col_spacing.value()
        self.feature.OffsetX = self.spin_offset_x.value()
        self.feature.OffsetY = self.spin_offset_y.value()
        self.feature.CenterGrid = self.check_center_grid.isChecked()

        # Drilling & Counterbore
        self.feature.DrillHoles = self.check_drill_holes.isChecked()
        self.feature.HoleDiameter = self.spin_hole_dia.value()
        self.feature.HoleDepth = self.spin_hole_depth.value()
        self.feature.HoleThrough = self.check_hole_through.isChecked()

        self.feature.Counterbore = self.check_counterbore.isChecked()
        self.feature.CounterboreDiameter = self.spin_cb_dia.value()
        self.feature.CounterboreDepth = self.spin_cb_depth.value()
        if hasattr(self.feature, "CounterboreOtherSide"):
            self.feature.CounterboreOtherSide = self.check_cb_other_side.isChecked() if hasattr(self, "check_cb_other_side") else True

    def _on_parameter_changed(self, *args):
        """Triggered on any UI input change to keep feature updated and recompute preview."""
        if self._updating_ui:
            return
        self._sync_to_feature()
        if self.check_live_preview.isChecked():
            self.recompute_preview()

    def recompute_preview(self):
        """Recomputes document and updates 3D viewport preview."""
        if not self.feature or not self.doc:
            return
        try:
            # Auto-hide base object (the imported STL) so the user interacts with the mesh feature
            if hasattr(self.feature, "BaseObject") and self.feature.BaseObject:
                base_vobj = getattr(self.feature.BaseObject, "ViewObject", None)
                if base_vobj:
                    base_vobj.Visibility = False
            feat_vobj = getattr(self.feature, "ViewObject", None)
            if feat_vobj:
                feat_vobj.Visibility = True

            self.doc.recompute()
            has_face = bool(getattr(self.feature, "BackFace", "").strip())
            if has_face:
                self.label_status.setText("Preview updated")
            else:
                self.label_status.setText("Click back surface in 3D view to choose mounting plane")
        except Exception as e:
            self.label_status.setText(f"Preview error: {e}")
            FreeCAD.Console.PrintError(f"StlBackGrid Preview Error: {e}\n")

    def _stop_all_picking(self):
        """Disables all active 3D picking observers and resets button states."""
        self.picking_stl = False
        self.picking_face = False
        self.picking_recess = False
        if hasattr(self, "btn_pick_stl"):
            self.btn_pick_stl.setChecked(False)
            self.btn_pick_stl.setText("Pick STL in 3D View")
            self.btn_pick_stl.setStyleSheet("")
        if hasattr(self, "btn_pick_face"):
            self.btn_pick_face.setChecked(False)
            self.btn_pick_face.setText("Pick Back Face on Mesh in 3D View")
            self.btn_pick_face.setStyleSheet("")
        if hasattr(self, "btn_pick_recess"):
            self.btn_pick_recess.setChecked(False)
            self.btn_pick_recess.setText("Pick Hole / Recess in 3D View")
            self.btn_pick_recess.setStyleSheet("")
        if self.observer:
            self.observer.enabled = False
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass

    def _toggle_stl_picking(self, checked):
        if checked:
            if self.picking_face or self.picking_recess:
                self._stop_face_picking()
                self._stop_recess_picking()
            self.picking_stl = True
            self.btn_pick_stl.setChecked(True)
            self.btn_pick_stl.setText("Click STL in 3D view...")
            self.btn_pick_stl.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold;")
            if not self.observer:
                self.observer = BackFaceSelectionObserver(self._on_selection_clicked)
            self.observer.enabled = True
            try:
                Gui.Selection.addObserver(self.observer)
            except Exception:
                pass
        else:
            self._stop_stl_picking()

    def _stop_stl_picking(self):
        self.picking_stl = False
        if hasattr(self, "btn_pick_stl"):
            self.btn_pick_stl.setChecked(False)
            self.btn_pick_stl.setText("Pick STL in 3D View")
            self.btn_pick_stl.setStyleSheet("")
        if not self.picking_face and not self.picking_recess and self.observer:
            self.observer.enabled = False
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass

    def _toggle_face_picking(self, checked):
        if checked:
            if not getattr(self.feature, "BaseObject", None):
                self._toggle_stl_picking(True)
                return
            if self.picking_stl or self.picking_recess:
                self._stop_stl_picking()
                self._stop_recess_picking()
            self.picking_face = True
            self.btn_pick_face.setChecked(True)
            self.btn_pick_face.setText("Click back surface in 3D view...")
            self.btn_pick_face.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold;")
            if not self.observer:
                self.observer = BackFaceSelectionObserver(self._on_selection_clicked)
            self.observer.enabled = True
            try:
                Gui.Selection.addObserver(self.observer)
            except Exception:
                pass
        else:
            self._stop_face_picking()

    def _stop_face_picking(self):
        self.picking_face = False
        if hasattr(self, "btn_pick_face"):
            self.btn_pick_face.setChecked(False)
            self.btn_pick_face.setText("Pick Back Face on Mesh in 3D View")
            self.btn_pick_face.setStyleSheet("")
        if not self.picking_stl and not self.picking_recess and self.observer:
            self.observer.enabled = False
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass

    def _toggle_recess_picking(self, checked):
        if checked:
            if self.picking_stl or self.picking_face:
                self._stop_stl_picking()
                self._stop_face_picking()
            self.picking_recess = True
            self.btn_pick_recess.setChecked(True)
            self.btn_pick_recess.setText("Click hole/recess in 3D view...")
            self.btn_pick_recess.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold;")
            if not self.observer:
                self.observer = BackFaceSelectionObserver(self._on_selection_clicked)
            self.observer.enabled = True
            try:
                Gui.Selection.addObserver(self.observer)
            except Exception:
                pass
        else:
            self._stop_recess_picking()

    def _stop_recess_picking(self):
        self.picking_recess = False
        if hasattr(self, "btn_pick_recess"):
            self.btn_pick_recess.setChecked(False)
            self.btn_pick_recess.setText("Pick Hole / Recess in 3D View")
            self.btn_pick_recess.setStyleSheet("")
        if not self.picking_stl and not self.picking_face and self.observer:
            self.observer.enabled = False
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass

    def _on_selection_clicked(self, doc, obj, sub_name, pnt):
        """Dispatches 3D view clicks based on current picking mode."""
        pnt = _to_vector(pnt)
        if self.picking_recess:
            self._on_recess_picked(doc, obj, sub_name, pnt)
        elif self.picking_stl:
            self._on_stl_picked(doc, obj, sub_name, pnt)
        else:
            self._on_face_picked(doc, obj, sub_name, pnt)

    def _on_stl_picked(self, doc, obj, sub_name, pnt):
        """Stage 1: Handles selection of the STL / base object in 3D view."""
        self._stop_stl_picking()
        if not obj:
            return
        if obj == self.feature or (self.feature and obj.Name == self.feature.Name):
            return
        self._set_base_stl_object(obj)

    def _set_base_stl_object(self, obj):
        """Sets the selected base object (STL mesh or drawn body), and advances to Stage 2."""
        if not obj or not self.feature:
            return
        if hasattr(obj, "getParentGeoFeatureGroup") and obj.getParentGeoFeatureGroup():
            parent_group = obj.getParentGeoFeatureGroup()
            if hasattr(parent_group, "Shape") and not parent_group.Shape.isNull():
                obj = parent_group

        self.feature.BaseObject = obj
        self.feature.BackFace = ""
        self.feature.PickPoint = FreeCAD.Vector(0, 0, 0)

        self._updating_ui = True
        try:
            self._populate_stl_combobox()
            for i in range(self.combo_stl_objects.count()):
                if self.combo_stl_objects.itemData(i) == obj.Name:
                    self.combo_stl_objects.setCurrentIndex(i)
                    break
        finally:
            self._updating_ui = False

        if hasattr(obj, "Mesh"):
            self.label_stl_info.setText(f"STL Mesh: {obj.Label} (converted to solid)")
        else:
            self.label_stl_info.setText(f"Solid Body: {obj.Label} ({obj.TypeId})")
        self.btn_pick_face.setEnabled(True)

        # Recompute preview converts the STL into mesh shape, hides original STL, and displays converted mesh
        self.recompute_preview()

        # Advance to Stage 2: Pick back face on converted mesh
        self._toggle_face_picking(True)
        self.label_face_info.setText("Back Face: Click back mounting surface in 3D view...")

    def _on_recess_picked(self, doc, obj, sub_name, pnt):
        """Analyzes clicked recess/hole on mesh or shape and populates fill parameters."""
        if not obj or not self.feature:
            return

        base_obj = getattr(self.feature, "BaseObject", None)
        shape = get_base_shape(base_obj) if base_obj else None
        if shape is None or shape.isNull():
            if hasattr(self.feature, "Shape") and not self.feature.Shape.isNull():
                shape = self.feature.Shape

        if shape is None or shape.isNull():
            self.label_recess_info.setText("Error: No valid shape to inspect")
            return

        # Determine back plane coordinate system
        back_face_name = getattr(self.feature, "BackFace", "").strip()
        pick_pt = getattr(self.feature, "PickPoint", None)
        face = None

        if pick_pt and hasattr(shape, "Faces"):
            face, _, _ = find_face_at_point(shape, pick_pt)

        if face is None and back_face_name and hasattr(shape, "Faces"):
            for sub in back_face_name.split(";"):
                sub = sub.strip()
                if sub.startswith("Face"):
                    try:
                        idx = int(sub[4:]) - 1
                        if 0 <= idx < len(shape.Faces):
                            face = shape.Faces[idx]
                            break
                    except Exception:
                        pass
                elif sub.startswith("Facet"):
                    try:
                        idx = int(sub[5:]) - 1
                        if 0 <= idx < len(shape.Faces):
                            face = shape.Faces[idx]
                            break
                    except Exception:
                        pass

        if face is None and hasattr(shape, "Faces") and len(shape.Faces) > 0:
            face = shape.Faces[0]

        flip_norm = bool(getattr(self.feature, "FlipNormal", False))
        normal, center, _, _ = get_face_coordinate_system(shape, face, flip_normal=flip_norm)

        click_pnt = pnt if pnt else (center - normal * 2.0)
        res = detect_recess_or_hole(shape, click_pnt, normal, center, clicked_face=sub_name)

        self._current_picked_recess = res
        self.spin_recess_dia.setValue(res["diameter"])
        self.spin_recess_depth.setValue(res["depth"])
        shape_kind = res.get("shape_type", "recess")
        self.label_recess_info.setText(
            f"Picked: {shape_kind} Ø{res['diameter']:.1f}mm, Depth {res['depth']:.1f}mm at ({res['center'][0]:.1f}, {res['center'][1]:.1f})"
        )

        # Immediately place the detected recess plug into the model and recompute preview
        fill_item = {
            "center": res["center"],
            "diameter": res["diameter"],
            "depth": res["depth"],
            "through": self.check_recess_through.isChecked(),
            "shape_type": shape_kind
        }
        if "wire_points" in res:
            fill_item["wire_points"] = res["wire_points"]
        if "extrude_vector" in res:
            fill_item["extrude_vector"] = res["extrude_vector"]

        # Check if already in filled_holes_data near this center (within 2mm)
        matched_idx = -1
        c_new = FreeCAD.Vector(fill_item["center"][0], fill_item["center"][1], fill_item["center"][2])
        for idx, existing in enumerate(self.filled_holes_data):
            c_exist = existing.get("center", [0, 0, 0])
            c_v = FreeCAD.Vector(c_exist[0], c_exist[1], c_exist[2])
            if (c_v - c_new).Length < 2.0:
                matched_idx = idx
                break

        if matched_idx >= 0:
            self.filled_holes_data[matched_idx] = fill_item
        else:
            self.filled_holes_data.append(fill_item)

        self._update_filled_recesses_ui()
        self._on_parameter_changed()
        self.label_status.setText(f"Filled {shape_kind}: Ø{res['diameter']:.1f}mm placed and leveled flush")

    def _on_fill_recess_clicked(self):
        """Adds current picked/configured recess to the fill list and recomputes preview."""
        center = None
        if self._current_picked_recess and "center" in self._current_picked_recess:
            center = self._current_picked_recess["center"]
        else:
            pnt = getattr(self.feature, "PickPoint", FreeCAD.Vector(0, 0, 0))
            center = [float(pnt.x), float(pnt.y), float(pnt.z)]

        dia = self.spin_recess_dia.value()
        depth = self.spin_recess_depth.value()
        through = self.check_recess_through.isChecked()

        fill_item = {
            "center": center,
            "diameter": dia,
            "depth": depth,
            "through": through
        }
        if self._current_picked_recess:
            if "shape_type" in self._current_picked_recess:
                fill_item["shape_type"] = self._current_picked_recess["shape_type"]
            if "wire_points" in self._current_picked_recess:
                fill_item["wire_points"] = self._current_picked_recess["wire_points"]
            if "extrude_vector" in self._current_picked_recess:
                fill_item["extrude_vector"] = self._current_picked_recess["extrude_vector"]

        # If already in list near center, replace with updated values
        matched_idx = -1
        c_new = FreeCAD.Vector(center[0], center[1], center[2])
        for idx, existing in enumerate(self.filled_holes_data):
            c_exist = existing.get("center", [0, 0, 0])
            c_v = FreeCAD.Vector(c_exist[0], c_exist[1], c_exist[2])
            if (c_v - c_new).Length < 2.0:
                matched_idx = idx
                break

        if matched_idx >= 0:
            self.filled_holes_data[matched_idx] = fill_item
        else:
            self.filled_holes_data.append(fill_item)

        self._update_filled_recesses_ui()
        self._on_parameter_changed()
        stype = fill_item.get("shape_type", "recess")
        self.label_status.setText(f"Filled {stype}: Ø{dia:.1f}mm, Depth {depth:.1f}mm placed and leveled flush")

    def _on_remove_fill_clicked(self):
        """Removes the selected filled recess from the list."""
        idx = self.list_filled_recesses.currentRow()
        if 0 <= idx < len(self.filled_holes_data):
            self.filled_holes_data.pop(idx)
            self._update_filled_recesses_ui()
            self._on_parameter_changed()
            self.label_status.setText("Removed selected fill")

    def _on_clear_fills_clicked(self):
        """Clears all filled recesses."""
        if self.filled_holes_data:
            self.filled_holes_data.clear()
            self._update_filled_recesses_ui()
            self._on_parameter_changed()
            self.label_status.setText("Cleared all filled recesses")

    def _update_filled_recesses_ui(self):
        """Refreshes the QListWidget with current filled holes/recesses."""
        self.list_filled_recesses.clear()
        for idx, item in enumerate(self.filled_holes_data):
            c = item.get("center", [0, 0, 0])
            dia = item.get("diameter", 0.0)
            dep = "through" if item.get("through") else f"{item.get('depth', 0.0):.1f}mm"
            stype = str(item.get("shape_type", "Recess")).capitalize()
            desc = f"#{idx+1}: {stype} Ø{dia:.1f}mm x {dep} at ({c[0]:.1f}, {c[1]:.1f})"
            self.list_filled_recesses.addItem(desc)

    def _on_face_picked(self, doc, obj, sub_name, pnt):
        """Stage 2: Handles 3D face / surface clicks on the converted mesh feature."""
        self._stop_face_picking()
        if not obj or not self.feature:
            return

        pnt = _to_vector(pnt)

        # If user clicked on the preview feature itself (the converted mesh)
        if obj == self.feature or (self.feature and obj.Name == self.feature.Name):
            if sub_name:
                self.feature.BackFace = sub_name
            elif pnt and hasattr(self.feature, "Shape") and self.feature.Shape.Faces:
                min_d = float('inf')
                best_face_idx = 0
                for idx, f in enumerate(self.feature.Shape.Faces):
                    d = (f.CenterOfMass - pnt).Length
                    if d < min_d:
                        min_d = d
                        best_face_idx = idx
                self.feature.BackFace = f"Face{best_face_idx + 1}"
            if pnt:
                self.feature.PickPoint = pnt
            base_obj = getattr(self.feature, "BaseObject", None)
            base_label = base_obj.Label if base_obj else self.feature.Label
            face_name = self.feature.BackFace if self.feature.BackFace else "Picked"
            self.label_face_info.setText(f"Back Face: {base_label} ({face_name})")
            self._on_parameter_changed()
            return

        # If BaseObject was not set yet, treat this click as Stage 1
        if not getattr(self.feature, "BaseObject", None):
            self._set_base_stl_object(obj)
            return

        # If user clicked on the base object directly
        target_obj = self.feature.BaseObject
        if pnt:
            self.feature.PickPoint = pnt

        if hasattr(target_obj, "Mesh"):
            m = target_obj.Mesh
            best_idx = 0
            if pnt and m.CountFacets > 0:
                min_d = float('inf')
                for f in m.Facets:
                    fc = FreeCAD.Vector(
                        (f.Points[0][0] + f.Points[1][0] + f.Points[2][0]) / 3.0,
                        (f.Points[0][1] + f.Points[1][1] + f.Points[2][1]) / 3.0,
                        (f.Points[0][2] + f.Points[1][2] + f.Points[2][2]) / 3.0
                    )
                    d = (fc - pnt).Length
                    if d < min_d:
                        min_d = d
                        best_idx = f.Index
            self.feature.BackFace = f"Facet{best_idx + 1}"
            self.label_face_info.setText(f"Back Face: {target_obj.Label} (Mesh Facet {best_idx + 1})")
        elif sub_name:
            self.feature.BackFace = sub_name
            self.label_face_info.setText(f"Back Face: {target_obj.Label} ({sub_name})")
        else:
            base_shape = get_base_shape(target_obj)
            best_face_name = "Face1"
            if pnt and base_shape and hasattr(base_shape, "Faces"):
                best_f, best_idx, dist = find_face_at_point(base_shape, pnt)
                if best_f is not None:
                    best_face_name = f"Face{best_idx + 1}"
            self.feature.BackFace = best_face_name
            self.label_face_info.setText(f"Back Face: {target_obj.Label} ({best_face_name})")

        self._on_parameter_changed()

    def _browse_stl_file(self):
        current_path = self.edit_stl_path.text().strip()
        start_dir = os.path.dirname(current_path) if current_path and os.path.isdir(os.path.dirname(current_path)) else ""
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.form,
            "Select Custom STL File",
            start_dir,
            "STL / STEP Files (*.stl *.step *.stp);;All Files (*.*)"
        )
        if file_path:
            self.edit_stl_path.setText(file_path)
            self._on_parameter_changed()

    def getStandardButtons(self):
        try:
            ok_val = QtWidgets.QDialogButtonBox.Ok.value if hasattr(QtWidgets.QDialogButtonBox.Ok, "value") else int(QtWidgets.QDialogButtonBox.Ok)
            cancel_val = QtWidgets.QDialogButtonBox.Cancel.value if hasattr(QtWidgets.QDialogButtonBox.Cancel, "value") else int(QtWidgets.QDialogButtonBox.Cancel)
            return ok_val | cancel_val
        except Exception:
            return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        """User clicked OK. Save changes and finalize."""
        self._stop_all_picking()
        self._sync_to_feature()
        if self.doc:
            self.doc.recompute()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        """User clicked Cancel. Roll back to prior state or remove new feature."""
        self._stop_all_picking()
        if self.is_new:
            try:
                if hasattr(self.feature, "BaseObject") and self.feature.BaseObject:
                    base_vobj = getattr(self.feature.BaseObject, "ViewObject", None)
                    if base_vobj:
                        base_vobj.Visibility = True
                self.doc.removeObject(self.feature.Name)
                self.doc.recompute()
            except Exception as e:
                FreeCAD.Console.PrintError(f"StlBackGrid rollback error: {e}\n")
        else:
            self._restore_state()
            if self.doc:
                self.doc.recompute()
        Gui.Control.closeDialog()
        return True
