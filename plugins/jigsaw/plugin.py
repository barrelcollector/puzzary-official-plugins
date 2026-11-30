from __future__ import annotations

import base64
import json
import random
import re
from copy import deepcopy
from types import SimpleNamespace
from typing import Any
from xml.etree import ElementTree

from app.puzzles import GeneratedPuzzle, GenerationField, PrintLayout, PuzzleType, register_puzzle_type


MAX_DATA_BYTES = 8 * 1024 * 1024
MAX_DIMENSION = 4096
DATA_URL = re.compile(r"^data:(image/(?:png|jpeg|webp|svg\+xml));base64,([A-Za-z0-9+/=]+)$")
SVG_TAGS = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text"}
SVG_ATTRS = {
    "viewBox", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "d", "points", "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "opacity", "transform",
    "font-size", "font-family", "text-anchor", "dominant-baseline",
}
GRID_OPTIONS = {"3x3": (3, 3), "4x4": (4, 4), "5x5": (5, 5), "6x6": (6, 6)}


def image_dimensions(data: bytes, media_type: str) -> tuple[int, int]:
    if media_type == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if media_type == "image/webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        kind = data[12:16]
        if kind == b"VP8X" and len(data) >= 30:
            return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
        if kind == b"VP8L" and len(data) >= 25:
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if kind == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
            return int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF
    if media_type == "image/jpeg" and data.startswith(b"\xff\xd8"):
        position = 2
        while position + 9 < len(data):
            if data[position] != 0xFF:
                position += 1
                continue
            marker = data[position + 1]
            position += 2
            if marker in {0xD8, 0xD9}:
                continue
            if position + 2 > len(data):
                break
            length = int.from_bytes(data[position:position + 2], "big")
            if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                return int.from_bytes(data[position + 5:position + 7], "big"), int.from_bytes(data[position + 3:position + 5], "big")
            position += max(2, length)
    raise ValueError("The image format or dimensions could not be validated")


def sanitize_svg(data: bytes) -> tuple[bytes, int, int]:
    text = data.decode("utf-8", "strict")
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("SVG document declarations and entities are not allowed")
    root = ElementTree.fromstring(text)
    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise ValueError("The image is not an SVG")
    for element in list(root.iter()):
        tag = element.tag.rsplit("}", 1)[-1]
        if tag not in SVG_TAGS:
            parent = next((candidate for candidate in root.iter() if element in list(candidate)), None)
            if parent is not None:
                parent.remove(element)
            continue
        for attribute in list(element.attrib):
            plain = attribute.rsplit("}", 1)[-1]
            value = element.attrib[attribute]
            if plain not in SVG_ATTRS or "url(" in value.lower() or "javascript:" in value.lower():
                del element.attrib[attribute]
    view_box = root.attrib.get("viewBox", "").replace(",", " ").split()
    if len(view_box) == 4:
        width, height = int(float(view_box[2])), int(float(view_box[3]))
    else:
        number = lambda value: int(float(re.sub(r"[^0-9.+-]", "", value or "0")))
        width, height = number(root.attrib.get("width")), number(root.attrib.get("height"))
    if not 16 <= width <= MAX_DIMENSION or not 16 <= height <= MAX_DIMENSION:
        raise ValueError(f"SVG dimensions must be between 16 and {MAX_DIMENSION} pixels")
    root.set("viewBox", f"0 0 {width} {height}")
    root.attrib.pop("width", None); root.attrib.pop("height", None)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=False), width, height


def validated_image(value: Any) -> tuple[str, str, int, int]:
    match = DATA_URL.fullmatch(str(value or ""))
    if not match:
        raise ValueError("Choose a PNG, JPEG, WebP, or SVG image")
    try:
        decoded = base64.b64decode(match.group(2), validate=True)
    except ValueError as error:
        raise ValueError("The embedded image data is invalid") from error
    if not decoded or len(decoded) > MAX_DATA_BYTES:
        raise ValueError("The processed image must be between 1 byte and 8 MB")
    media_type = match.group(1)
    if media_type == "image/svg+xml":
        decoded, width, height = sanitize_svg(decoded)
    else:
        width, height = image_dimensions(decoded, media_type)
        if not 16 <= width <= MAX_DIMENSION or not 16 <= height <= MAX_DIMENSION:
            raise ValueError(f"Image dimensions must be between 16 and {MAX_DIMENSION} pixels")
    normalized = f"data:{media_type};base64,{base64.b64encode(decoded).decode('ascii')}"
    return normalized, media_type, width, height


def grid_size(options: dict[str, Any], difficulty: str) -> tuple[int, int, str]:
    requested = str(options.get("piece_grid") or "").lower()
    if requested in GRID_OPTIONS:
        rows, columns = GRID_OPTIONS[requested]
        return rows, columns, requested
    default = {"easy": "3x3", "medium": "4x4", "hard": "6x6"}.get(difficulty, "4x4")
    rows, columns = GRID_OPTIONS[default]
    return rows, columns, default


def starter_image() -> str:
    svg = b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 400"><rect width="600" height="400" fill="#dff5ef"/><circle cx="120" cy="100" r="62" fill="#f4c542"/><path d="M0 330L170 170L280 280L390 120L600 330V400H0Z" fill="#4f8e78"/><path d="M0 350L180 245L310 345L470 220L600 350V400H0Z" fill="#28605a"/><text x="300" y="365" text-anchor="middle" font-size="32" font-family="sans-serif" fill="white">PUZZARY</text></svg>'''
    return f"data:image/svg+xml;base64,{base64.b64encode(svg).decode('ascii')}"


def build_puzzle(image_value: Any, rows: int, columns: int, title: str, alt: str, seed: str) -> GeneratedPuzzle:
    image, media_type, width, height = validated_image(image_value)
    pieces = []
    placements = {}
    for row in range(rows):
        for column in range(columns):
            piece_id = f"p{row * columns + column + 1}"
            slot_id = f"s{row + 1}-{column + 1}"
            pieces.append({"id": piece_id, "slot": slot_id, "row": row, "column": column})
            placements[piece_id] = slot_id
    tray_order = [piece["id"] for piece in pieces]
    random.Random(seed).shuffle(tray_order)
    public = {
        "kind": "jigsaw", "image": image, "image_type": media_type, "image_width": width, "image_height": height,
        "image_alt": alt, "rows": rows, "columns": columns, "pieces": pieces, "tray_order": tray_order,
    }
    solution = {"kind": "jigsaw", "rows": rows, "columns": columns, "placements": placements}
    return GeneratedPuzzle(
        title=title,
        prompt="Place every image piece in its matching position.",
        play_payload=public,
        print_payload=public,
        solution_payload=solution,
        hints=["Start with pieces that contain a distinctive edge or color.", "Tap a piece and then its board position, or drag it into place."],
        metadata={"generator": "jigsaw.v1", "seed": seed, "piece_count": rows * columns, "image_type": media_type},
    )


def generate(theme: str, difficulty: str, _source: Any, seed: str | None, options: dict | None = None) -> GeneratedPuzzle:
    options = dict(options or {})
    rows, columns, grid = grid_size(options, difficulty)
    image = options.get("image_data") or starter_image()
    title = f"{theme.replace('_', ' ').replace('-', ' ').title()} Jigsaw" if theme else "Jigsaw"
    alt = str(options.get("image_alt") or theme.replace("_", " ") or "Jigsaw puzzle image").strip()[:240]
    return build_puzzle(image, rows, columns, title, alt, seed or f"jigsaw:{grid}:{theme or 'starter'}")


def manual(options: dict[str, Any]) -> GeneratedPuzzle:
    theme = str(options.get("_theme") or "").strip()
    return generate(theme, str(options.get("_difficulty") or "medium"), None, str(options.get("seed") or "manual-jigsaw"), options)


def build_source(*_args):
    return None


def supplied_answers(payload: Any) -> dict[str, str]:
    value = getattr(payload, "answers", {}) if payload is not None else {}
    return value if isinstance(value, dict) else {}


def normalize_progress(payload: Any, solution: dict) -> dict:
    expected = solution.get("placements", {})
    answers = {str(key): str(value) for key, value in supplied_answers(payload).items() if expected.get(str(key)) == str(value)}
    return {"answers": answers}


def merge_progress(payload: Any, solution: dict, existing: dict) -> dict:
    expected = solution.get("placements", {})
    answers = dict(existing.get("answers", {})) if isinstance(existing, dict) else {}
    for raw_key, raw_value in supplied_answers(payload).items():
        key, value = str(raw_key), str(raw_value)
        if key not in expected:
            continue
        if not value:
            answers.pop(key, None)
        elif expected[key] == value:
            answers[key] = value
    return {"answers": answers}


def parse_answer(answer: Any) -> dict[str, str]:
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except json.JSONDecodeError:
            return {}
    if isinstance(answer, dict):
        value = answer.get("answers", answer)
        return value if isinstance(value, dict) else {}
    return {}


def check_answer(answer: str, solution: dict) -> tuple[bool, int, int]:
    expected = solution.get("placements", {})
    supplied = parse_answer(answer)
    matched = sum(str(supplied.get(key, "")) == value for key, value in expected.items())
    return bool(expected) and matched == len(expected), len(expected), matched


def count_progress(progress: dict, solution: dict) -> tuple[int, int]:
    expected = solution.get("placements", {})
    answers = progress.get("answers", {}) if isinstance(progress, dict) else {}
    matched = sum(str(answers.get(key, "")) == value for key, value in expected.items())
    return matched, len(expected)


def collaboration(state: dict, action: dict, solution: dict) -> dict:
    result = deepcopy(state if isinstance(state, dict) else {})
    answers = dict(result.get("answers", {}))
    expected = solution.get("placements", {})
    kind = str(action.get("kind", "patch"))
    if kind == "reset":
        if not action.get("_can_moderate"):
            raise ValueError("Only the group host or a moderator can reset the shared jigsaw.")
        return {"answers": {}}
    if kind == "check":
        return {"answers": answers}
    if kind != "patch":
        raise ValueError("Unsupported Jigsaw group action")
    for raw_key, raw_value in action.get("changes", {}).items():
        key, value = str(raw_key), str(raw_value)
        if key not in expected or (value and expected[key] != value):
            raise ValueError("A jigsaw piece can only be placed in its matching position")
        if value:
            answers[key] = value
        else:
            answers.pop(key, None)
    return {"answers": answers}


def preview(print_payload: dict, play_payload: dict, _metadata: dict) -> dict:
    payload = print_payload if isinstance(print_payload, dict) else play_payload
    return {
        "kind": "jigsaw", "image": payload.get("image", ""), "image_alt": payload.get("image_alt", "Jigsaw image"),
        "rows": int(payload.get("rows", 0)), "columns": int(payload.get("columns", 0)),
        "meta": f"{len(payload.get('pieces', []))} pieces",
    }


fields = (
    GenerationField("image_data", "Puzzle image data", "textarea", required=True, help_text="Choose an image in the guided editor below."),
    GenerationField("image_alt", "Image description", "text", default="Jigsaw puzzle image", required=True, help_text="Describe the image for players who use assistive technology."),
    GenerationField("piece_grid", "Piece grid", "select", default="4x4", required=True, options=tuple(
        {"value": value, "label": f"{value} ({rows * columns} pieces)"} for value, (rows, columns) in GRID_OPTIONS.items()
    )),
)


register_puzzle_type(PuzzleType(
    slug="jigsaw", label="Jigsaw", description="Upload an image and assemble it as a digital jigsaw.",
    generator=generate, source_builder=build_source, answer_checker=check_answer,
    progress_normalizer=normalize_progress, progress_merger=merge_progress, progress_counter=count_progress,
    generation_fields=fields, manual_editor_fields=fields, manual_builder=manual,
    manual_editor_script="/plugins/jigsaw/static/jigsaw-editor.js?v=1",
    play_script="/plugins/jigsaw/static/jigsaw.js?v=1",
    preview_builder=preview, collaboration=collaboration, collaboration_value_limit=16,
    supports_solution_reveal=False,
    print_layout=PrintLayout(
        slug="jigsaw", sheet_class="print-layout-jigsaw", page_size="letter", include_open_link=True,
        instructions="Cut along the grid lines, shuffle the pieces, and rebuild the picture.", max_width_px=900,
        notes=("Print is a best-effort rectangular cutting-grid fallback for this digital-first puzzle.",),
    ),
))
