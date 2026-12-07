---
sessionId: session-261207-133708-10yp
---

# Requirements

### Overview & Goals
Refactor the FreeCAD T-Nuts / STL Back Grid Workbench from three large root-level modules (`StlBackGridFeature.py` at 1,630 lines, `StlBackGridTaskPanel.py` at 1,374 lines, and `CommandStlBackGrid.py`) into a clean, typed, modular `freecad.tnuts_workbench` namespace package.

Goals:
- Separate pure CAD/mesh geometry logic from FreeCAD `FeaturePython` proxies and Qt Task Panel UI.
- Decompose oversized functions (`detect_recess_or_hole`, `StlBackGridFeature.execute`, `StlBackGridTaskPanel._create_ui`) into focused, testable units.
- Introduce type hints and dataclasses for structured data currently passed as raw dictionaries or JSON strings (e.g., recess specifications, hardware presets).
- Eliminate duplicated helpers (such as `_to_vector` defined in both `StlBackGridFeature.py` and `StlBackGridTaskPanel.py`).

### Scope
#### In Scope
- Clean-break migration to a `freecad/tnuts_workbench/` PEP 420 namespace package with `core/`, `feature/`, and `gui/` subpackages.
- Decomposition of geometry functions, `StlBackGridFeature.execute()`, and `StlBackGridTaskPanel` UI into modular `QGroupBox` widgets.
- Typed dataclasses (`RecessSpec`, `HardwarePreset`, `GridConfig`, `DrillingConfig`).
- Updating `Init.py`, `InitGui.py`, `build.py`, and all test files in `tests/`.
- Removing the legacy root files (`CommandStlBackGrid.py`, `StlBackGridFeature.py`, `StlBackGridTaskPanel.py`).

#### Out of Scope
- Backwards-compatibility root-level re-export shims for old `.FCStd` documents or legacy imports.
- Changing user-facing CAD behavior, geometry algorithms, or FreeCAD property names on `StlBackGridFeature`.
- Adding new workbench features unrelated to modularization.

### Functional Requirements
1. **Workbench Discovery & Loading**: `Init.py` (console/headless) and `InitGui.py` (GUI) must continue to load `TNutsWorkbench` and register `StlBackGrid_Create` seamlessly.
2. **Feature Behavior Preservation**: `StlBackGridFeature` must expose the same `App::Property*` properties and produce identical geometry for leveling, hole filling, Skådis/custom grid placement, alignment guide fusion/recess cutting, and drilling/counterboring.
3. **Task Panel Parity**: `StlBackGridTaskPanel` must preserve all interactive workflows (3D picking for STL/base object, back face, and recess/hole detection; live parameter sync; state backup/rollback on cancel).
4. **Packaging**: `build.py` must package the `freecad/` directory cleanly into `dist/` and FreeCAD `Mod/` without including `tests/` or cache files.

### Non-Functional Requirements
- **Headless Testability**: `freecad.tnuts_workbench.core` and `freecad.tnuts_workbench.models` must have zero dependency on `FreeCADGui` or `PySide*` so they can be imported and tested in headless FreeCAD/Python environments.
- **Namespace Coexistence**: The `freecad/` directory must be a PEP 420 namespace package (no `freecad/__init__.py`) so it does not shadow other FreeCAD workbenches installed in `Mod/`.

# Technical Design

### Current Implementation
- `Init.py` and `InitGui.py` import root modules `StlBackGridFeature` and `CommandStlBackGrid`.
- `StlBackGridFeature.py` (1,630 lines) mixes resource paths, `_to_vector`, `get_base_shape`, `find_face_at_point`, `get_face_coordinate_system`, `cut_protrusions_from_plane`, `fill_holes_on_face`, `detect_recess_or_hole`, `fill_selected_recesses`, `compute_grid_points`, guide loading/cutter creation (`load_alignment_guide`, `create_guide_oval_cutter`, `create_custom_guide_cutter`, `place_guide_on_plane`), `StlBackGridFeature`, `ViewProviderStlBackGrid`, and `makeStlBackGridFeature`.
- `StlBackGridTaskPanel.py` (1,374 lines) duplicates `_to_vector`, defines `BackFaceSelectionObserver`, and implements a monolithic `StlBackGridTaskPanel` with a ~440-line `_create_ui()` method.
- `build.py` lists `CommandStlBackGrid.py`, `StlBackGridFeature.py`, and `StlBackGridTaskPanel.py` explicitly in `DEFAULT_INCLUDES`.

### Key Decisions
1. **PEP 420 Namespace Package (`freecad/tnuts_workbench/`)**: Place all workbench code under `freecad/tnuts_workbench/` without a `freecad/__init__.py`. This follows modern FreeCAD Addon Manager conventions and prevents shadowing other `freecad.*` modules.
2. **Layered Subpackages (`core/`, `feature/`, `gui/`)**: Enforce one-way dependencies (`gui -> feature -> core -> models`, and `gui -> core`). Pure geometry and dataclasses never import `FreeCADGui` or Qt.
3. **Clean-Break Refactor**: Remove `CommandStlBackGrid.py`, `StlBackGridFeature.py`, and `StlBackGridTaskPanel.py` directly and update `Init.py`, `InitGui.py`, `build.py`, and `tests/` rather than maintaining shims.
4. **Modular `QGroupBox` UI Widgets**: Extract each logical section of `StlBackGridTaskPanel` into its own `QGroupBox` subclass emitting Qt signals (or callbacks) to the coordinator `StlBackGridTaskPanel`, which owns state backup/restore and feature property synchronization.

### Proposed Changes
- **Models & Shared Utilities**: Consolidate `_to_vector` and resource paths (`ICON_PATH`, `GUIDES_DIR`) in `core/utils.py`. Define typed dataclasses in `models.py` for recess specifications (replacing untyped dicts in `FilledHolesList`) and hardware presets (`M2`, `M2.5`).
- **Core Geometry Decomposition**:
  - `core/shape_utils.py`: `get_base_shape`, `find_face_at_point`, `get_face_coordinate_system`.
  - `core/surface_ops.py`: `cut_protrusions_from_plane`, `fill_holes_on_face`.
  - `core/recess.py`: Decompose `detect_recess_or_hole` into focused helpers (`_detect_brep_circular_edge`, `_detect_brep_cylinder_face`, `_detect_mesh_cavity`) alongside `_edge_key`, `_extract_boundary_wire_points`, and `fill_selected_recesses`.
  - `core/grid.py`: `compute_grid_points` accepting `GridConfig` or explicit parameters.
  - `core/guides.py`: `load_guide_file`, `load_stl_as_shape`, `load_alignment_guide`, `create_guide_oval_cutter`, `create_custom_guide_cutter`, `place_guide_on_plane`, `place_shape_on_plane`.
- **Feature Proxy Decomposition**: Move `StlBackGridFeature`, `ViewProviderStlBackGrid`, and `makeStlBackGridFeature` to `feature/back_grid.py`. Split `StlBackGridFeature.execute()` into `_resolve_back_face`, `_apply_surface_processing`, `_apply_guides`, and `_apply_drilling`.
- **GUI Decomposition**: Move `BackFaceSelectionObserver` to `gui/selection.py`, `CommandStlBackGrid` to `gui/command.py`, and split `StlBackGridTaskPanel._create_ui()` into 5 `QGroupBox` widgets under `gui/widgets/`.

### Data Models / Contracts
```python
@dataclass
class RecessSpec:
    center: tuple[float, float, float]
    diameter: float
    radius: float
    depth: float
    shape_type: str = "cylinder"
    through: bool = False
    wire_points: list[tuple[float, float, float]] | None = None
    extrude_vector: tuple[float, float, float] | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "RecessSpec": ...
    def to_dict(self) -> dict: ...

@dataclass(frozen=True)
class HardwarePreset:
    name: str
    hole_diameter: float
    counterbore_diameter: float
    counterbore_depth: float
```
- `HARDWARE_PRESETS: dict[str, HardwarePreset]` replaces hardcoded M2/M2.5 magic numbers in `StlBackGridTaskPanel._on_hardware_version_changed`.

### File Structure
```text
FreeCAD_TNuts_Workbench/
├── Init.py
├── InitGui.py
├── build.py
├── package.xml
├── freecad/                          # PEP 420 namespace (no __init__.py)
│   └── tnuts_workbench/
│       ├── __init__.py
│       ├── models.py
│       ├── core/
│       │   ├── __init__.py
│       │   ├── utils.py
│       │   ├── shape_utils.py
│       │   ├── surface_ops.py
│       │   ├── recess.py
│       │   ├── grid.py
│       │   └── guides.py
│       ├── feature/
│       │   ├── __init__.py
│       │   └── back_grid.py
│       └── gui/
│           ├── __init__.py
│           ├── command.py
│           ├── selection.py
│           ├── task_panel.py
│           └── widgets/
│               ├── __init__.py
│               ├── base_face_widget.py
│               ├── surface_ops_widget.py
│               ├── guide_widget.py
│               ├── grid_widget.py
│               └── drilling_widget.py
├── resources/
└── tests/
```
Removed root files: `CommandStlBackGrid.py`, `StlBackGridFeature.py`, `StlBackGridTaskPanel.py`.

### Architecture Diagram
```mermaid
graph LR
  Init[Init.py / InitGui.py] --> Cmd[gui.command]
  Cmd --> Feat[feature.back_grid]
  Cmd --> Panel[gui.task_panel]
  Panel --> Widgets[gui.widgets.*]
  Panel --> Sel[gui.selection]
  Panel --> Feat
  Panel --> Core[core.*]
  Feat --> Core
  Core --> Models[models.py]
```

### Risks
- **Relative Resource Paths**: `ICON_PATH` and `GUIDES_DIR` currently use `os.path.dirname(__file__)` from the project root. Moving `utils.py` deeper into `freecad/tnuts_workbench/core/` requires resolving `resources/` relative to the workbench root (3 levels up) so icons and STEP/STL alignment guides still load.
- **Test Attribute Coupling**: `tests/test_stl_back_grid_task_panel.py` accesses widget attributes directly on `panel` (e.g., `panel.spin_rows`, `panel.check_fill_holes`, `panel.label_face_info`). Either expose compatibility properties on `StlBackGridTaskPanel` delegating to the section widgets or update the test assertions cleanly alongside the widget split.

# Testing

### Validation Approach
Validate both packaging (`build.py` CLI and unit tests) and FreeCAD runtime behavior (headless feature/geometry tests and GUI task panel/workflow tests) after updating imports to `freecad.tnuts_workbench.*`.

### Key Scenarios
1. **Build & Packaging**: `python3 build.py` packages `freecad/tnuts_workbench/` into `dist/` and creates valid zip archives excluding `tests/` and `__pycache__/`.
2. **Headless Core & Feature Execution**: Coordinate system computation, protrusion cutting, hole filling, recess detection (`RecessSpec`), Skådis/custom grid generation, guide/recess cutting, and drilling/counterboring produce expected valid `Part.Shape` solids.
3. **Task Panel & Command Workflow**: `CommandStlBackGrid` creates `StlBackGridFeature`, `StlBackGridTaskPanel` initializes all 5 `QGroupBox` widgets, live-syncs parameter changes, handles 3D selection callbacks, and supports `accept()` / `reject()` rollback.
4. **Workbench Discovery**: `Init.py` and `InitGui.py` load `TNutsWorkbench` without import errors in FreeCAD.

### Test Changes
- Update `tests/test_build.py` to assert the presence of `freecad/tnuts_workbench/` modules in packaged output instead of the removed root `.py` files.
- Update imports in `tests/test_stl_back_grid_feature.py`, `tests/test_stl_back_grid_task_panel.py`, and `tests/test_full_workflow.py` to reference `freecad.tnuts_workbench.*`.
- Update `tests/test_stl_back_grid_task_panel.py` widget references if moved into `QGroupBox` sub-widgets (or verify delegated properties on `StlBackGridTaskPanel`).
- Add unit tests covering `RecessSpec.from_dict`/`to_dict` and `HARDWARE_PRESETS`.

# Delivery Steps

### ✓ Step 1: Create core geometry package and typed models
The `freecad/tnuts_workbench/core/` package provides typed dataclasses, shared vector/resource helpers, and decomposed geometry modules independent of FreeCAD GUI.

- Create `freecad/tnuts_workbench/__init__.py` and `freecad/tnuts_workbench/core/__init__.py` (leaving `freecad/` as a PEP 420 namespace directory with no `__init__.py`).
- Add `freecad/tnuts_workbench/models.py` with `RecessSpec`, `HardwarePreset` (M2 / M2.5), `GridConfig`, `DrillingConfig`, and JSON serialization helpers.
- Add `freecad/tnuts_workbench/core/utils.py` with a single `to_vector`, `ICON_PATH`, and `GUIDES_DIR` constants.
- Split geometry logic from `StlBackGridFeature.py` into `core/shape_utils.py`, `core/surface_ops.py`, `core/recess.py` (decomposing `detect_recess_or_hole` into B-Rep edge, B-Rep cylinder, and tessellated boundary helpers), `core/grid.py`, and `core/guides.py`.

### ✓ Step 2: Extract FreeCAD feature proxy and decomposed execution pipeline
The FreeCAD `Part::FeaturePython` proxy and ViewProvider live in `freecad/tnuts_workbench/feature/` with a decomposed `execute()` pipeline.

- Create `freecad/tnuts_workbench/feature/back_grid.py` containing `StlBackGridFeature`, `ViewProviderStlBackGrid`, and `makeStlBackGridFeature`.
- Decompose `StlBackGridFeature.execute()` into focused methods (`_resolve_back_face`, `_apply_surface_processing`, `_apply_guides`, `_apply_drilling`).
- Wire `execute()` to call `freecad.tnuts_workbench.core` modules and `RecessSpec.from_dict` for `FilledHolesList`.

### ✓ Step 3: Modularize task panel UI, selection observer, and command into gui package
The task panel, selection observer, and FreeCAD command live in `freecad/tnuts_workbench/gui/` with each UI section encapsulated in its own `QGroupBox` widget.

- Create `freecad/tnuts_workbench/gui/selection.py` for `BackFaceSelectionObserver` and 3D selection resolution helpers.
- Create `freecad/tnuts_workbench/gui/widgets/` with `base_face_widget.py`, `surface_ops_widget.py`, `guide_widget.py`, `grid_widget.py`, and `drilling_widget.py` as modular `QGroupBox` subclasses.
- Create `freecad/tnuts_workbench/gui/task_panel.py` (`StlBackGridTaskPanel`) composing the section widgets, managing state backup/restore, and syncing with `StlBackGridFeature`.
- Create `freecad/tnuts_workbench/gui/command.py` (`CommandStlBackGrid`, `registerCommand`).

### ✓ Step 4: Update entry points and build packaging, remove legacy root files
Workbench entry points and packaging use the `freecad.tnuts_workbench` package and legacy root modules are removed.

- Update `Init.py` to import `freecad.tnuts_workbench.feature.back_grid`.
- Update `InitGui.py` to import `freecad.tnuts_workbench.gui.command` and `ICON_PATH` from `core.utils`.
- Update `build.py` `DEFAULT_INCLUDES` to include `"freecad"` instead of the three legacy root `.py` files.
- Remove `CommandStlBackGrid.py`, `StlBackGridFeature.py`, and `StlBackGridTaskPanel.py` from the repository root.

### ✓ Step 5: Update and run test suite for new package structure
All unit and integration tests pass against the new `freecad.tnuts_workbench` package layout and `build.py` packaging checks.

- Update imports in `tests/test_stl_back_grid_feature.py`, `tests/test_stl_back_grid_task_panel.py`, and `tests/test_full_workflow.py` to target `freecad.tnuts_workbench.*`.
- Update `tests/test_build.py` (`test_03_copy_mod_files`, `test_06_build_mod_and_cli`) to assert the `freecad/tnuts_workbench/` tree instead of legacy root files.
- Add unit tests for `RecessSpec`, `HardwarePreset`, and the decomposed `QGroupBox` widgets if needed.
- Run the test suite (`tests/test_build.py` and FreeCAD headless/GUI tests) to verify all checks pass.