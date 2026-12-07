"""QGroupBox widget for Stage 1 (Base Body/STL) and Stage 2 (Back Face) selection."""

from __future__ import annotations

from typing import Any

from freecad.tnuts_workbench.gui.qt_compat import QtCore, QtWidgets


class BaseFaceWidget(QtWidgets.QGroupBox):
    """Base Body / STL and Back Mounting Surface selection controls."""

    stl_combo_changed = QtCore.Signal(int)
    pick_stl_toggled = QtCore.Signal(bool)
    pick_face_toggled = QtCore.Signal(bool)
    parameter_changed = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("1. Base Body / STL & Back Panel Setup", parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)

        # Stage 1: Select Body / STL
        lbl_s1 = QtWidgets.QLabel("Stage 1: Select Base Body / STL Object")
        lbl_s1.setStyleSheet("font-weight: bold; color: #2980b9;")
        layout.addWidget(lbl_s1)

        self.label_stl_info = QtWidgets.QLabel("Base Body: None selected")
        self.label_stl_info.setStyleSheet("font-weight: bold; color: #2c3e50;")
        layout.addWidget(self.label_stl_info)

        layout_stl_pick = QtWidgets.QHBoxLayout()
        self.combo_stl_objects = QtWidgets.QComboBox()
        self.combo_stl_objects.setToolTip(
            "Select base body, part, or STL mesh from document"
        )
        self.combo_stl_objects.currentIndexChanged.connect(self.stl_combo_changed.emit)
        layout_stl_pick.addWidget(self.combo_stl_objects, 1)

        self.btn_pick_stl = QtWidgets.QPushButton("Pick Body / STL in 3D View")
        self.btn_pick_stl.setCheckable(True)
        self.btn_pick_stl.clicked[bool].connect(self.pick_stl_toggled.emit)
        layout_stl_pick.addWidget(self.btn_pick_stl)
        layout.addLayout(layout_stl_pick)

        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout.addWidget(sep)

        # Stage 2: Select Back Face on Body / Converted Mesh
        lbl_s2 = QtWidgets.QLabel("Stage 2: Select Back Mounting Surface")
        lbl_s2.setStyleSheet("font-weight: bold; color: #27ae60;")
        layout.addWidget(lbl_s2)

        self.label_face_info = QtWidgets.QLabel("Back Face: None selected")
        self.label_face_info.setStyleSheet("font-weight: bold; color: #2c3e50;")
        layout.addWidget(self.label_face_info)

        self.btn_pick_face = QtWidgets.QPushButton("Pick Back Face in 3D View")
        self.btn_pick_face.setCheckable(True)
        self.btn_pick_face.clicked[bool].connect(self.pick_face_toggled.emit)
        layout.addWidget(self.btn_pick_face)

        self.check_flip_normal = QtWidgets.QCheckBox("Flip Plane Normal Direction")
        self.check_flip_normal.toggled.connect(lambda _: self.parameter_changed.emit())
        layout.addWidget(self.check_flip_normal)

    def populate_stl_combobox(self, doc: Any, feature: Any) -> None:
        self.combo_stl_objects.clear()
        self.combo_stl_objects.addItem("-- Select Base Body / STL Object --", "")
        if not doc:
            return
        selected_idx = 0
        current_base = getattr(feature, "BaseObject", None)
        current_base_name = current_base.Name if current_base else ""
        for obj in doc.Objects:
            if obj == feature or (feature and obj.Name == feature.Name):
                continue
            if hasattr(obj, "Mesh") or (
                hasattr(obj, "Shape") and not obj.Shape.isNull()
            ):
                item_label = f"{obj.Label} ({obj.TypeId})"
                self.combo_stl_objects.addItem(item_label, obj.Name)
                if current_base_name and obj.Name == current_base_name:
                    selected_idx = self.combo_stl_objects.count() - 1
        if selected_idx > 0:
            self.combo_stl_objects.setCurrentIndex(selected_idx)
