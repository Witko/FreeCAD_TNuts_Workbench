"""QGroupBox widget for Skådis alignment guide and hardware configuration."""

from __future__ import annotations

from freecad.tnuts_workbench.gui.qt_compat import QtCore, QtWidgets


class GuideWidget(QtWidgets.QGroupBox):
    """Alignment guide orientation, attachment style, hardware version, and custom STL controls."""

    hardware_version_changed = QtCore.Signal(int)
    att_style_changed = QtCore.Signal(int)
    guide_type_changed = QtCore.Signal(int)
    browse_stl_clicked = QtCore.Signal()
    parameter_changed = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("2. Skådis Alignment Guide & Hardware", parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)

        layout_hw = QtWidgets.QHBoxLayout()
        layout_hw.addWidget(QtWidgets.QLabel("Hardware Version:"))
        self.combo_hardware = QtWidgets.QComboBox()
        self.combo_hardware.addItems(["M2.5", "M2"])
        self.combo_hardware.currentIndexChanged.connect(
            self.hardware_version_changed.emit
        )
        layout_hw.addWidget(self.combo_hardware)
        layout.addLayout(layout_hw)

        layout_att_style = QtWidgets.QHBoxLayout()
        layout_att_style.addWidget(QtWidgets.QLabel("Attachment Style:"))
        self.combo_att_style = QtWidgets.QComboBox()
        self.combo_att_style.addItems(
            [
                "Fuse Guide (Print together)",
                "Cut Recess (Glue-in alignment)",
                "None",
            ]
        )
        self.combo_att_style.currentIndexChanged.connect(self.att_style_changed.emit)
        layout_att_style.addWidget(self.combo_att_style)
        layout.addLayout(layout_att_style)

        layout_guide = QtWidgets.QHBoxLayout()
        layout_guide.addWidget(QtWidgets.QLabel("Guide Orientation:"))
        self.combo_guide_type = QtWidgets.QComboBox()
        self.combo_guide_type.addItems(
            [
                "Vertical (Side)",
                "Horizontal (Side)",
                "Top",
                "Custom STL",
                "None",
            ]
        )
        self.combo_guide_type.currentIndexChanged.connect(self.guide_type_changed.emit)
        layout_guide.addWidget(self.combo_guide_type)
        layout.addLayout(layout_guide)

        layout_sink = QtWidgets.QHBoxLayout()
        self.label_depth = QtWidgets.QLabel("Sink Depth into Surface:")
        layout_sink.addWidget(self.label_depth)
        self.spin_sink_depth = QtWidgets.QDoubleSpinBox()
        self.spin_sink_depth.setKeyboardTracking(False)
        self.spin_sink_depth.setRange(0.0, 50.0)
        self.spin_sink_depth.setSingleStep(0.1)
        self.spin_sink_depth.setSuffix(" mm")
        self.spin_sink_depth.setValue(0.2)
        self.spin_sink_depth.setToolTip(
            "Embeds alignment guide into surface (for fuse) or cuts pocket into surface (for glue-in)"
        )
        self.spin_sink_depth.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_sink.addWidget(self.spin_sink_depth)
        layout.addLayout(layout_sink)

        self.widget_clearance = QtWidgets.QWidget()
        layout_clr = QtWidgets.QHBoxLayout(self.widget_clearance)
        layout_clr.setContentsMargins(0, 0, 0, 0)
        layout_clr.addWidget(QtWidgets.QLabel("Recess Clearance:"))
        self.spin_recess_clearance = QtWidgets.QDoubleSpinBox()
        self.spin_recess_clearance.setKeyboardTracking(False)
        self.spin_recess_clearance.setRange(0.0, 5.0)
        self.spin_recess_clearance.setSingleStep(0.05)
        self.spin_recess_clearance.setSuffix(" mm")
        self.spin_recess_clearance.setValue(0.0)
        self.spin_recess_clearance.setToolTip(
            "Perimeter clearance added to the cut recess pocket for glue-in fit"
        )
        self.spin_recess_clearance.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_clr.addWidget(self.spin_recess_clearance)
        layout.addWidget(self.widget_clearance)
        self.widget_clearance.setVisible(False)

        # Custom STL file layout
        self.widget_custom_stl = QtWidgets.QWidget()
        layout_custom = QtWidgets.QHBoxLayout(self.widget_custom_stl)
        layout_custom.setContentsMargins(0, 0, 0, 0)
        self.edit_stl_path = QtWidgets.QLineEdit()
        self.edit_stl_path.setPlaceholderText("Path to custom .stl file")
        self.edit_stl_path.textChanged.connect(lambda _: self.parameter_changed.emit())
        layout_custom.addWidget(self.edit_stl_path)

        self.btn_browse_stl = QtWidgets.QPushButton("Browse...")
        self.btn_browse_stl.clicked.connect(lambda: self.browse_stl_clicked.emit())
        layout_custom.addWidget(self.btn_browse_stl)
        layout.addWidget(self.widget_custom_stl)
        self.widget_custom_stl.setVisible(False)

        layout_stl_params = QtWidgets.QHBoxLayout()
        layout_stl_params.addWidget(QtWidgets.QLabel("Scale:"))
        self.spin_stl_scale = QtWidgets.QDoubleSpinBox()
        self.spin_stl_scale.setKeyboardTracking(False)
        self.spin_stl_scale.setRange(0.01, 100.0)
        self.spin_stl_scale.setSingleStep(0.1)
        self.spin_stl_scale.setValue(1.0)
        self.spin_stl_scale.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_stl_params.addWidget(self.spin_stl_scale)

        layout_stl_params.addWidget(QtWidgets.QLabel("Rotation:"))
        self.spin_stl_rotation = QtWidgets.QDoubleSpinBox()
        self.spin_stl_rotation.setKeyboardTracking(False)
        self.spin_stl_rotation.setRange(-360.0, 360.0)
        self.spin_stl_rotation.setSingleStep(15.0)
        self.spin_stl_rotation.setSuffix(" °")
        self.spin_stl_rotation.setValue(0.0)
        self.spin_stl_rotation.valueChanged.connect(
            lambda _: self.parameter_changed.emit()
        )
        layout_stl_params.addWidget(self.spin_stl_rotation)
        layout.addLayout(layout_stl_params)
