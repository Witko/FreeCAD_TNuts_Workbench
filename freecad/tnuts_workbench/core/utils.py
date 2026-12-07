"""Shared resource paths and vector conversion utilities."""

from __future__ import annotations

import os
from typing import Any

import FreeCAD

_WORKBENCH_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

ICON_PATH = os.path.join(_WORKBENCH_ROOT, "resources", "icons", "StlBackGrid.svg")
GUIDES_DIR = os.path.join(_WORKBENCH_ROOT, "resources", "alignment_guides")


def to_vector(p: Any) -> FreeCAD.Vector | None:
    """Converts a sequence or FreeCAD.Vector to a FreeCAD.Vector, or None if invalid."""
    if p is None:
        return None
    if isinstance(p, FreeCAD.Vector):
        return p
    try:
        return FreeCAD.Vector(float(p[0]), float(p[1]), float(p[2]))
    except Exception:
        return None
