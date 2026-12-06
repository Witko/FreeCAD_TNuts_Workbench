# FreeCAD T-Nuts & Parametric STL Back Grid Workbench

FreeCAD extension and workbench to perform parametrized modifications to STL files and solid models for mounting accessories onto IKEA SKÅDIS pegboards.

## Features

1. **2-Stage Selection (STL Mesh & Drawn CAD Body Support)**:
   - **Stage 1 (Select Base Body / STL Object)**: Select an imported STL object or an existing drawn body (such as a `PartDesign::Body`, `Part` solid, or pad). When selecting an STL, the workbench automatically converts it into an editable shape solid (`Part.Shape`), auto-hides the original STL for clarity, and displays the feature in the 3D viewport. When selecting a drawn CAD body, it seamlessly works with the CAD geometry.
   - **Stage 2 (Select Back Mounting Surface)**: Select the mounting back surface directly on the visible body or mesh in the 3D viewport. Automatically identifies coplanar facets and computes the local coordinate frame and geometric center.
   - Computes local orthonormal coordinate frame with normal inversion toggle (`FlipNormal`).

2. **Hole Filling & Surface Planarization**:
   - **Interactive Click & Fill**: Click "Pick Hole / Recess in 3D View", click directly on any recess floor, cavity wall, or hole rim in the 3D viewport. Automatically resolves placement and dimensions: extracts closed polygonal boundary wires for hexagonal, rectangular, slot, or irregular recesses to fill them with custom extrusion flush to the back plane, while using exact cylindrical plugs for round holes and CAD edges. Supports filling multiple arbitrary holes, with options to adjust dimensions or remove individual fills.
   - Detects inner boundaries/recesses on the selected back face.
   - Covers and fills through-holes or recesses inward into the solid part (`FillHoles`, `FillDepth`).
   - Trims any features or protrusions extending past the defined back plane (`CutProtrusions`).
   - Flattens/levels the back surface to a clean mounting plane.

3. **IKEA Skådis Pegboard Grid Alignment**:
   - Fixed Skådis hole pattern (20 mm vertical row pitch, 40 mm horizontal column pitch).
   - Alternate row offset (20 mm horizontal stagger on odd rows) matching standard Skådis pegboard spacing.
   - Configure grid dimensions in terms of row count, column count, and distance in grid units (rows and cols).
   - Centering and fine-tuning offset controls. Optional "Custom Grid" mode for custom spacing in mm.

4. **Built-in Skådis Alignment Guides with Sinking Depth & Glue-in Cut Recesses**:
   - **Attachment Style**:
     - `Fuse Guide (Print together)`: Embeds and fuses the alignment guides directly onto the back surface using configurable `SinkDepth` (default 0.2 mm).
     - `Cut Recess (Glue-in alignment)`: Cuts a clean, complete oval pocket/cavity matching the full alignment guide footprint into the back surface using configurable `RecessDepth` (default 0.8 mm) and optional `RecessClearance` (default 0.0 mm) so the alignment guides can be 3D printed separately and glued in flat.
     - `None`: Disables guide attachment to drill mounting holes only.
   - Pre-packaged official Skådis alignment guides:
     - `Vertical (Side)`: Vertical side alignment guide (0.8 mm height with chamfer).
     - `Horizontal (Side)`: Horizontal side alignment guide (0.8 mm height with chamfer).
     - `Top`: Top alignment guide (4.0 mm height with chamfer).
     - `Custom STL`: Option to load any custom attachment STL.

5. **Hardware Selection & Mounting Hole Drilling**:
   - Hardware Version selection: **M2.5** (2.8 mm clearance diameter) and **M2** (2.5 mm clearance diameter).
   - Parametric hole drilling through alignment guides and into/through the part (`DrillHoles`).
   - Configurable depth (`HoleDepth`) or through-hole drilling (`HoleThrough`).
   - **Counterbore Holes (Opposite Side)**: Drills cylindrical counterbores from the opposite (front/inside) surface of the part into the wall (`Counterbore`, `CounterboreDiameter`, `CounterboreDepth`, `CounterboreOtherSide`) so screw heads seat flush inside the object to clamp securely into the T-nut. Defaults: 5.5 mm dia / 2.5 mm depth for M2.5, 4.5 mm dia / 2.0 mm depth for M2.

6. **Interactive Qt Task Panel**:
   - Live interactive 3D preview updating in real-time as parameters change.
   - Accept/Reject lifecycle with state rollback on Cancel.

## Usage in FreeCAD

1. Open or import your STL (`File -> Import`) or solid part in FreeCAD.
2. Switch to the **T-Nuts / STL Back Grid** workbench.
3. Click **Skådis T-Nuts & Parametric Back Grid...** in the toolbar or menu.
4. In the Qt Task Panel:
   - **Stage 1**: Select the STL object (either by clicking "Pick STL in 3D View" or selecting from the dropdown list). The original STL is auto-hidden and the converted mesh is displayed.
   - **Stage 2**: Click "Pick Back Face on Mesh in 3D View" and click on the back mounting surface on the converted mesh in the 3D viewport.
   - Select hardware version (**M2.5** or **M2**).
   - Select alignment guide orientation (**Vertical**, **Horizontal**, or **Top**).
   - Adjust rows, columns, and row/column distance in terms of Skådis grid units with live preview.
   - Click **OK** to apply or **Cancel** to abort.

## Building and Installing the Mod

A build script (`build.py` and convenience wrapper `build.sh`) is provided to package the workbench and optionally install/copy it directly into FreeCAD:

### 1. Build the Mod (package directory and zip)
```bash
python3 build.py
# Or using the bash wrapper:
./build.sh
```
This packages all required files into `dist/FreeCADT_TNuts_Workbench/` and creates distribution archives (`dist/FreeCADT_TNuts_Workbench.zip` and `dist/FreeCADT_TNuts_Workbench-v1.0.0.zip`).

### 2. Build and Copy to FreeCAD
Automatically discovers your FreeCAD `Mod/` directory (e.g., `~/.local/share/FreeCAD/v26-3/Mod`) and installs the mod:
```bash
python3 build.py --copy --clean
# Or with alias:
./build.sh -c
```

### 3. Additional Build Options
- `--symlink` / `-s`: Create a symbolic link in FreeCAD's `Mod/` directory instead of copying (ideal for rapid development).
- `--freecad-mod-dir <path>`: Specify a custom FreeCAD Mod destination path.
- `--all-versions`: Copy into all detected FreeCAD version directories (e.g., `v26-3`, `v1-2`, `v1-1`).
- `--out-dir <path>`: Specify custom build output directory (default: `dist/`).
- `--no-zip`: Skip generating zip archives.

## Running Tests

Execute the test suites using FreeCAD and standard Python:

```bash
# Test the build script
python3 tests/test_build.py

# Run geometry and UI task panel test suites
xvfb-run -a freecad tests/test_stl_back_grid_feature.py
xvfb-run -a freecad tests/test_stl_back_grid_task_panel.py
xvfb-run -a freecad tests/test_freecad_installed_wb.py
```
