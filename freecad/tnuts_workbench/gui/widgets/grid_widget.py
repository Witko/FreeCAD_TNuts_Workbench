"""QGroupBox widget for 2D Skådis / custom pegboard grid configuration."""

from __future__ import annotations

from freecad.tnuts_workbench.gui.qt_compat import QtCore, QtWidgets


class GridWidget(QtWidgets.QGroupBox):
    """2D grid mode, counts, spacing, stagger, and offset controls."""

    grid_mode_changed = QtCore.Signal(int)
    parameter_changed = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("3. Skådis Pegboard Grid Configuration", parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)

        layout_grid_mode = QtWidgets.QHBoxLayout()
        layout_grid_mode.addWidget(QtWidgets.QLabel("Grid Mode:"))
        self.combo_grid_mode = QtWidgets.QComboBox()
        self.combo_grid_mode.addItems(["Skådis Pegboard Grid", "Custom Grid"])
        self.combo_grid_mode.currentIndexChanged.connect(self.grid_mode_changed.emit)
        layout_grid_mode.addWidget(self.combo_grid_mode)
        layout.addLayout(layout_grid_mode)

        layout_counts = QtWidgets.QHBoxLayout()
        layout_counts.addWidget(QtWidgets.QLabel("Rows Amount (Y):"))
        self.spin_rows = QtWidgets.QSpinBox()
        self.spin_rows.setKeyboardTracking(False)
        self.spin_rows.setRange(1, 100)
        self.spin_rows.setValue(2)
        self.spin_rows.valueChanged.connect(lambda _: self.parameter_changed.emit())
        layout_counts.addWidget(self.spin_rows)

        layout_counts.addWidget(QtWidgets.QLabel("Columns Amount (X):"))
        self.spin_cols = QtWidgets.QSpinBox()
        self.spin_cols.setKeyboardTracking(False)
        self.spin_cols.setRange(1, 100)
        self.spin_cols.setValue(1)
        self.spin_cols.valueChanged.connect(lambda _: self.parameter_changed.emit())
        layout_counts.addWidget(self.spin_cols)
        layout.addLayout(layout_counts)

        # Skadis spacing inputs
        self.widget_skadis_spacing = QtWidgets.QWidget()
        layout_skadis_sp = QtWidgets.QHBoxLayout(self.widget_skadis_spacing)
        layout_skadis_sp.setContentsMargins(0, 0, 0, 0)
        layout_skadis_sp.addWidget(QtWidgets.QLabel("Row Distance:"))
        self.spin_skadis_row_dist = QtWidgets.QSpinBox()
        self.spin_skadis_row_dist.setKeyboardTracking(False)
        self.spin_skadis_row_dist.setRange(1, 100)
        self.spin_skadis_row_dist.setValue(1)
        self.spin_skadis_row_dist.setSuffix(" rows (x20mm)")
        self.spin_skadis_row_dist.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_skadis_sp.addWidget(self.spin_skadis_row_dist)

        layout_skadis_sp.addWidget(QtWidgets.QLabel("Col Distance:"))
        self.spin_skadis_col_dist = QtWidgets.QSpinBox()
        self.spin_skadis_col_dist.setKeyboardTracking(False)
        self.spin_skadis_col_dist.setRange(1, 100)
        self.spin_skadis_col_dist.setValue(1)
        self.spin_skadis_col_dist.setSuffix(" cols (x40mm)")
        self.spin_skadis_col_dist.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_skadis_sp.addWidget(self.spin_skadis_col_dist)
        layout.addWidget(self.widget_skadis_spacing)

        self.check_stagger = QtWidgets.QCheckBox(
            "Stagger alternate rows (Skådis 20mm offset)"
        )
        self.check_stagger.setChecked(True)
        self.check_stagger.toggled.connect(lambda _: self.parameter_changed.emit())
        layout.addWidget(self.check_stagger)

        # Custom spacing inputs
        self.widget_custom_spacing = QtWidgets.QWidget()
        layout_custom_sp = QtWidgets.QHBoxLayout(self.widget_custom_spacing)
        layout_custom_sp.setContentsMargins(0, 0, 0, 0)
        layout_custom_sp.addWidget(QtWidgets.QLabel("Row Spacing (Y):"))
        self.spin_row_spacing = QtWidgets.QDoubleSpinBox()
        self.spin_row_spacing.setKeyboardTracking(False)
        self.spin_row_spacing.setRange(0.1, 10000.0)
        self.spin_row_spacing.setSingleStep(1.0)
        self.spin_row_spacing.setSuffix(" mm")
        self.spin_row_spacing.setValue(20.0)
        self.spin_row_spacing.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_custom_sp.addWidget(self.spin_row_spacing)

        layout_custom_sp.addWidget(QtWidgets.QLabel("Col Spacing (X):"))
        self.spin_col_spacing = QtWidgets.QDoubleSpinBox()
        self.spin_col_spacing.setKeyboardTracking(False)
        self.spin_col_spacing.setRange(0.1, 10000.0)
        self.spin_col_spacing.setSingleStep(1.0)
        self.spin_col_spacing.setSuffix(" mm")
        self.spin_col_spacing.setValue(20.0)
        self.spin_col_spacing.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_custom_sp.addWidget(self.spin_col_spacing)
        layout.addWidget(self.widget_custom_spacing)
        self.widget_custom_spacing.setVisible(False)

        # Offsets
        layout_offsets = QtWidgets.QHBoxLayout()
        layout_offsets.addWidget(QtWidgets.QLabel("Offset X:"))
        self.spin_offset_x = QtWidgets.QDoubleSpinBox()
        self.spin_offset_x.setKeyboardTracking(False)
        self.spin_offset_x.setRange(-10000.0, 10000.0)
        self.spin_offset_x.setSingleStep(1.0)
        self.spin_offset_x.setSuffix(" mm")
        self.spin_offset_x.setValue(0.0)
        self.spin_offset_x.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_offsets.addWidget(self.spin_offset_x)

        layout_offsets.addWidget(QtWidgets.QLabel("Offset Y:"))
        self.spin_offset_y = QtWidgets.QDoubleSpinBox()
        self.spin_offset_y.setKeyboardTracking(False)
        self.spin_offset_y.setRange(-10000.0, 10000.0)
        self.spin_offset_y.setSingleStep(1.0)
        self.spin_offset_y.setSuffix(" mm")
        self.spin_offset_y.setValue(0.0)
        self.spin_offset_y.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_offsets.addWidget(self.spin_offset_y)
        layout.addLayout(layout_offsets)

        self.check_center_grid = QtWidgets.QCheckBox("Center Grid on Back Face")
        self.check_center_grid.setChecked(True)
        self.check_center_grid.toggled.connect(lambda _: self.parameter_changed.emit())
        layout.addWidget(self.check_center_grid)
