"""2D grid coordinate generation on a target plane."""

from __future__ import annotations

import FreeCAD

from freecad.tnuts_workbench.models import GridConfig


def compute_grid_points(
    center: FreeCAD.Vector,
    u_axis: FreeCAD.Vector,
    v_axis: FreeCAD.Vector,
    rows: int,
    cols: int,
    row_spacing: float = 20.0,
    col_spacing: float = 40.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    center_grid: bool = True,
    grid_type: str | None = None,
    skadis_row_dist: int = 1,
    skadis_col_dist: int = 1,
    stagger: bool = True,
) -> list[FreeCAD.Vector]:
    """
    Generates 2D grid coordinates on the plane specified by center, u_axis, and v_axis.
    """
    rows = max(1, int(rows))
    cols = max(1, int(cols))

    local_pts: list[tuple[float, float]] = []
    if grid_type == "Skadis":
        row_dist = max(1, int(skadis_row_dist))
        col_dist = max(1, int(skadis_col_dist))
        for r in range(rows):
            y = r * row_dist * 20.0
            shift_x = 20.0 if (stagger and ((r * row_dist) % 2 != 0)) else 0.0
            for c in range(cols):
                x = c * col_dist * 40.0 + shift_x
                local_pts.append((x, y))
    else:
        for r in range(rows):
            for c in range(cols):
                local_pts.append((c * float(col_spacing), r * float(row_spacing)))

    if center_grid and local_pts:
        min_x = min(p[0] for p in local_pts)
        max_x = max(p[0] for p in local_pts)
        min_y = min(p[1] for p in local_pts)
        max_y = max(p[1] for p in local_pts)
        mid_x = (min_x + max_x) / 2.0
        mid_y = (min_y + max_y) / 2.0
    else:
        mid_x = 0.0
        mid_y = 0.0

    points: list[FreeCAD.Vector] = []
    for lx, ly in local_pts:
        xi = lx - mid_x + float(offset_x)
        yj = ly - mid_y + float(offset_y)
        pt = center + u_axis * xi + v_axis * yj
        points.append(pt)
    return points


def compute_grid_points_from_config(
    center: FreeCAD.Vector,
    u_axis: FreeCAD.Vector,
    v_axis: FreeCAD.Vector,
    config: GridConfig,
) -> list[FreeCAD.Vector]:
    """Generates 2D grid points from a GridConfig dataclass."""
    return compute_grid_points(
        center=center,
        u_axis=u_axis,
        v_axis=v_axis,
        rows=config.rows,
        cols=config.cols,
        row_spacing=config.row_spacing,
        col_spacing=config.col_spacing,
        offset_x=config.offset_x,
        offset_y=config.offset_y,
        center_grid=config.center_grid,
        grid_type=config.grid_type,
        skadis_row_dist=config.skadis_row_dist,
        skadis_col_dist=config.skadis_col_dist,
        stagger=config.stagger,
    )
