"""Regression coverage for the official Color activity module."""
from __future__ import annotations

import base64
import importlib.util
import json
import sys
import types
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "plugins" / "color"


class Record:
    def __init__(self, *args, **kwargs):
        self.args = args
        for key, value in kwargs.items():
            setattr(self, key, value)


class PuzzleType(Record):
    __dataclass_fields__ = {"offline_game_data": object()}


registered = []
app = types.ModuleType("app"); app.__path__ = []
database = types.ModuleType("app.database"); database.get_db = lambda: None
permissions = types.ModuleType("app.permissions"); permissions.register_route_permission = lambda *_args: None
puzzles = types.ModuleType("app.puzzles")
puzzles.GeneratedPuzzle = puzzles.GenerationField = puzzles.PrintLayout = Record
puzzles.PuzzleType = PuzzleType
puzzles.register_puzzle_type = registered.append
sys.modules.update({"app": app, "app.database": database, "app.permissions": permissions, "app.puzzles": puzzles})

spec = importlib.util.spec_from_file_location("color_module_qa", PACKAGE / "plugin.py")
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)

png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAFElEQVR42mNkYGD4z0ABYBw1AABJAAH6yY8pAAAAAElFTkSuQmCC")
definition = {
    "schema": "puzzary.color.v1", "mode": "numbers", "width": 16, "height": 16,
    "line_art": f"data:image/png;base64,{base64.b64encode(png).decode()}",
    "palette": [{"color": "#FF0000", "label": "Red"}, {"color": "#0000FF", "label": "Blue"}],
    "regions": [
        {"id": "left", "runs": [[y, 0, 7] for y in range(16)], "label": [4, 8], "target": "#FF0000"},
        {"id": "right", "runs": [[y, 8, 15] for y in range(16)], "label": [12, 8], "target": "#0000FF"},
    ],
    "allow_custom": False, "incorrect_feedback": True,
}
parsed = module.parse_definition(json.dumps(definition))
assert parsed["regions"][0]["number"] == 1 and parsed["regions"][1]["number"] == 2
built = module.manual({"definition": json.dumps(definition), "_theme": "ocean"})
assert built.title == "Ocean" and built.play_payload["mode"] == "numbers"
assert built.print_payload["kind"] == built.play_payload["kind"] == built.solution_payload["kind"] == "color"
assert built.solution_payload["targets"] == {"left": "#FF0000", "right": "#0000FF"}
starter = module.generate("starter", "easy", None, "seed", {})
assert starter.play_payload["mode"] == "free" and len(starter.play_payload["regions"]) == 4

progress = module.normalize_progress(SimpleNamespace(answers={"left": "#ff0000", "bad": "#123456"}), built.solution_payload)
assert progress == {
    "answers": {"left": "#FF0000"}, "revealed": ["left", "right"],
    "background": {"kind": "default"},
}
merged = module.merge_progress(SimpleNamespace(answers={"right": "#0000ff"}), built.solution_payload, progress)
assert module.count_progress(merged, built.solution_payload) == (2, 2)
erased = module.merge_progress(SimpleNamespace(answers={"left": ""}), built.solution_payload, merged)
assert erased["answers"] == {"right": "#0000FF"}
correct, expected, matched = module.check_answer(json.dumps({"left": "#FF0000", "right": "#0000FF"}), built.solution_payload)
assert correct and (expected, matched) == (2, 2)

free = dict(definition); free["mode"] = "free"; free["regions"] = [{**item, "target": ""} for item in definition["regions"]]
free_built = module.manual({"definition": json.dumps(free)})
assert module.count_progress({"answers": {"__complete": "1"}}, free_built.solution_payload) == (1, 1)

# Group Solve accepts only normalized shared region fills, clears a stale Free
# completion marker after an edit, and reserves destructive reset for hosts.
shared = module.collaboration({}, {"kind": "patch", "changes": {"left": "#ff0000"}}, built.solution_payload)
assert shared["answers"] == {"left": "#FF0000"} and shared["revealed"] == ["left", "right"]
shared = module.collaboration(shared, {"kind": "patch", "changes": {"right": "#0000ff"}}, built.solution_payload)
assert module.count_progress(shared, built.solution_payload) == (2, 2)
assert module.collaboration(shared, {"kind": "check", "changes": {}}, built.solution_payload) == shared
for changes in ({"missing": "#FF0000"}, {"left": "red"}, {"__complete": "1"}):
    try:
        module.collaboration(shared, {"kind": "patch", "changes": changes}, built.solution_payload)
    except ValueError:
        pass
    else:
        raise AssertionError(f"Invalid shared Color change accepted: {changes}")

free_shared = module.collaboration({}, {"kind": "patch", "changes": {"__complete": "1"}}, free_built.solution_payload)
assert module.count_progress(free_shared, free_built.solution_payload) == (1, 1)
free_shared = module.collaboration(free_shared, {"kind": "patch", "changes": {"left": "#abcdef"}}, free_built.solution_payload)
assert free_shared["answers"] == {"left": "#ABCDEF"}
try:
    module.collaboration(shared, {"kind": "reset", "changes": {}, "_can_moderate": False}, built.solution_payload)
except ValueError as error:
    assert "host or a moderator" in str(error)
else:
    raise AssertionError("A participant reset shared Color progress")
reset = module.collaboration(shared, {"kind": "reset", "changes": {}, "_can_moderate": True}, built.solution_payload)
assert reset == {"answers": {}, "revealed": ["left", "right"], "background": {"kind": "default"}}

# Background regions are excluded from completion, support safe shared player
# customization, and remain available to the player and print mask.
advanced = dict(definition)
advanced["regions"] = [
    {"id": "back", "runs": [[y, 0, 3] for y in range(16)], "label": [2, 8], "background": True},
    {"id": "a", "runs": [[y, 4, 7] for y in range(16)], "label": [6, 8], "target": "#FF0000"},
    {"id": "b", "runs": [[y, 8, 11] for y in range(16)], "label": [10, 8], "target": "#0000FF"},
    {"id": "c", "runs": [[y, 12, 15] for y in range(16)], "label": [14, 8], "target": "#FF0000"},
]
advanced["background"] = {
    "customizable": True,
    "default": {"kind": "color", "value": "#FFFFFF", "fit": "cover", "position": "center"},
}
advanced["progressive"] = {
    "enabled": True, "rule": "adjacent", "starting_region_ids": ["a"],
    "candidate_region_ids": ["a", "c", "b"], "scale_starting_regions": True,
}
advanced_built = module.manual({"definition": json.dumps(advanced)})
advanced_solution = advanced_built.solution_payload
assert advanced_solution["region_ids"] == ["a", "b", "c"]
assert advanced_solution["background_region_ids"] == ["back"]
assert advanced_solution["progressive"]["adjacency"] == {"a": ["b"], "b": ["a", "c"], "c": ["b"]}
initial = module.normalize_progress(SimpleNamespace(answers={}), advanced_solution)
assert initial["revealed"] == ["a"] and module.count_progress(initial, advanced_solution) == (0, 3)
assert module.revealed_regions({}, advanced_solution, existing=["a", "b", "c"]) == ["a"]
try:
    module.collaboration(initial, {"kind": "patch", "changes": {"c": "#FF0000"}}, advanced_solution)
except ValueError as error:
    assert "not been revealed" in str(error)
else:
    raise AssertionError("Progressive Color accepted a hidden-region fill")
advanced_shared = module.collaboration(initial, {"kind": "patch", "changes": {"a": "#FF0000"}}, advanced_solution)
assert advanced_shared["revealed"] == ["a", "b"]
advanced_shared = module.collaboration(advanced_shared, {"kind": "patch", "changes": {"b": "#0000FF"}}, advanced_solution)
assert advanced_shared["revealed"] == ["a", "b", "c"]
background_value = json.dumps({"kind": "color", "value": "#abcdef", "fit": "contain", "position": "top"})
advanced_shared = module.collaboration(advanced_shared, {"kind": "patch", "changes": {"__background": background_value}}, advanced_solution)
assert json.loads(advanced_shared["answers"]["__background"])["value"] == "#ABCDEF"
assert advanced_shared["background"]["value"] == "#ABCDEF"
scaled = module.collaboration_setup({"answers": {}}, {}, advanced_solution)
scaled = module.collaboration(scaled, {"kind": "check", "changes": {}, "_participants": [1, 2]}, advanced_solution)
assert scaled["revealed"] == ["a", "c"]

sequential = json.loads(json.dumps(advanced))
sequential["progressive"].update({"rule": "sequential", "sequence": ["a", "b", "c"], "scale_starting_regions": False})
sequential_solution = module.manual({"definition": json.dumps(sequential)}).solution_payload
sequential_state = module.collaboration({}, {"kind": "patch", "changes": {"a": "#FF0000"}}, sequential_solution)
assert sequential_state["revealed"] == ["a", "b"]

# Authored line pixels create small gaps between detected fill regions.  Those
# regions remain progressive neighbors instead of each becoming a start zone.
gapped = json.loads(json.dumps(advanced))
gapped["regions"] = [
    {"id": "a", "runs": [[y, 0, 3] for y in range(16)], "label": [2, 8], "target": "#FF0000"},
    {"id": "b", "runs": [[y, 6, 9] for y in range(16)], "label": [8, 8], "target": "#0000FF"},
    {"id": "c", "runs": [[y, 12, 15] for y in range(16)], "label": [14, 8], "target": "#FF0000"},
]
gapped["background"] = {"customizable": False, "default": {"kind": "none", "value": ""}}
gapped["progressive"] = {
    "enabled": True, "rule": "adjacent", "starting_region_ids": ["a", "b", "c"],
    "adjacency": {"a": [], "b": [], "c": []},
}
gapped_solution = module.manual({"definition": json.dumps(gapped)}).solution_payload
assert gapped_solution["progressive"]["starting_region_ids"] == ["a"]
assert gapped_solution["progressive"]["adjacency"] == {"a": ["b"], "b": ["a", "c"], "c": ["b"]}
far_regions = [
    {"id": "a", "runs": [[y, 0, 3] for y in range(16)], "label": [2, 8], "target": "#FF0000"},
    {"id": "b", "runs": [[y, 40, 43] for y in range(16)], "label": [42, 8], "target": "#0000FF"},
    {"id": "c", "runs": [[y, 90, 93] for y in range(16)], "label": [92, 8], "target": "#FF0000"},
]
far_progressive = module.parse_progressive_definition(
    {"enabled": True, "rule": "adjacent", "starting_region_ids": ["a", "b", "c"],
     "adjacency": {"a": [], "b": [], "c": []}},
    far_regions, 100, 16,
)
assert far_progressive["starting_region_ids"] == ["a"]
assert far_progressive["adjacency"] == {"a": ["b"], "b": ["a", "c"], "c": ["b"]}

svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80"><script>alert(1)</script><rect width="100" height="80" onclick="bad()" fill="white"/></svg>'
cleaned, width, height = module.sanitize_svg(svg)
assert (width, height) == (100, 80) and b"script" not in cleaned and b"onclick" not in cleaned and b"viewBox" in cleaned
assert module.image_dimensions(png, "image/png") == (16, 16)

pdf_buffer = BytesIO()
Image.new("RGB", (32, 24), "white").save(pdf_buffer, format="PDF")
pdf_image, pdf_media_type, pdf_pages = module.extract_pdf_image(pdf_buffer.getvalue(), 1)
assert pdf_pages == 1 and pdf_media_type in {"image/jpeg", "image/png"}
assert module.image_dimensions(pdf_image, pdf_media_type) == (32, 24)

plugin = registered[-1]
assert plugin.slug == "color" and plugin.supports_offline and plugin.offline_progress_fields == ("answers",)
assert plugin.manual_builder is module.manual and plugin.router is module.router
assert plugin.collaboration is module.collaboration and plugin.collaboration_setup is module.collaboration_setup
assert plugin.collaboration_value_limit == module.MAX_PLAYER_BACKGROUND_CHARS
assert plugin.generation_fields[0].required is True
assert 'form[data-generation-form]' in (PACKAGE / "static" / "color-editor.js").read_text(encoding="utf-8")
editor_script = (PACKAGE / "static" / "color-editor.js").read_text(encoding="utf-8")
assert "encloseOuterEdge" in editor_script and "data-progressive-enabled" in editor_script and "hydrateDefinition" in editor_script
color_template = (PACKAGE / "templates" / "puzzle_types" / "color.html").read_text(encoding="utf-8")
assert ".color-stage img,.color-stage canvas.color-line-canvas{display:none}" in color_template

# Legacy Color puzzles created before configurable backgrounds and progressive
# reveal must remain printable after those fields became part of new payloads.
print_template = Environment(
    loader=FileSystemLoader(PACKAGE / "templates"),
    undefined=StrictUndefined,
).get_template("puzzle_print/color.html")
legacy_print_payload = dict(built.print_payload)
legacy_print_payload.pop("background", None)
legacy_print_payload.pop("progressive", None)
legacy_print = print_template.render(
    print_payload=legacy_print_payload,
    print_progress={},
    print_mode="blank",
)
assert "color-print-sheet" in legacy_print and "color-print-art" in legacy_print

color_script = (PACKAGE / "static" / "color.js").read_text(encoding="utf-8")
assert "pointerSurface(){return{element:canvas" in color_script
assert "data-pan" in color_script and "PointerEvent" not in color_script
assert "prepareLineImage" in color_script and "data[offset + 3] = 0" in color_script
assert "lineElement.hidden = true" in color_script and "lineCanvas.hidden = true" in color_script
assert "scanStrokeRuns" in color_script and "revealOutline(visible)" in color_script
assert "renderRevealedOutlines" not in color_script and "deriveRevealed(existing" not in color_script
assert json.loads((PACKAGE / "puzzary-plugin.json").read_text(encoding="utf-8"))["version"] == "0.1.18"
for relative in (
    "templates/puzzle_types/color.html", "templates/puzzle_print/color.html",
    "templates/puzzle_solutions/color.html", "static/color.js", "static/color-editor.js",
):
    assert (PACKAGE / relative).is_file(), relative

print("Color validates imports and both modes, shares safe Group Solve fills, artwork-relative pointers and host resets, sanitizes SVG, prints, and declares offline play.")
