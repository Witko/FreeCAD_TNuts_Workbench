"""QGroupBox widget for surface processing (hole filling and protrusion leveling)."""

from __future__ import annotations

from freecad.tnuts_workbench.gui.qt_compat import QtCore, QtWidgets


class SurfaceOpsWidget(QtWidgets.QGroupBox):
    """Surface processing and interactive hole/recess filling controls."""

    parameter_changed = QtCore.Signal()
    pick_recess_toggled = QtCore.Signal(bool)
    fill_recess_clicked = QtCore.Signal()
    remove_fill_clicked = QtCore.Signal()
    clear_fills_clicked = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("Surface Processing & Hole Filling", parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)

        self.check_fill_holes = QtWidgets.QCheckBox(
            "Fill holes / recesses on back surface"
        )
        self.check_fill_holes.toggled.connect(lambda _: self.parameter_changed.emit())
        layout.addWidget(self.check_fill_holes)

        layout_fill_depth = QtWidgets.QHBoxLayout()
        layout_fill_depth.addWidget(QtWidgets.QLabel("Fill Depth (0 = auto):"))
        self.spin_fill_depth = QtWidgets.QDoubleSpinBox()
        self.spin_fill_depth.setKeyboardTracking(False)
        self.spin_fill_depth.setRange(0.0, 10000.0)
        self.spin_fill_depth.setSingleStep(1.0)
        self.spin_fill_depth.setSuffix(" mm")
        self.spin_fill_depth.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_fill_depth.addWidget(self.spin_fill_depth)
        layout.addLayout(layout_fill_depth)

        self.check_cut_protrusions = QtWidgets.QCheckBox(
            "Cut protrusions / level surface to plane"
        )
        self.check_cut_protrusions.toggled.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout.addWidget(self.check_cut_protrusions)

        line_fill = QtWidgets.QFrame()
        line_fill.setFrameShape(QtWidgets.QFrame.HLine)
        line_fill.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout.addWidget(line_fill)

        lbl_fill_sub = QtWidgets.QLabel(
            "Interactive Hole & Recess Filling (Click & Fill):"
        )
        lbl_fill_sub.setStyleSheet("font-weight: bold; color: #34495e;")
        layout.addWidget(lbl_fill_sub)

        self.btn_pick_recess = QtWidgets.QPushButton("Pick Hole / Recess in 3D View")
        self.btn_pick_recess.setCheckable(True)
        self.btn_pick_recess.clicked[bool].connect(self.pick_recess_toggled.emit)
        layout.addWidget(self.btn_pick_recess)

        self.label_recess_info = QtWidgets.QLabel(
            "Click a hole or recess in the 3D view"
        )
        self.label_recess_info.setStyleSheet("color: #7f8c8d; font-style: italic;")
        layout.addWidget(self.label_recess_info)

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
        layout.addLayout(layout_recess_params)

        self.btn_fill_recess = QtWidgets.QPushButton("Fill Recess / Hole")
        self.btn_fill_recess.setStyleSheet("font-weight: bold;")
        self.btn_fill_recess.clicked.connect(lambda: self.fill_recess_clicked.emit())
        layout.addWidget(self.btn_fill_recess)

        self.list_filled_recesses = QtWidgets.QListWidget()
        self.list_filled_recesses.setMaximumHeight(80)
        layout.addWidget(self.list_filled_recesses)

        layout_fill_btns = QtWidgets.QHBoxLayout()
        self.btn_remove_fill = QtWidgets.QPushButton("Remove Selected")
        self.btn_remove_fill.clicked.connect(lambda: self.remove_fill_clicked.emit())
        layout_fill_btns.addWidget(self.btn_remove_fill)

        self.btn_clear_fills = QtWidgets.QPushButton("Clear All Fills")
        self.btn_clear_fills.clicked.connect(lambda: self.clear_fills_clicked.emit())
        layout_fill_btns.addWidget(self.btn_clear_fills)
        layout.addLayout(layout_fill_btns)
