"""Typed data models and configuration presets for the T-Nuts Workbench."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any


@dataclass
class RecessSpec:
    """Specification for an interactively detected or user-defined hole/recess."""

    center: tuple[float, float, float]
    diameter: float
    radius: float
    depth: float
    shape_type: str = "cylinder"
    through: bool = False
    wire_points: list[tuple[float, float, float]] | None = None
    extrude_vector: tuple[float, float, float] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RecessSpec:
        raw_center = data.get("center", (0.0, 0.0, 0.0))
        center = (float(raw_center[0]), float(raw_center[1]), float(raw_center[2]))
        diameter = float(data.get("diameter", 6.0))
        radius = float(data.get("radius", diameter / 2.0))
        depth = float(data.get("depth", 5.0))
        shape_type = str(data.get("shape_type", "cylinder"))
        through = bool(data.get("through", False))

        raw_wire = data.get("wire_points")
        wire_points: list[tuple[float, float, float]] | None = None
        if raw_wire is not None:
            wire_points = [
                (float(pt[0]), float(pt[1]), float(pt[2])) for pt in raw_wire
            ]

        raw_ext = data.get("extrude_vector")
        extrude_vector: tuple[float, float, float] | None = None
        if raw_ext is not None and len(raw_ext) == 3:
            extrude_vector = (float(raw_ext[0]), float(raw_ext[1]), float(raw_ext[2]))

        return cls(
            center=center,
            diameter=diameter,
            radius=radius,
            depth=depth,
            shape_type=shape_type,
            through=through,
            wire_points=wire_points,
            extrude_vector=extrude_vector,
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "center": [float(self.center[0]), float(self.center[1]), float(self.center[2])],
            "diameter": float(self.diameter),
            "radius": float(self.radius),
            "depth": float(self.depth),
            "shape_type": self.shape_type,
        }
        if self.through:
            result["through"] = True
        if self.wire_points is not None:
            result["wire_points"] = [
                [float(p[0]), float(p[1]), float(p[2])] for p in self.wire_points
            ]
        if self.extrude_vector is not None:
            result["extrude_vector"] = [
                float(self.extrude_vector[0]),
                float(self.extrude_vector[1]),
                float(self.extrude_vector[2]),
            ]
        return result


@dataclass(frozen=True)
class HardwarePreset:
    """Standard Skådis T-Nut fastener clearance and counterbore dimensions."""

    name: str
    hole_diameter: float
    counterbore_diameter: float
    counterbore_depth: float


HARDWARE_PRESETS: dict[str, HardwarePreset] = {
    "M2": HardwarePreset(
        name="M2",
        hole_diameter=2.5,
        counterbore_diameter=4.5,
        counterbore_depth=2.0,
    ),
    "M2.5": HardwarePreset(
        name="M2.5",
        hole_diameter=2.8,
        counterbore_diameter=5.5,
        counterbore_depth=2.5,
    ),
}


@dataclass(frozen=True)
class GridConfig:
    """Configuration for 2D grid point generation."""

    rows: int = 2
    cols: int = 2
    row_spacing: float = 20.0
    col_spacing: float = 40.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    center_grid: bool = True
    grid_type: str | None = None
    skadis_row_dist: int = 1
    skadis_col_dist: int = 1
    stagger: bool = True


@dataclass(frozen=True)
class DrillingConfig:
    """Configuration for mounting hole and counterbore drilling."""

    drill_holes: bool = True
    hole_diameter: float = 2.8
    hole_depth: float = 0.0
    counterbore: bool = False
    counterbore_diameter: float = 5.5
    counterbore_depth: float = 2.5


def parse_recess_list(json_str: str) -> list[RecessSpec]:
    """Parses a JSON string into a list of RecessSpec instances."""
    if not json_str:
        return []
    raw = json.loads(json_str)
    if not isinstance(raw, list):
        return []
    return [RecessSpec.from_dict(item) for item in raw if isinstance(item, dict)]


def serialize_recess_list(specs: list[RecessSpec]) -> str:
    """Serializes a list of RecessSpec instances to a JSON string."""
    return json.dumps([spec.to_dict() for spec in specs])
