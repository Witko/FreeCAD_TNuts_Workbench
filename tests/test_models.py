"""Unit tests for freecad.tnuts_workbench.models dataclasses and helpers."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from freecad.tnuts_workbench.models import (
    HARDWARE_PRESETS,
    DrillingConfig,
    GridConfig,
    HardwarePreset,
    RecessSpec,
    parse_recess_list,
    serialize_recess_list,
)


class TestModels(unittest.TestCase):
    def test_recess_spec_roundtrip(self) -> None:
        raw = {
            "center": [10.0, 20.0, -5.0],
            "diameter": 8.5,
            "radius": 4.25,
            "depth": 3.0,
            "shape_type": "polygon (6-sided)",
            "through": True,
            "wire_points": [[0.0, 0.0, -5.0], [1.0, 0.0, -5.0], [0.5, 1.0, -5.0]],
            "extrude_vector": [0.0, 0.0, -3.0],
        }
        spec = RecessSpec.from_dict(raw)
        self.assertEqual(spec.center, (10.0, 20.0, -5.0))
        self.assertAlmostEqual(spec.diameter, 8.5)
        self.assertAlmostEqual(spec.radius, 4.25)
        self.assertAlmostEqual(spec.depth, 3.0)
        self.assertTrue(spec.through)
        self.assertEqual(len(spec.wire_points or []), 3)
        self.assertEqual(spec.extrude_vector, (0.0, 0.0, -3.0))

        dumped = spec.to_dict()
        self.assertEqual(dumped["center"], [10.0, 20.0, -5.0])
        self.assertEqual(dumped["through"], True)
        self.assertEqual(len(dumped["wire_points"]), 3)

    def test_recess_list_json_helpers(self) -> None:
        specs = [
            RecessSpec(center=(1.0, 2.0, 3.0), diameter=6.0, radius=3.0, depth=4.0),
            RecessSpec(center=(4.0, 5.0, 6.0), diameter=10.0, radius=5.0, depth=2.0, through=True),
        ]
        encoded = serialize_recess_list(specs)
        decoded = parse_recess_list(encoded)
        self.assertEqual(len(decoded), 2)
        self.assertEqual(decoded[0].center, (1.0, 2.0, 3.0))
        self.assertTrue(decoded[1].through)
        self.assertEqual(parse_recess_list(""), [])

    def test_hardware_presets(self) -> None:
        self.assertIn("M2", HARDWARE_PRESETS)
        self.assertIn("M2.5", HARDWARE_PRESETS)
        m2 = HARDWARE_PRESETS["M2"]
        m25 = HARDWARE_PRESETS["M2.5"]
        self.assertIsInstance(m2, HardwarePreset)
        self.assertAlmostEqual(m2.hole_diameter, 2.5)
        self.assertAlmostEqual(m2.counterbore_diameter, 4.5)
        self.assertAlmostEqual(m2.counterbore_depth, 2.0)
        self.assertAlmostEqual(m25.hole_diameter, 2.8)
        self.assertAlmostEqual(m25.counterbore_diameter, 5.5)
        self.assertAlmostEqual(m25.counterbore_depth, 2.5)

    def test_config_defaults(self) -> None:
        grid = GridConfig()
        self.assertEqual(grid.rows, 2)
        self.assertTrue(grid.stagger)
        drill = DrillingConfig()
        self.assertTrue(drill.drill_holes)
        self.assertAlmostEqual(drill.hole_diameter, 2.8)


if __name__ == "__main__":
    unittest.main()
