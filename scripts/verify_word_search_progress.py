"""Regression checks for durable Word Search progress (issue #13)."""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_PATH = ROOT / "plugins" / "word_search" / "plugin.py"
TEMPLATE_PATH = ROOT / "plugins" / "word_search" / "templates" / "puzzle_types" / "word_search.html"
SCRIPT_PATH = ROOT / "plugins" / "word_search" / "static" / "word-search.js"


class Record:
    def __init__(self, *args, **kwargs):
        self.args = args
        for key, value in kwargs.items():
            setattr(self, key, value)


class PuzzleType(Record):
    __dataclass_fields__ = {"offline_game_data": object(), "progress_merger": object()}


registered = []
content = types.ModuleType("app.content")
content.words_for_theme = lambda *_args, **_kwargs: []
puzzles = types.ModuleType("app.puzzles")
puzzles.GeneratedPuzzle = Record
puzzles.GenerationField = Record
puzzles.PrintLayout = Record
puzzles.PuzzleType = PuzzleType
puzzles.normalize_answer = lambda answer: {
    value.strip().upper() for value in str(answer).split(",") if value.strip()
}
puzzles.register_puzzle_type = registered.append
app = types.ModuleType("app")
app.__path__ = []
sys.modules.update({"app": app, "app.content": content, "app.puzzles": puzzles})

spec = importlib.util.spec_from_file_location("word_search_progress_qa", PLUGIN_PATH)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)

solution = {
    "words": ["ALPHA", "BRAVO"],
    "placements": [
        {"word": "ALPHA", "start": [0, 0], "direction": [1, 0]},
        {"word": "BRAVO", "start": [4, 1], "direction": [-1, 0]},
    ],
    "gimmes": {"words": []},
    "settings": {"grid_width": 5, "grid_height": 2, "auto_confirm": True},
}

alpha = module.normalize_progress(SimpleNamespace(found_words=["alpha"]), solution)
assert alpha == {
    "found_words": ["ALPHA"],
    "confirmed_selections": ["guess:0,0:4,0"],
}

# A delayed save containing only ALPHA must not erase BRAVO, or vice versa.
both = module.merge_progress(
    SimpleNamespace(found_words=["BRAVO"]),
    solution,
    {**alpha, "penalty": {"mistakes": 1}},
)
assert both["found_words"] == ["ALPHA", "BRAVO"]
assert both["confirmed_selections"] == ["guess:0,0:4,0", "guess:0,1:4,1"]
assert both["penalty"] == {"mistakes": 1}
replayed = module.merge_progress(SimpleNamespace(found_words=["ALPHA"]), solution, both)
assert replayed == both

# Server-validated play retains the same stable path identifier used on reload.
played = module.collaboration({}, {
    "kind": "patch",
    "changes": {"guess:0,0:4,0": "pending"},
    "_actor": 7,
}, solution)
assert played["found_words"] == ["ALPHA"]
assert played["confirmed_selections"] == ["guess:0,0:4,0"]

plugin = registered[-1]
assert plugin.progress_merger is module.merge_progress
assert plugin.play_script.endswith("word-search.js?v=18")

template = TEMPLATE_PATH.read_text(encoding="utf-8")
script = SCRIPT_PATH.read_text(encoding="utf-8")
assert 'data-confirmed-selections=' in template
assert 'progress_payload.get("confirmed_selections", [])' in template
assert "markConfirmedSelections(initialConfirmedSelections)" in script
assert "cellsForSelectionKey(key)" in script

print(
    "Word Search found words merge monotonically, preserve unrelated state, "
    "and restore confirmed grid paths."
)
