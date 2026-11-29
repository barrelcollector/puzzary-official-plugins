from __future__ import annotations

import base64
import json
import re
from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace
from typing import Any
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.database import get_db
from app.permissions import register_route_permission
from app.puzzles import GeneratedPuzzle, GenerationField, PrintLayout, PuzzleType, register_puzzle_type


router = APIRouter()
register_route_permission("color_editor_import", "puzzles.create")

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_DATA_BYTES = 8 * 1024 * 1024
MAX_DEFINITION_CHARS = 900_000
MAX_DIMENSION = 4096
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
REGION_ID = re.compile(r"^[A-Za-z0-9_-]{1,48}$")
DATA_URL = re.compile(r"^data:(image/(?:png|jpeg|webp|svg\+xml));base64,([A-Za-z0-9+/=]+)$")
SVG_TAGS = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
SVG_ATTRS = {
    "viewBox", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "d", "points", "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "opacity", "transform",
}


def core():
    import app.main as main
    return main


def clamp_int(value: Any, low: int, high: int, label: str) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be a whole number") from error
    if not low <= result <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return result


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
        raise ValueError("The uploaded document is not an SVG")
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
    if not 1 <= width <= MAX_DIMENSION or not 1 <= height <= MAX_DIMENSION:
        raise ValueError(f"SVG dimensions must be between 1 and {MAX_DIMENSION} pixels")
    root.set("viewBox", f"0 0 {width} {height}")
    root.attrib.pop("width", None)
    root.attrib.pop("height", None)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=False), width, height


def validated_image(data: bytes, media_type: str) -> tuple[bytes, str, int, int]:
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Artwork must be between 1 byte and 15 MB")
    if media_type == "image/svg+xml":
        cleaned, width, height = sanitize_svg(data)
        return cleaned, media_type, width, height
    if media_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("Use PNG, JPEG, WebP, SVG, or a PDF page containing a raster image")
    width, height = image_dimensions(data, media_type)
    if not 1 <= width <= MAX_DIMENSION or not 1 <= height <= MAX_DIMENSION:
        raise ValueError(f"Image dimensions must be between 1 and {MAX_DIMENSION} pixels")
    return data, media_type, width, height


def data_url(data: bytes, media_type: str) -> str:
    return f"data:{media_type};base64,{base64.b64encode(data).decode('ascii')}"


def extract_pdf_image(raw: bytes, page: int) -> tuple[bytes, str, int]:
    reader = PdfReader(BytesIO(raw), strict=True)
    pages = len(reader.pages)
    if not 1 <= pages <= 100 or not 1 <= page <= pages:
        raise ValueError("Choose a PDF page between 1 and the document page count")
    try:
        images = list(reader.pages[page - 1].images)
    except ImportError as error:
        raise ValueError("PDF image extraction is unavailable in this Puzzary installation") from error
    if not images:
        raise ValueError("This PDF page has no extractable raster image; export the page to PNG or SVG first")
    largest = max(images, key=lambda image: len(image.data))
    suffix = str(largest.name).lower().rsplit(".", 1)[-1]
    media_type = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}.get(suffix, "")
    return largest.data, media_type, pages


@router.post("/api/color/editor-import", name="color_editor_import")
async def editor_import(
    request: Request,
    upload: UploadFile = File(...),
    page: int = Form(1),
    db=Depends(get_db),
):
    user = core().require_api_user(request, db)
    if not user.can("puzzles.create") or not core().is_puzzle_type_enabled(db, "color"):
        raise HTTPException(403, "Puzzle creation permission required")
    raw = await upload.read(MAX_UPLOAD_BYTES + 1)
    media_type = (upload.content_type or "").lower().split(";", 1)[0]
    pages = 1
    try:
        if media_type == "application/pdf" or raw.startswith(b"%PDF-"):
            raw, media_type, pages = extract_pdf_image(raw, page)
        raw, media_type, width, height = validated_image(raw, media_type)
    except (ValueError, ElementTree.ParseError, PdfReadError, OSError) as error:
        raise HTTPException(422, str(error)) from error
    return {"data_url": data_url(raw, media_type), "media_type": media_type, "width": width, "height": height, "pages": pages, "page": page}


def parse_definition(value: Any) -> dict:
    if len(str(value or "")) > MAX_DEFINITION_CHARS:
        raise ValueError("Processed artwork is too complex; increase simplification or minimum region size")
    try:
        definition = json.loads(str(value or ""))
    except json.JSONDecodeError as error:
        raise ValueError("Process or enter a valid Color activity definition") from error
    if not isinstance(definition, dict) or definition.get("schema") != "puzzary.color.v1":
        raise ValueError("Color definition must use schema puzzary.color.v1")
    mode = str(definition.get("mode", "free"))
    if mode not in {"free", "numbers"}:
        raise ValueError("Color mode must be free or numbers")
    width = clamp_int(definition.get("width"), 16, 1600, "Artwork width")
    height = clamp_int(definition.get("height"), 16, 1600, "Artwork height")
    match = DATA_URL.fullmatch(str(definition.get("line_art", "")))
    if not match:
        raise ValueError("Line art must be an embedded PNG, JPEG, WebP, or sanitized SVG")
    decoded = base64.b64decode(match.group(2), validate=True)
    if len(decoded) > MAX_DATA_BYTES:
        raise ValueError("Processed line art must be no larger than 8 MB")
    decoded, media_type, actual_width, actual_height = validated_image(decoded, match.group(1))
    if (actual_width, actual_height) != (width, height):
        raise ValueError("Line-art dimensions must match the region coordinate space")
    normalized_line_art = data_url(decoded, media_type)
    palette = []
    seen_colors = set()
    for item in definition.get("palette", []):
        color = str(item.get("color", "")).upper()
        if not COLOR.fullmatch(color) or color in seen_colors:
            continue
        seen_colors.add(color)
        palette.append({"color": color, "label": str(item.get("label") or color)[:40]})
    if not 1 <= len(palette) <= 32:
        raise ValueError("Choose 1 to 32 unique palette colors")
    regions = []
    ids = set()
    total_runs = 0
    for raw_region in definition.get("regions", []):
        region_id = str(raw_region.get("id", ""))
        if not REGION_ID.fullmatch(region_id) or region_id in ids:
            raise ValueError("Region IDs must be unique letters, numbers, dashes, or underscores")
        ids.add(region_id)
        runs = []
        for run in raw_region.get("runs", []):
            if not isinstance(run, list) or len(run) != 3:
                raise ValueError(f"Region {region_id} has an invalid scanline")
            y, start, end = map(int, run)
            if not (0 <= y < height and 0 <= start <= end < width):
                raise ValueError(f"Region {region_id} extends outside the artwork")
            runs.append([y, start, end])
        total_runs += len(runs)
        if not runs or total_runs > 40000:
            raise ValueError("Regions must contain usable, reasonably sized geometry")
        label = raw_region.get("label", [0, 0])
        if not isinstance(label, list) or len(label) != 2:
            raise ValueError(f"Region {region_id} needs a label point")
        target = str(raw_region.get("target", "")).upper()
        if mode == "numbers" and target not in seen_colors:
            raise ValueError(f"Region {region_id} needs a palette target color")
        regions.append({
            "id": region_id, "runs": runs, "label": [int(label[0]), int(label[1])],
            "target": target if target in seen_colors else "",
            "number": next((index + 1 for index, item in enumerate(palette) if item["color"] == target), 0),
        })
    if not 1 <= len(regions) <= 1000:
        raise ValueError("Color activities need 1 to 1000 fillable regions")
    return {
        "schema": "puzzary.color.v1", "mode": mode, "width": width, "height": height,
        "line_art": normalized_line_art, "palette": palette, "regions": regions,
        "allow_custom": bool(definition.get("allow_custom", mode == "free")),
        "incorrect_feedback": bool(definition.get("incorrect_feedback", True)),
    }


def assemble(definition: dict, title: str = "Color") -> GeneratedPuzzle:
    public = {**definition, "kind": "color"}
    solution = {
        "kind": "color",
        "mode": definition["mode"],
        "targets": {region["id"]: region["target"] for region in definition["regions"] if region["target"]},
        "region_ids": [region["id"] for region in definition["regions"]],
    }
    prompt = "Color each numbered region using the legend." if definition["mode"] == "numbers" else "Choose colors and fill the artwork. Mark it complete when you are happy with it."
    return GeneratedPuzzle(
        title=title, prompt=prompt, print_payload=public, play_payload=public,
        solution_payload=solution, hints=["Use Undo to reverse the most recent fill.", "Zoom in for smaller regions."],
        metadata={"generator": "manual.color.v1", "mode": definition["mode"], "region_count": len(definition["regions"])},
    )


def manual(options: dict) -> GeneratedPuzzle:
    definition = parse_definition(options.get("definition"))
    return assemble(definition, str(options.get("_theme") or "Color").replace("_", " ").title())


def starter_definition() -> dict:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        '<rect x="2" y="2" width="196" height="196" fill="white" stroke="black" stroke-width="4"/>'
        '<path d="M100 2V198M2 100H198" fill="none" stroke="black" stroke-width="4"/></svg>'
    ).encode()
    palette = [
        {"color": "#E74C3C", "label": "Red"}, {"color": "#F1C40F", "label": "Yellow"},
        {"color": "#2ECC71", "label": "Green"}, {"color": "#3498DB", "label": "Blue"},
    ]
    regions = []
    for index, (x0, x1, y0, y1) in enumerate(((4, 97, 4, 97), (103, 196, 4, 97), (4, 97, 103, 196), (103, 196, 103, 196))):
        regions.append({
            "id": f"r{index + 1}", "runs": [[y, x0, x1] for y in range(y0, y1 + 1)],
            "label": [(x0 + x1) // 2, (y0 + y1) // 2], "target": palette[index]["color"], "number": index + 1,
        })
    return {
        "schema": "puzzary.color.v1", "mode": "free", "width": 200, "height": 200,
        "line_art": data_url(svg, "image/svg+xml"), "palette": palette, "regions": regions,
        "allow_custom": True, "incorrect_feedback": True,
    }


def generate(theme: str, difficulty: str, source: Any, seed: str | None, options: dict | None = None) -> GeneratedPuzzle:
    options = dict(options or {})
    if not options.get("definition"):
        return assemble(starter_definition(), f"{theme.replace('_', ' ').title()} Color" if theme else "Color")
    return manual({**options, "_theme": theme})


def build_source(*_args):
    return None


def normalized_answers(payload: Any, solution: dict) -> dict[str, str]:
    supplied = getattr(payload, "answers", {}) if payload is not None else {}
    if not isinstance(supplied, dict):
        return {}
    allowed = set(solution.get("region_ids", []))
    result = {}
    for key, value in supplied.items():
        key, value = str(key), str(value).upper()
        if key == "__complete" and solution.get("mode") == "free" and value == "1":
            result[key] = value
        elif key in allowed and COLOR.fullmatch(value):
            result[key] = value
    return result


def collaboration(state: dict, action: dict, solution: dict) -> dict:
    """Apply one authoritative Group Solve action to shared Color state."""
    result = deepcopy(state if isinstance(state, dict) else {})
    answers = normalized_answers(SimpleNamespace(answers=result.get("answers", {})), solution)
    kind = str(action.get("kind", "patch"))
    if kind == "reset":
        if not action.get("_can_moderate"):
            raise ValueError("Only the group host or a moderator can reset the shared artwork.")
        return {"answers": {}}
    if kind == "check":
        if action.get("changes"):
            raise ValueError("Color checking does not change shared regions.")
        result["answers"] = answers
        return result
    if kind != "patch":
        raise ValueError("Unsupported Color group action.")

    valid_regions = set(solution.get("region_ids", []))
    mode = solution.get("mode")
    for raw_key, raw_value in action.get("changes", {}).items():
        key, value = str(raw_key), str(raw_value).upper()
        if key == "__complete":
            if mode != "free" or value not in {"", "1"}:
                raise ValueError("Invalid shared completion state.")
        elif key not in valid_regions or (value and not COLOR.fullmatch(value)):
            raise ValueError("Invalid Color region update.")
        if value:
            answers[key] = value
        else:
            answers.pop(key, None)
        if key != "__complete":
            answers.pop("__complete", None)
    result["answers"] = answers
    return result


def normalize_progress(payload: Any, solution: dict) -> dict:
    return {"answers": normalized_answers(payload, solution)}


def merge_progress(payload: Any, solution: dict, current: dict) -> dict:
    result = dict(current or {})
    answers = dict(result.get("answers", {}))
    supplied = getattr(payload, "answers", {}) if payload is not None else {}
    if isinstance(supplied, dict):
        for key, raw_value in supplied.items():
            key, value = str(key), str(raw_value).upper()
            if value == "":
                answers.pop(key, None)
            else:
                candidate = normalized_answers(SimpleNamespace(answers={key: value}), solution)
                if key in candidate:
                    answers[key] = candidate[key]
    result["answers"] = answers
    return result


def count_progress(progress: dict, solution: dict) -> tuple[int, int]:
    answers = progress.get("answers", {}) if isinstance(progress, dict) else {}
    if solution.get("mode") == "free":
        return (1 if answers.get("__complete") == "1" else 0), 1
    targets = solution.get("targets", {})
    return sum(answers.get(key) == color for key, color in targets.items()), len(targets)


def check_answer(answer: str, solution: dict) -> tuple[bool, int, int]:
    try:
        supplied = json.loads(answer or "{}")
    except json.JSONDecodeError:
        supplied = {}
    progress = normalize_progress(SimpleNamespace(answers=supplied), solution)
    matched, expected = count_progress(progress, solution)
    return matched == expected, expected, matched


def preview(print_payload: dict, _play_payload: dict, metadata: dict) -> dict:
    return {"kind": "color", "mode": print_payload.get("mode", "free"), "region_count": len(print_payload.get("regions", [])), "meta": f"{metadata.get('region_count', 0)} regions"}


offline = {}
if "offline_game_data" in PuzzleType.__dataclass_fields__:
    offline = {
        "supports_offline": True,
        "offline_progress_fields": ("answers",),
        "offline_notes": "Artwork, region geometry, palette, fills, undo, and completion checks work offline.",
        "offline_validation": "local_rules",
    }


register_puzzle_type(PuzzleType(
    slug="color", label="Color", generator=generate, source_builder=build_source,
    answer_checker=check_answer, progress_normalizer=normalize_progress, progress_merger=merge_progress,
    progress_counter=count_progress, description="Interactive and printable region coloring, with optional Color by Numbers.",
    supports_print=True, supports_web_play=True, source_requirements=(), theme_mode="free_text",
    generation_fields=(GenerationField("definition", "Color artwork and regions", "textarea", required=True, help_text="Choose an artwork file in the Color editor. Advanced users can inspect or edit the generated definition."),),
    manual_editor_fields=(GenerationField("definition", "Artwork and regions", "textarea", required=True, help_text="Use the artwork editor below, or edit the versioned JSON definition directly."),),
    manual_builder=manual, manual_editor_script="/plugins/color/static/color-editor.js?v=2",
    play_script="/plugins/color/static/color.js?v=3", router=router, preview_builder=preview,
    collaboration=collaboration, collaboration_value_limit=7,
    private_metadata_keys=("manual_editor_options",), supports_solution_reveal=False,
    print_layout=PrintLayout(slug="color", sheet_class="print-layout-color", page_size="letter", include_open_link=False, instructions="Color the artwork.", max_width_px=900),
    **offline,
))
