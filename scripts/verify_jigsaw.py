"""Regression coverage for the official Jigsaw module."""
from __future__ import annotations

import base64
import importlib.util
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "plugins" / "jigsaw"


class Record:
    def __init__(self, *args, **kwargs):
        self.args = args
        for key, value in kwargs.items():
            setattr(self, key, value)


registered = []
app = types.ModuleType("app"); app.__path__ = []
puzzles = types.ModuleType("app.puzzles")
puzzles.GeneratedPuzzle = puzzles.GenerationField = puzzles.PrintLayout = puzzles.PuzzleType = Record
puzzles.register_puzzle_type = registered.append
sys.modules.update({"app": app, "app.puzzles": puzzles})

spec = importlib.util.spec_from_file_location("jigsaw_module_qa", PACKAGE / "plugin.py")
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)

png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAFElEQVR42mNkYGD4z0ABYBw1AABJAAH6yY8pAAAAAElFTkSuQmCC")
image = f"data:image/png;base64,{base64.b64encode(png).decode()}"
built = module.generate("ocean", "easy", None, "stable", {"image_data": image, "image_alt": "Blue ocean", "piece_grid": "3x3", "edge_style": "traditional", "show_reference": "hidden"})
assert built.title == "Ocean Jigsaw"
assert built.play_payload["kind"] == built.print_payload["kind"] == built.solution_payload["kind"] == "jigsaw"
assert len(built.play_payload["pieces"]) == len(built.solution_payload["placements"]) == 9
assert built.play_payload["image_alt"] == "Blue ocean"
assert built.play_payload["edge_style"] == "traditional" and built.play_payload["show_reference"] is False
assert len(built.play_payload["edge_geometry"]) == 12
assert all(piece.get("path", "").startswith("M10 10") and piece["path"].endswith("Z") for piece in built.play_payload["pieces"])
assert built.play_payload["pieces"][0]["path"].startswith("M10 10 L110 10")
same = module.generate("ocean", "easy", None, "stable", {"image_data": image, "piece_grid": "3x3", "edge_style": "traditional"})
different = module.generate("ocean", "easy", None, "different", {"image_data": image, "piece_grid": "3x3", "edge_style": "traditional"})
bold = module.generate("ocean", "easy", None, "stable", {"image_data": image, "piece_grid": "3x3", "edge_style": "traditional", "edge_complexity": "bold"})
assert same.play_payload["edge_geometry"] == built.play_payload["edge_geometry"]
assert different.play_payload["edge_geometry"] != built.play_payload["edge_geometry"]
assert bold.play_payload["edge_geometry"] != built.play_payload["edge_geometry"]
for edge in built.play_payload["edge_geometry"].values():
    assert edge["direction"] in {-1, 1} and .38 <= edge["position"] <= .62
    assert .24 <= edge["width"] <= .34 and .08 <= edge["depth"] <= .12 and .35 <= edge["curve"] <= .65
restricted = module.generate("mystery", "easy", None, "restricted", {"image_data": image, "edge_style": "traditional", "show_reference": "shown", "mystery_mode": "yes", "reference_opacity": 500})
assert restricted.play_payload["show_reference"] is False and restricted.play_payload["reference_opacity"] == 100
assert built.play_payload["tray_order"] != list(built.solution_payload["placements"])

first, second = list(built.solution_payload["placements"].items())[:2]
progress = module.normalize_progress(SimpleNamespace(answers={first[0]: first[1], second[0]: "wrong", "bad": "slot"}), built.solution_payload)
assert progress == {"answers": {first[0]: first[1]}}
merged = module.merge_progress(SimpleNamespace(answers={second[0]: second[1]}), built.solution_payload, progress)
assert module.count_progress(merged, built.solution_payload) == (2, 9)
merged = module.merge_progress(SimpleNamespace(answers={first[0]: ""}), built.solution_payload, merged)
assert merged == {"answers": {second[0]: second[1]}}
correct, expected, matched = module.check_answer(json.dumps({"answers": built.solution_payload["placements"]}), built.solution_payload)
assert correct and expected == matched == 9
assert module.check_answer("{}", built.solution_payload) == (False, 9, 0)

shared = module.collaboration({}, {"kind": "patch", "changes": {first[0]: first[1]}}, built.solution_payload)
assert shared == {"answers": {first[0]: first[1]}}
try:
    module.collaboration(shared, {"kind": "patch", "changes": {second[0]: first[1]}}, built.solution_payload)
except ValueError:
    pass
else:
    raise AssertionError("Jigsaw accepted a piece in the wrong position")
try:
    module.collaboration(shared, {"kind": "reset", "changes": {}, "_can_moderate": False}, built.solution_payload)
except ValueError:
    pass
else:
    raise AssertionError("A participant reset the shared jigsaw")
assert module.collaboration(shared, {"kind": "reset", "changes": {}, "_can_moderate": True}, built.solution_payload) == {"answers": {}}

unsafe_svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80"><script>alert(1)</script><rect width="100" height="80" onclick="bad()" fill="white"/></svg>'
clean, width, height = module.sanitize_svg(unsafe_svg)
assert (width, height) == (100, 80) and b"script" not in clean and b"onclick" not in clean

plugin = registered[-1]
assert plugin.slug == "jigsaw" and getattr(plugin, "supports_web_play", True) and getattr(plugin, "supports_print", True)
assert plugin.manual_builder is module.manual and plugin.collaboration is module.collaboration
assert plugin.manual_editor_script.endswith("jigsaw-editor.js?v=1") and plugin.play_script.endswith("jigsaw.js?v=11")
assert {field.args[0] for field in plugin.generation_fields} >= {"edge_style", "edge_complexity", "show_reference", "reference_opacity"}
assert json.loads((PACKAGE / "puzzary-plugin.json").read_text(encoding="utf-8"))["version"] == "0.1.2"
for relative in (
    "templates/puzzle_types/jigsaw.html", "templates/puzzle_print/jigsaw.html",
    "templates/puzzle_solutions/jigsaw.html", "static/jigsaw.js", "static/jigsaw-editor.js",
):
    assert (PACKAGE / relative).is_file(), relative
print_template = (PACKAGE / "templates/puzzle_print/jigsaw.html").read_text(encoding="utf-8")
assert "jigsaw-print-paths" in print_template and "piece.path" in print_template

print("Jigsaw validates deterministic varied edge geometry, reference restrictions, embedded images, progress, Group Solve, print paths, and package assets.")
