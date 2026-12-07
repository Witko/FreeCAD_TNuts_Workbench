"""Pure geometry and mesh processing subpackage (no FreeCADGui / Qt dependency)."""

from freecad.tnuts_workbench.core.grid import (
    compute_grid_points,
    compute_grid_points_from_config,
)
from freecad.tnuts_workbench.core.guides import (
    create_custom_guide_cutter,
    create_guide_oval_cutter,
    load_alignment_guide,
    load_guide_file,
    load_stl_as_shape,
    place_guide_on_plane,
    place_shape_on_plane,
)
from freecad.tnuts_workbench.core.recess import (
    detect_recess_or_hole,
    fill_selected_recesses,
    get_ordered_wire_points,
)
from freecad.tnuts_workbench.core.shape_utils import (
    find_face_at_point,
    get_base_shape,
    get_face_coordinate_system,
)
from freecad.tnuts_workbench.core.surface_ops import (
    cut_protrusions_from_plane,
    fill_holes_on_face,
)
from freecad.tnuts_workbench.core.utils import GUIDES_DIR, ICON_PATH, to_vector

__all__ = [
    "GUIDES_DIR",
    "ICON_PATH",
    "compute_grid_points",
    "compute_grid_points_from_config",
    "create_custom_guide_cutter",
    "create_guide_oval_cutter",
    "cut_protrusions_from_plane",
    "detect_recess_or_hole",
    "fill_holes_on_face",
    "fill_selected_recesses",
    "find_face_at_point",
    "get_base_shape",
    "get_face_coordinate_system",
    "get_ordered_wire_points",
    "load_alignment_guide",
    "load_guide_file",
    "load_stl_as_shape",
    "place_guide_on_plane",
    "place_shape_on_plane",
    "to_vector",
]
