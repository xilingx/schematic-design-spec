import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validate_schematic_layout as validator


def valid_snapshot():
    return {
        "unit": "mil",
        "grid": 10,
        "visual_geometry_complete": True,
        "sheet": {
            "name": "Test",
            "safe_area": {"x_min": 0, "y_min": 0, "x_max": 1000, "y_max": 1000},
            "title_block": {"x_min": 800, "y_min": 0, "x_max": 1000, "y_max": 180},
        },
        "zones": [
            {
                "id": "Z1",
                "title": "Driver",
                "rect": {"x_min": 20, "y_min": 200, "x_max": 780, "y_max": 980},
            }
        ],
        "components": [
            {
                "designator": "U1",
                "zone_id": "Z1",
                "anchor": [250, 550],
                "bbox": {"x_min": 200, "y_min": 500, "x_max": 300, "y_max": 600},
                "padding": 10,
                "value_visible": True,
                "pins": [{"num": "1", "name": "OUT", "x": 300, "y": 550}],
            }
        ],
        "wires": [{"zone_id": "Z1", "points": [[300, 550], [400, 550], [400, 600]]}],
        "net_flags": [],
        "visual_items": [
            {
                "id": "U1-ref",
                "kind": "designator",
                "owner": "U1",
                "text": "U1",
                "zone_id": "Z1",
                "bbox": {"x_min": 210, "y_min": 620, "x_max": 240, "y_max": 635},
            },
            {
                "id": "U1-value",
                "kind": "value",
                "owner": "U1",
                "text": "Driver",
                "zone_id": "Z1",
                "bbox": {"x_min": 210, "y_min": 650, "x_max": 270, "y_max": 665},
            },
            {
                "id": "OUT-label",
                "kind": "net_label",
                "text": "OUT",
                "zone_id": "Z1",
                "attached_wire": {"wire_index": 0, "point": [400, 600]},
                "bbox": {"x_min": 400, "y_min": 580, "x_max": 440, "y_max": 600},
            },
            {
                "id": "Z1-title",
                "kind": "zone_title",
                "zone_id": "Z1",
                "text": "Driver",
                "bbox": {"x_min": 40, "y_min": 940, "x_max": 100, "y_max": 960},
            },
        ],
    }


def issue_codes(snapshot):
    return {issue["code"] for issue in validator.validate_snapshot(snapshot)["issues"]}


class VisualLayoutTests(unittest.TestCase):
    def test_clear_layout_and_attached_wire_endpoint_pass(self):
        report = validator.validate_snapshot(valid_snapshot())
        self.assertTrue(report["passed"], report["issues"])

    def test_incomplete_geometry_is_rejected(self):
        snapshot = valid_snapshot()
        snapshot["visual_geometry_complete"] = False
        self.assertIn("VISUAL_GEOMETRY_INCOMPLETE", issue_codes(snapshot))

    def test_missing_designator_bbox_is_rejected(self):
        snapshot = valid_snapshot()
        snapshot["visual_items"] = [item for item in snapshot["visual_items"] if item["kind"] != "designator"]
        self.assertIn("DESIGNATOR_GEOMETRY_MISSING", issue_codes(snapshot))

    def test_designator_covering_component_is_rejected(self):
        snapshot = valid_snapshot()
        item = next(item for item in snapshot["visual_items"] if item["kind"] == "designator")
        item["bbox"] = {"x_min": 220, "y_min": 540, "x_max": 270, "y_max": 560}
        self.assertIn("LABEL_OVERLAPS_COMPONENT", issue_codes(snapshot))

    def test_overlapping_annotations_are_rejected(self):
        snapshot = valid_snapshot()
        snapshot["visual_items"].append(
            {
                "id": "extra-text",
                "kind": "text",
                "text": "NOTE",
                "zone_id": "Z1",
                "bbox": {"x_min": 220, "y_min": 630, "x_max": 250, "y_max": 645},
            }
        )
        self.assertIn("VISUAL_ITEMS_OVERLAP", issue_codes(snapshot))

    def test_unrelated_wire_crossing_label_is_rejected(self):
        snapshot = valid_snapshot()
        snapshot["wires"].append({"zone_id": "Z1", "points": [[380, 590], [480, 590]]})
        self.assertIn("VISUAL_ITEM_OVERLAPS_WIRE", issue_codes(snapshot))

    def test_declared_net_label_anchor_must_match_wire_vertex(self):
        snapshot = valid_snapshot()
        snapshot["visual_items"][2]["attached_wire"]["point"] = [390, 600]
        self.assertIn("VISUAL_ITEM_ATTACHMENT_NOT_ON_WIRE", issue_codes(snapshot))

    def test_netflag_requires_symbol_geometry(self):
        snapshot = valid_snapshot()
        snapshot["net_flags"] = [
            {"name": "3V3", "pos": [600, 700], "is_power": True, "has_stub_wire": False}
        ]
        snapshot["visual_items"].append(
            {
                "id": "3V3-name",
                "kind": "power_label",
                "net_flag_index": 0,
                "text": "3V3",
                "zone_id": "Z1",
                "bbox": {"x_min": 580, "y_min": 730, "x_max": 610, "y_max": 745},
            }
        )
        self.assertIn("NETFLAG_SYMBOL_GEOMETRY_MISSING", issue_codes(snapshot))

    def test_documented_snapshot_example_passes(self):
        reference = Path(__file__).resolve().parents[2] / "references" / "layout-and-wiring-rules.md"
        text = reference.read_text(encoding="utf-8")
        example = text.split("```json", 1)[1].split("```", 1)[0]
        report = validator.validate_snapshot(json.loads(example))
        self.assertTrue(report["passed"], report["issues"])


if __name__ == "__main__":
    unittest.main()
