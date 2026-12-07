"""Task panel coordinator for StlBackGridFeature."""

from __future__ import annotations

import json
import os
from typing import Any

import FreeCAD
import FreeCADGui as Gui

from freecad.tnuts_workbench.core.recess import detect_recess_or_hole
from freecad.tnuts_workbench.core.shape_utils import (
    find_face_at_point,
    get_base_shape,
    get_face_coordinate_system,
)
from freecad.tnuts_workbench.core.utils import to_vector
from freecad.tnuts_workbench.gui.qt_compat import QtWidgets
from freecad.tnuts_workbench.gui.selection import BackFaceSelectionObserver
from freecad.tnuts_workbench.gui.widgets import (
    BaseFaceWidget,
    DrillingWidget,
    GridWidget,
    GuideWidget,
    SurfaceOpsWidget,
)
from freecad.tnuts_workbench.models import HARDWARE_PRESETS

_BACKUP_PROPS = [
    "BaseObject",
    "BackFace",
    "PickPoint",
    "FlipNormal",
    "FillHoles",
    "FillDepth",
    "FilledHolesList",
    "CutProtrusions",
    "AttachmentStyle",
    "RecessDepth",
    "RecessClearance",
    "GuideType",
    "HardwareVersion",
    "SinkDepth",
    "SecondStlFile",
    "AttachSecondStl",
    "SecondStlScale",
    "SecondStlRotation",
    "GridType",
    "Rows",
    "Columns",
    "SkadisRowSpacing",
    "SkadisColSpacing",
    "StaggerRows",
    "RowSpacing",
    "ColumnSpacing",
    "OffsetX",
    "OffsetY",
    "CenterGrid",
    "DrillHoles",
    "HoleDiameter",
    "HoleDepth",
    "HoleThrough",
    "Counterbore",
    "CounterboreDiameter",
    "CounterboreDepth",
    "CounterboreOtherSide",
]


class StlBackGridTaskPanel:
    """
    Qt Task Panel coordinator for StlBackGridFeature.
    Composes 5 modular QGroupBox widgets plus the Interactive Preview section,
    manages 3D selection picking, state backup/restore, and feature sync.
    """

    def __init__(self, obj: Any, is_new: bool = False) -> None:
        self.feature = obj
        self.doc = (
            obj.Document
            if obj and hasattr(obj, "Document")
            else FreeCAD.ActiveDocument
        )
        self.is_new = is_new
        self.picking_stl = False
        self.picking_face = False
        self.picking_recess = False
        self.observer: BackFaceSelectionObserver | None = None
        self._updating_ui = False
        self._current_picked_recess: dict[str, Any] | None = None
        self.filled_holes_data: list[dict[str, Any]] = []

        self.backup_state = self._record_state()

        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Skådis T-Nuts & Back Grid Configuration")
        self._create_ui()

        self._check_initial_selection()
        self._load_from_feature()
        self.recompute_preview()

        if not getattr(self.feature, "BaseObject", None):
            self._toggle_stl_picking(True)
        elif not getattr(self.feature, "BackFace", ""):
            self._toggle_face_picking(True)

    # ------------------------------------------------------------------
    # Delegating properties for section widget controls
    # ------------------------------------------------------------------
    @property
    def label_stl_info(self):
        return self.base_face_widget.label_stl_info

    @property
    def combo_stl_objects(self):
        return self.base_face_widget.combo_stl_objects

    @property
    def btn_pick_stl(self):
        return self.base_face_widget.btn_pick_stl

    @property
    def label_face_info(self):
        return self.base_face_widget.label_face_info

    @property
    def btn_pick_face(self):
        return self.base_face_widget.btn_pick_face

    @property
    def check_flip_normal(self):
        return self.base_face_widget.check_flip_normal

    @property
    def check_fill_holes(self):
        return self.surface_ops_widget.check_fill_holes

    @property
    def spin_fill_depth(self):
        return self.surface_ops_widget.spin_fill_depth

    @property
    def check_cut_protrusions(self):
        return self.surface_ops_widget.check_cut_protrusions

    @property
    def btn_pick_recess(self):
        return self.surface_ops_widget.btn_pick_recess

    @property
    def label_recess_info(self):
        return self.surface_ops_widget.label_recess_info

    @property
    def spin_recess_dia(self):
        return self.surface_ops_widget.spin_recess_dia

    @property
    def spin_recess_depth(self):
        return self.surface_ops_widget.spin_recess_depth

    @property
    def check_recess_through(self):
        return self.surface_ops_widget.check_recess_through

    @property
    def btn_fill_recess(self):
        return self.surface_ops_widget.btn_fill_recess

    @property
    def list_filled_recesses(self):
        return self.surface_ops_widget.list_filled_recesses

    @property
    def btn_remove_fill(self):
        return self.surface_ops_widget.btn_remove_fill

    @property
    def btn_clear_fills(self):
        return self.surface_ops_widget.btn_clear_fills

    @property
    def combo_hardware(self):
        return self.guide_widget.combo_hardware

    @property
    def combo_att_style(self):
        return self.guide_widget.combo_att_style

    @property
    def combo_guide_type(self):
        return self.guide_widget.combo_guide_type

    @property
    def label_depth(self):
        return self.guide_widget.label_depth

    @property
    def spin_sink_depth(self):
        return self.guide_widget.spin_sink_depth

    @property
    def widget_clearance(self):
        return self.guide_widget.widget_clearance

    @property
    def spin_recess_clearance(self):
        return self.guide_widget.spin_recess_clearance

    @property
    def widget_custom_stl(self):
        return self.guide_widget.widget_custom_stl

    @property
    def edit_stl_path(self):
        return self.guide_widget.edit_stl_path

    @property
    def btn_browse_stl(self):
        return self.guide_widget.btn_browse_stl

    @property
    def spin_stl_scale(self):
        return self.guide_widget.spin_stl_scale

    @property
    def spin_stl_rotation(self):
        return self.guide_widget.spin_stl_rotation

    @property
    def combo_grid_mode(self):
        return self.grid_widget.combo_grid_mode

    @property
    def spin_rows(self):
        return self.grid_widget.spin_rows

    @property
    def spin_cols(self):
        return self.grid_widget.spin_cols

    @property
    def widget_skadis_spacing(self):
        return self.grid_widget.widget_skadis_spacing

    @property
    def spin_skadis_row_dist(self):
        return self.grid_widget.spin_skadis_row_dist

    @property
    def spin_skadis_col_dist(self):
        return self.grid_widget.spin_skadis_col_dist

    @property
    def check_stagger(self):
        return self.grid_widget.check_stagger

    @property
    def widget_custom_spacing(self):
        return self.grid_widget.widget_custom_spacing

    @property
    def spin_row_spacing(self):
        return self.grid_widget.spin_row_spacing

    @property
    def spin_col_spacing(self):
        return self.grid_widget.spin_col_spacing

    @property
    def spin_offset_x(self):
        return self.grid_widget.spin_offset_x

    @property
    def spin_offset_y(self):
        return self.grid_widget.spin_offset_y

    @property
    def check_center_grid(self):
        return self.grid_widget.check_center_grid

    @property
    def check_drill_holes(self):
        return self.drilling_widget.check_drill_holes

    @property
    def spin_hole_dia(self):
        return self.drilling_widget.spin_hole_dia

    @property
    def spin_hole_depth(self):
        return self.drilling_widget.spin_hole_depth

    @property
    def check_hole_through(self):
        return self.drilling_widget.check_hole_through

    @property
    def check_counterbore(self):
        return self.drilling_widget.check_counterbore

    @property
    def widget_counterbore(self):
        return self.drilling_widget.widget_counterbore

    @property
    def spin_cb_dia(self):
        return self.drilling_widget.spin_cb_dia

    @property
    def spin_cb_depth(self):
        return self.drilling_widget.spin_cb_depth

    @property
    def check_cb_other_side(self):
        return self.drilling_widget.check_cb_other_side

    # ------------------------------------------------------------------
    # State backup / restore
    # ------------------------------------------------------------------
    def _record_state(self) -> dict[str, Any]:
        state: dict[str, Any] = {}
        if not self.feature:
            return state
        for p in _BACKUP_PROPS:
            if hasattr(self.feature, p):
                state[p] = getattr(self.feature, p)
        return state

    def _restore_state(self) -> None:
        if not self.feature:
            return
        for p, val in self.backup_state.items():
            try:
                setattr(self.feature, p, val)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # UI Construction & Wiring
    # ------------------------------------------------------------------
    def _create_ui(self) -> None:
        main_layout = QtWidgets.QVBoxLayout(self.form)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(10)

        self.base_face_widget = BaseFaceWidget(self.form)
        self.base_face_widget.populate_stl_combobox(self.doc, self.feature)
        self.base_face_widget.stl_combo_changed.connect(self._on_stl_combo_changed)
        self.base_face_widget.pick_stl_toggled.connect(self._toggle_stl_picking)
        self.base_face_widget.pick_face_toggled.connect(self._toggle_face_picking)
        self.base_face_widget.parameter_changed.connect(self._on_parameter_changed)
        main_layout.addWidget(self.base_face_widget)

        self.surface_ops_widget = SurfaceOpsWidget(self.form)
        self.surface_ops_widget.parameter_changed.connect(self._on_parameter_changed)
        self.surface_ops_widget.pick_recess_toggled.connect(self._toggle_recess_picking)
        self.surface_ops_widget.fill_recess_clicked.connect(self._on_fill_recess_clicked)
        self.surface_ops_widget.remove_fill_clicked.connect(self._on_remove_fill_clicked)
        self.surface_ops_widget.clear_fills_clicked.connect(self._on_clear_fills_clicked)
        main_layout.addWidget(self.surface_ops_widget)

        self.guide_widget = GuideWidget(self.form)
        self.guide_widget.hardware_version_changed.connect(
            self._on_hardware_version_changed
        )
        self.guide_widget.att_style_changed.connect(self._on_att_style_changed)
        self.guide_widget.guide_type_changed.connect(self._on_guide_type_changed)
        self.guide_widget.browse_stl_clicked.connect(self._browse_stl_file)
        self.guide_widget.parameter_changed.connect(self._on_parameter_changed)
        main_layout.addWidget(self.guide_widget)

        self.grid_widget = GridWidget(self.form)
        self.grid_widget.grid_mode_changed.connect(self._on_grid_mode_changed)
        self.grid_widget.parameter_changed.connect(self._on_parameter_changed)
        main_layout.addWidget(self.grid_widget)

        self.drilling_widget = DrillingWidget(self.form)
        self.drilling_widget.counterbore_toggled.connect(self._on_counterbore_toggled)
        self.drilling_widget.parameter_changed.connect(self._on_parameter_changed)
        main_layout.addWidget(self.drilling_widget)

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

    def _populate_stl_combobox(self) -> None:
        self.base_face_widget.populate_stl_combobox(self.doc, self.feature)

    def _on_stl_combo_changed(self, index: int) -> None:
        if self._updating_ui:
            return
        obj_name = self.combo_stl_objects.itemData(index)
        if obj_name and self.doc:
            obj = self.doc.getObject(obj_name)
            if obj and obj != self.feature:
                self._set_base_stl_object(obj)

    def _check_initial_selection(self) -> None:
        if not Gui.Selection.getSelection():
            return
        sel_list = Gui.Selection.getSelectionEx()
        if not sel_list:
            return

        sel_item = sel_list[0]
        obj = sel_item.Object
        sub_elements = sel_item.SubElementNames

        if obj == self.feature or (self.feature and obj.Name == self.feature.Name):
            return

        if hasattr(obj, "getParentGeoFeatureGroup") and obj.getParentGeoFeatureGroup():
            parent_group = obj.getParentGeoFeatureGroup()
            if hasattr(parent_group, "Shape") and not parent_group.Shape.isNull():
                obj = parent_group

        if not getattr(self.feature, "BaseObject", None):
            if hasattr(obj, "Shape") or hasattr(obj, "Mesh"):
                self.feature.BaseObject = obj
                self._updating_ui = True
                try:
                    self._populate_stl_combobox()
                finally:
                    self._updating_ui = False
                if sel_item.PickedPoints:
                    self.feature.PickPoint = sel_item.PickedPoints[0]
                if not sub_elements and sel_item.PickedPoints and hasattr(obj, "Shape"):
                    best_f, best_idx, _ = find_face_at_point(
                        obj.Shape, sel_item.PickedPoints[0]
                    )
                    if best_f is not None:
                        self.feature.BackFace = f"Face{best_idx + 1}"
                        return

        if sub_elements:
            for sub in sub_elements:
                if sub.startswith("Face") or sub.startswith("Facet"):
                    self.feature.BackFace = sub
                    break
        else:
            self.feature.BackFace = ""

    def _on_hardware_version_changed(self, index: int) -> None:
        ver = self.combo_hardware.currentText()
        preset = HARDWARE_PRESETS.get(ver, HARDWARE_PRESETS["M2.5"])
        self.spin_hole_dia.setValue(preset.hole_diameter)
        self.spin_cb_dia.setValue(preset.counterbore_diameter)
        self.spin_cb_depth.setValue(preset.counterbore_depth)
        self._on_parameter_changed()

    def _on_counterbore_toggled(self, checked: bool) -> None:
        self.widget_counterbore.setVisible(checked)
        self._on_parameter_changed()

    def _on_att_style_changed(self, index: int) -> None:
        style = self.combo_att_style.currentText()
        if "Cut Recess" in style:
            self.label_depth.setText("Recess Depth for Glue-in:")
            self.spin_sink_depth.setValue(
                float(getattr(self.feature, "RecessDepth", 0.8))
            )
            self.widget_clearance.setVisible(True)
        elif "Fuse" in style:
            self.label_depth.setText("Sink Depth into Surface:")
            self.spin_sink_depth.setValue(
                float(getattr(self.feature, "SinkDepth", 0.2))
            )
            self.widget_clearance.setVisible(False)
        else:
            self.widget_clearance.setVisible(False)
        self._on_parameter_changed()

    def _on_guide_type_changed(self, index: int) -> None:
        gt = self.combo_guide_type.currentText()
        self.widget_custom_stl.setVisible(gt == "Custom STL")
        self._on_parameter_changed()

    def _on_grid_mode_changed(self, index: int) -> None:
        is_skadis = self.combo_grid_mode.currentIndex() == 0
        self.widget_skadis_spacing.setVisible(is_skadis)
        self.check_stagger.setVisible(is_skadis)
        self.widget_custom_spacing.setVisible(not is_skadis)
        self._on_parameter_changed()

    def _load_from_feature(self) -> None:
        self._updating_ui = True
        try:
            base_obj = getattr(self.feature, "BaseObject", None)
            back_face = getattr(self.feature, "BackFace", "")
            if base_obj:
                if hasattr(base_obj, "Mesh"):
                    self.label_stl_info.setText(
                        f"STL Mesh: {base_obj.Label} (converted to solid)"
                    )
                else:
                    self.label_stl_info.setText(
                        f"Base Body: {base_obj.Label} ({base_obj.TypeId})"
                    )
                self.btn_pick_face.setEnabled(True)
                face_desc = (
                    f"{base_obj.Label} ({back_face})"
                    if back_face
                    else "None selected (click button below)"
                )
                self.label_face_info.setText(f"Back Face: {face_desc}")
                for i in range(self.combo_stl_objects.count()):
                    if self.combo_stl_objects.itemData(i) == base_obj.Name:
                        self.combo_stl_objects.setCurrentIndex(i)
                        break
            else:
                self.label_stl_info.setText("Base Body: None selected")
                self.label_face_info.setText(
                    "Back Face: None selected (complete Stage 1 first)"
                )
                self.btn_pick_face.setEnabled(False)

            self.check_flip_normal.setChecked(
                bool(getattr(self.feature, "FlipNormal", False))
            )
            self.check_fill_holes.setChecked(
                bool(getattr(self.feature, "FillHoles", False))
            )
            self.spin_fill_depth.setValue(
                float(getattr(self.feature, "FillDepth", 0.0))
            )
            self.check_cut_protrusions.setChecked(
                bool(getattr(self.feature, "CutProtrusions", False))
            )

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
                self.spin_sink_depth.setValue(
                    float(getattr(self.feature, "RecessDepth", 0.8))
                )
                self.spin_recess_clearance.setValue(
                    float(getattr(self.feature, "RecessClearance", 0.0))
                )
                self.widget_clearance.setVisible(True)
            elif att_style == "None":
                self.combo_att_style.setCurrentIndex(2)
                self.widget_clearance.setVisible(False)
            else:
                self.combo_att_style.setCurrentIndex(0)
                self.label_depth.setText("Sink Depth into Surface:")
                self.spin_sink_depth.setValue(
                    float(getattr(self.feature, "SinkDepth", 0.2))
                )
                self.widget_clearance.setVisible(False)

            guide_type = str(getattr(self.feature, "GuideType", "Vertical (Side)"))
            if not bool(getattr(self.feature, "AttachSecondStl", True)):
                guide_type = "None"
            idx_guide = self.combo_guide_type.findText(guide_type)
            if idx_guide >= 0:
                self.combo_guide_type.setCurrentIndex(idx_guide)
            self.widget_custom_stl.setVisible(guide_type == "Custom STL")

            if att_style == "Cut Recess":
                self.spin_sink_depth.setValue(
                    float(getattr(self.feature, "RecessDepth", 0.8))
                )
            else:
                self.spin_sink_depth.setValue(
                    float(getattr(self.feature, "SinkDepth", 0.2))
                )
            self.edit_stl_path.setText(str(getattr(self.feature, "SecondStlFile", "")))
            self.spin_stl_scale.setValue(
                float(getattr(self.feature, "SecondStlScale", 1.0))
            )
            self.spin_stl_rotation.setValue(
                float(getattr(self.feature, "SecondStlRotation", 0.0))
            )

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
            self.spin_skadis_row_dist.setValue(
                int(getattr(self.feature, "SkadisRowSpacing", 1))
            )
            self.spin_skadis_col_dist.setValue(
                int(getattr(self.feature, "SkadisColSpacing", 1))
            )
            self.check_stagger.setChecked(
                bool(getattr(self.feature, "StaggerRows", True))
            )

            self.spin_row_spacing.setValue(
                float(getattr(self.feature, "RowSpacing", 20.0))
            )
            self.spin_col_spacing.setValue(
                float(getattr(self.feature, "ColumnSpacing", 40.0))
            )
            self.spin_offset_x.setValue(float(getattr(self.feature, "OffsetX", 0.0)))
            self.spin_offset_y.setValue(float(getattr(self.feature, "OffsetY", 0.0)))
            self.check_center_grid.setChecked(
                bool(getattr(self.feature, "CenterGrid", True))
            )

            fills_json = str(getattr(self.feature, "FilledHolesList", "[]")).strip()
            try:
                self.filled_holes_data = json.loads(fills_json) if fills_json else []
                if not isinstance(self.filled_holes_data, list):
                    self.filled_holes_data = []
            except Exception:
                self.filled_holes_data = []
            self._update_filled_recesses_ui()

            self.check_drill_holes.setChecked(
                bool(getattr(self.feature, "DrillHoles", True))
            )
            self.spin_hole_dia.setValue(
                float(getattr(self.feature, "HoleDiameter", 2.8))
            )
            self.spin_hole_depth.setValue(
                float(getattr(self.feature, "HoleDepth", 10.0))
            )
            self.check_hole_through.setChecked(
                bool(getattr(self.feature, "HoleThrough", False))
            )

            has_cb = bool(getattr(self.feature, "Counterbore", False))
            self.check_counterbore.setChecked(has_cb)
            self.widget_counterbore.setVisible(has_cb)
            self.spin_cb_dia.setValue(
                float(getattr(self.feature, "CounterboreDiameter", 5.5))
            )
            self.spin_cb_depth.setValue(
                float(getattr(self.feature, "CounterboreDepth", 2.5))
            )
            self.check_cb_other_side.setChecked(
                bool(getattr(self.feature, "CounterboreOtherSide", True))
            )
        finally:
            self._updating_ui = False

    def _sync_to_feature(self) -> None:
        if not self.feature:
            return

        self.feature.FlipNormal = self.check_flip_normal.isChecked()
        self.feature.FillHoles = self.check_fill_holes.isChecked()
        self.feature.FillDepth = self.spin_fill_depth.value()
        self.feature.CutProtrusions = self.check_cut_protrusions.isChecked()
        self.feature.FilledHolesList = json.dumps(self.filled_holes_data)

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
            self.feature.AttachSecondStl = self.combo_guide_type.currentText() != "None"

        self.feature.GuideType = self.combo_guide_type.currentText()
        if self.feature.GuideType == "None":
            self.feature.AttachSecondStl = False
        self.feature.SecondStlFile = self.edit_stl_path.text().strip()
        self.feature.SecondStlScale = self.spin_stl_scale.value()
        self.feature.SecondStlRotation = self.spin_stl_rotation.value()

        self.feature.GridType = (
            "Skadis" if self.combo_grid_mode.currentIndex() == 0 else "Custom"
        )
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

        self.feature.DrillHoles = self.check_drill_holes.isChecked()
        self.feature.HoleDiameter = self.spin_hole_dia.value()
        self.feature.HoleDepth = self.spin_hole_depth.value()
        self.feature.HoleThrough = self.check_hole_through.isChecked()

        self.feature.Counterbore = self.check_counterbore.isChecked()
        self.feature.CounterboreDiameter = self.spin_cb_dia.value()
        self.feature.CounterboreDepth = self.spin_cb_depth.value()
        if hasattr(self.feature, "CounterboreOtherSide"):
            self.feature.CounterboreOtherSide = self.check_cb_other_side.isChecked()

    def _on_parameter_changed(self, *args: Any) -> None:
        if self._updating_ui:
            return
        self._sync_to_feature()
        if self.check_live_preview.isChecked():
            self.recompute_preview()

    def recompute_preview(self) -> None:
        if not self.feature or not self.doc:
            return
        try:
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
                self.label_status.setText(
                    "Click back surface in 3D view to choose mounting plane"
                )
        except Exception as e:
            self.label_status.setText(f"Preview error: {e}")
            FreeCAD.Console.PrintError(f"StlBackGrid Preview Error: {e}\n")

    def _ensure_observer(self) -> None:
        if not self.observer:
            self.observer = BackFaceSelectionObserver(self._on_selection_clicked)
        self.observer.enabled = True
        try:
            Gui.Selection.addObserver(self.observer)
        except Exception:
            pass

    def _release_observer_if_idle(self) -> None:
        if (
            not self.picking_stl
            and not self.picking_face
            and not self.picking_recess
            and self.observer
        ):
            self.observer.enabled = False
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass

    def _stop_all_picking(self) -> None:
        self.picking_stl = False
        self.picking_face = False
        self.picking_recess = False
        self.btn_pick_stl.setChecked(False)
        self.btn_pick_stl.setText("Pick STL in 3D View")
        self.btn_pick_stl.setStyleSheet("")
        self.btn_pick_face.setChecked(False)
        self.btn_pick_face.setText("Pick Back Face on Mesh in 3D View")
        self.btn_pick_face.setStyleSheet("")
        self.btn_pick_recess.setChecked(False)
        self.btn_pick_recess.setText("Pick Hole / Recess in 3D View")
        self.btn_pick_recess.setStyleSheet("")
        if self.observer:
            self.observer.enabled = False
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass

    def _toggle_stl_picking(self, checked: bool) -> None:
        if checked:
            if self.picking_face or self.picking_recess:
                self._stop_face_picking()
                self._stop_recess_picking()
            self.picking_stl = True
            self.btn_pick_stl.setChecked(True)
            self.btn_pick_stl.setText("Click STL in 3D view...")
            self.btn_pick_stl.setStyleSheet(
                "background-color: #2980b9; color: white; font-weight: bold;"
            )
            self._ensure_observer()
        else:
            self._stop_stl_picking()

    def _stop_stl_picking(self) -> None:
        self.picking_stl = False
        self.btn_pick_stl.setChecked(False)
        self.btn_pick_stl.setText("Pick STL in 3D View")
        self.btn_pick_stl.setStyleSheet("")
        self._release_observer_if_idle()

    def _toggle_face_picking(self, checked: bool) -> None:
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
            self.btn_pick_face.setStyleSheet(
                "background-color: #27ae60; color: white; font-weight: bold;"
            )
            self._ensure_observer()
        else:
            self._stop_face_picking()

    def _stop_face_picking(self) -> None:
        self.picking_face = False
        self.btn_pick_face.setChecked(False)
        self.btn_pick_face.setText("Pick Back Face on Mesh in 3D View")
        self.btn_pick_face.setStyleSheet("")
        self._release_observer_if_idle()

    def _toggle_recess_picking(self, checked: bool) -> None:
        if checked:
            if self.picking_stl or self.picking_face:
                self._stop_stl_picking()
                self._stop_face_picking()
            self.picking_recess = True
            self.btn_pick_recess.setChecked(True)
            self.btn_pick_recess.setText("Click hole/recess in 3D view...")
            self.btn_pick_recess.setStyleSheet(
                "background-color: #e67e22; color: white; font-weight: bold;"
            )
            self._ensure_observer()
        else:
            self._stop_recess_picking()

    def _stop_recess_picking(self) -> None:
        self.picking_recess = False
        self.btn_pick_recess.setChecked(False)
        self.btn_pick_recess.setText("Pick Hole / Recess in 3D View")
        self.btn_pick_recess.setStyleSheet("")
        self._release_observer_if_idle()

    def _on_selection_clicked(
        self, doc: Any, obj: Any, sub_name: str, pnt: Any
    ) -> None:
        pnt = to_vector(pnt)
        if self.picking_recess:
            self._on_recess_picked(doc, obj, sub_name, pnt)
        elif self.picking_stl:
            self._on_stl_picked(doc, obj, sub_name, pnt)
        else:
            self._on_face_picked(doc, obj, sub_name, pnt)

    def _on_stl_picked(self, doc: Any, obj: Any, sub_name: str, pnt: Any) -> None:
        self._stop_stl_picking()
        if not obj:
            return
        if obj == self.feature or (self.feature and obj.Name == self.feature.Name):
            return
        self._set_base_stl_object(obj)

    def _set_base_stl_object(self, obj: Any) -> None:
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

        self.recompute_preview()
        self._toggle_face_picking(True)
        self.label_face_info.setText(
            "Back Face: Click back mounting surface in 3D view..."
        )

    def _upsert_filled_hole(self, fill_item: dict[str, Any]) -> None:
        center = fill_item.get("center", [0.0, 0.0, 0.0])
        c_new = FreeCAD.Vector(center[0], center[1], center[2])
        matched_idx = -1
        for idx, existing in enumerate(self.filled_holes_data):
            c_exist = existing.get("center", [0.0, 0.0, 0.0])
            c_v = FreeCAD.Vector(c_exist[0], c_exist[1], c_exist[2])
            if (c_v - c_new).Length < 2.0:
                matched_idx = idx
                break
        if matched_idx >= 0:
            self.filled_holes_data[matched_idx] = fill_item
        else:
            self.filled_holes_data.append(fill_item)

    def _on_recess_picked(self, doc: Any, obj: Any, sub_name: str, pnt: Any) -> None:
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
        normal, center, _, _ = get_face_coordinate_system(
            shape, face, flip_normal=flip_norm
        )

        click_pnt = pnt if pnt else (center - normal * 2.0)
        res = detect_recess_or_hole(
            shape, click_pnt, normal, center, clicked_face=sub_name
        )

        self._current_picked_recess = res
        self.spin_recess_dia.setValue(res["diameter"])
        self.spin_recess_depth.setValue(res["depth"])
        detected_through = bool(res.get("through", False))
        self.check_recess_through.setChecked(detected_through)
        shape_kind = res.get("shape_type", "recess")
        self.label_recess_info.setText(
            f"Picked: {shape_kind} Ø{res['diameter']:.1f}mm, Depth {res['depth']:.1f}mm "
            f"at ({res['center'][0]:.1f}, {res['center'][1]:.1f})"
        )

        fill_item: dict[str, Any] = {
            "center": res["center"],
            "diameter": res["diameter"],
            "depth": res["depth"],
            "through": detected_through or self.check_recess_through.isChecked(),
            "shape_type": shape_kind,
        }
        if "wire_points" in res:
            fill_item["wire_points"] = res["wire_points"]
        if "extrude_vector" in res:
            fill_item["extrude_vector"] = res["extrude_vector"]

        self._upsert_filled_hole(fill_item)
        self._update_filled_recesses_ui()
        self._on_parameter_changed()
        self.label_status.setText(
            f"Filled {shape_kind}: Ø{res['diameter']:.1f}mm placed and leveled flush"
        )

    def _on_fill_recess_clicked(self) -> None:
        if self._current_picked_recess and "center" in self._current_picked_recess:
            center = self._current_picked_recess["center"]
        else:
            pnt = getattr(self.feature, "PickPoint", FreeCAD.Vector(0, 0, 0))
            center = [float(pnt.x), float(pnt.y), float(pnt.z)]

        dia = self.spin_recess_dia.value()
        depth = self.spin_recess_depth.value()
        through = self.check_recess_through.isChecked()

        fill_item: dict[str, Any] = {
            "center": center,
            "diameter": dia,
            "depth": depth,
            "through": through,
        }
        if self._current_picked_recess:
            for key in ("shape_type", "wire_points", "extrude_vector"):
                if key in self._current_picked_recess:
                    fill_item[key] = self._current_picked_recess[key]

        self._upsert_filled_hole(fill_item)
        self._update_filled_recesses_ui()
        self._on_parameter_changed()
        stype = fill_item.get("shape_type", "recess")
        self.label_status.setText(
            f"Filled {stype}: Ø{dia:.1f}mm, Depth {depth:.1f}mm placed and leveled flush"
        )

    def _on_remove_fill_clicked(self) -> None:
        idx = self.list_filled_recesses.currentRow()
        if 0 <= idx < len(self.filled_holes_data):
            self.filled_holes_data.pop(idx)
            self._update_filled_recesses_ui()
            self._on_parameter_changed()
            self.label_status.setText("Removed selected fill")

    def _on_clear_fills_clicked(self) -> None:
        if self.filled_holes_data:
            self.filled_holes_data.clear()
            self._update_filled_recesses_ui()
            self._on_parameter_changed()
            self.label_status.setText("Cleared all filled recesses")

    def _update_filled_recesses_ui(self) -> None:
        self.list_filled_recesses.clear()
        for idx, item in enumerate(self.filled_holes_data):
            c = item.get("center", [0, 0, 0])
            dia = item.get("diameter", 0.0)
            dep = (
                "through"
                if item.get("through")
                else f"{item.get('depth', 0.0):.1f}mm"
            )
            stype = str(item.get("shape_type", "Recess")).capitalize()
            desc = (
                f"#{idx + 1}: {stype} Ø{dia:.1f}mm x {dep} at ({c[0]:.1f}, {c[1]:.1f})"
            )
            self.list_filled_recesses.addItem(desc)

    def _on_face_picked(self, doc: Any, obj: Any, sub_name: str, pnt: Any) -> None:
        self._stop_face_picking()
        if not obj or not self.feature:
            return

        pnt = to_vector(pnt)

        if obj == self.feature or (self.feature and obj.Name == self.feature.Name):
            if sub_name:
                self.feature.BackFace = sub_name
            elif pnt and hasattr(self.feature, "Shape") and self.feature.Shape.Faces:
                min_d = float("inf")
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

        if not getattr(self.feature, "BaseObject", None):
            self._set_base_stl_object(obj)
            return

        target_obj = self.feature.BaseObject
        if pnt:
            self.feature.PickPoint = pnt

        if hasattr(target_obj, "Mesh"):
            m = target_obj.Mesh
            best_idx = 0
            if pnt and m.CountFacets > 0:
                min_d = float("inf")
                for f in m.Facets:
                    fc = FreeCAD.Vector(
                        (f.Points[0][0] + f.Points[1][0] + f.Points[2][0]) / 3.0,
                        (f.Points[0][1] + f.Points[1][1] + f.Points[2][1]) / 3.0,
                        (f.Points[0][2] + f.Points[1][2] + f.Points[2][2]) / 3.0,
                    )
                    d = (fc - pnt).Length
                    if d < min_d:
                        min_d = d
                        best_idx = f.Index
            self.feature.BackFace = f"Facet{best_idx + 1}"
            self.label_face_info.setText(
                f"Back Face: {target_obj.Label} (Mesh Facet {best_idx + 1})"
            )
        elif sub_name:
            self.feature.BackFace = sub_name
            self.label_face_info.setText(f"Back Face: {target_obj.Label} ({sub_name})")
        else:
            base_shape = get_base_shape(target_obj)
            best_face_name = "Face1"
            if pnt and base_shape and hasattr(base_shape, "Faces"):
                best_f, best_idx, _ = find_face_at_point(base_shape, pnt)
                if best_f is not None:
                    best_face_name = f"Face{best_idx + 1}"
            self.feature.BackFace = best_face_name
            self.label_face_info.setText(
                f"Back Face: {target_obj.Label} ({best_face_name})"
            )

        self._on_parameter_changed()

    def _browse_stl_file(self) -> None:
        current_path = self.edit_stl_path.text().strip()
        start_dir = (
            os.path.dirname(current_path)
            if current_path and os.path.isdir(os.path.dirname(current_path))
            else ""
        )
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.form,
            "Select Custom STL File",
            start_dir,
            "STL / STEP Files (*.stl *.step *.stp);;All Files (*.*)",
        )
        if file_path:
            self.edit_stl_path.setText(file_path)
            self._on_parameter_changed()

    def getStandardButtons(self) -> int:
        try:
            ok_val = (
                QtWidgets.QDialogButtonBox.Ok.value
                if hasattr(QtWidgets.QDialogButtonBox.Ok, "value")
                else int(QtWidgets.QDialogButtonBox.Ok)
            )
            cancel_val = (
                QtWidgets.QDialogButtonBox.Cancel.value
                if hasattr(QtWidgets.QDialogButtonBox.Cancel, "value")
                else int(QtWidgets.QDialogButtonBox.Cancel)
            )
            return ok_val | cancel_val
        except Exception:
            return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self) -> bool:
        self._stop_all_picking()
        self._sync_to_feature()
        if self.doc:
            self.doc.recompute()
        Gui.Control.closeDialog()
        return True

    def reject(self) -> bool:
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
