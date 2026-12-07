"""QGroupBox widget for mounting hole and counterbore drilling."""

from __future__ import annotations

from freecad.tnuts_workbench.gui.qt_compat import QtCore, QtWidgets


class DrillingWidget(QtWidgets.QGroupBox):
    """Mounting hole drilling and counterbore controls."""

    counterbore_toggled = QtCore.Signal(bool)
    parameter_changed = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("4. Mounting Hole Drilling", parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)

        self.check_drill_holes = QtWidgets.QCheckBox("Drill holes at grid positions")
        self.check_drill_holes.setChecked(True)
        self.check_drill_holes.toggled.connect(lambda _: self.parameter_changed.emit())
        layout.addWidget(self.check_drill_holes)

        layout_hole_dims = QtWidgets.QHBoxLayout()
        layout_hole_dims.addWidget(QtWidgets.QLabel("Diameter:"))
        self.spin_hole_dia = QtWidgets.QDoubleSpinBox()
        self.spin_hole_dia.setKeyboardTracking(False)
        self.spin_hole_dia.setRange(0.1, 1000.0)
        self.spin_hole_dia.setSingleStep(0.1)
        self.spin_hole_dia.setSuffix(" mm")
        self.spin_hole_dia.setValue(2.8)
        self.spin_hole_dia.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_hole_dims.addWidget(self.spin_hole_dia)

        layout_hole_dims.addWidget(QtWidgets.QLabel("Depth:"))
        self.spin_hole_depth = QtWidgets.QDoubleSpinBox()
        self.spin_hole_depth.setKeyboardTracking(False)
        self.spin_hole_depth.setRange(0.1, 10000.0)
        self.spin_hole_depth.setSingleStep(1.0)
        self.spin_hole_depth.setSuffix(" mm")
        self.spin_hole_depth.setValue(10.0)
        self.spin_hole_depth.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_hole_dims.addWidget(self.spin_hole_depth)
        layout.addLayout(layout_hole_dims)

        self.check_hole_through = QtWidgets.QCheckBox("Drill through entire part")
        self.check_hole_through.toggled.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout.addWidget(self.check_hole_through)

        self.check_counterbore = QtWidgets.QCheckBox(
            "Add Counterbore to Holes (opposite side)"
        )
        self.check_counterbore.setChecked(False)
        self.check_counterbore.toggled.connect(self.counterbore_toggled.emit)
        layout.addWidget(self.check_counterbore)

        self.widget_counterbore = QtWidgets.QWidget()
        layout_cb_dims = QtWidgets.QHBoxLayout(self.widget_counterbore)
        layout_cb_dims.setContentsMargins(0, 0, 0, 0)
        layout_cb_dims.addWidget(QtWidgets.QLabel("CB Dia:"))
        self.spin_cb_dia = QtWidgets.QDoubleSpinBox()
        self.spin_cb_dia.setKeyboardTracking(False)
        self.spin_cb_dia.setRange(0.1, 1000.0)
        self.spin_cb_dia.setSingleStep(0.1)
        self.spin_cb_dia.setSuffix(" mm")
        self.spin_cb_dia.setValue(5.5)
        self.spin_cb_dia.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_cb_dims.addWidget(self.spin_cb_dia)

        layout_cb_dims.addWidget(QtWidgets.QLabel("CB Depth:"))
        self.spin_cb_depth = QtWidgets.QDoubleSpinBox()
        self.spin_cb_depth.setKeyboardTracking(False)
        self.spin_cb_depth.setRange(0.1, 1000.0)
        self.spin_cb_depth.setSingleStep(0.1)
        self.spin_cb_depth.setSuffix(" mm")
        self.spin_cb_depth.setValue(2.5)
        self.spin_cb_depth.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_cb_dims.addWidget(self.spin_cb_depth)

        self.check_cb_other_side = QtWidgets.QCheckBox("Opposite Side")
        self.check_cb_other_side.setChecked(True)
        self.check_cb_other_side.setToolTip(
            "Drill counterbore into the opposite (front/inside) surface of the part"
        )
        self.check_cb_other_side.toggled.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_cb_dims.addWidget(self.check_cb_other_side)
        layout.addWidget(self.widget_counterbore)
        self.widget_counterbore.setVisible(False)
