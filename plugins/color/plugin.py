from __future__ import annotations

import base64
import binascii
import json
import math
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
MAX_PLAYER_BACKGROUND_CHARS = 56_000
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
        is_background = bool(raw_region.get("background", False))
        if mode == "numbers" and not is_background and target not in seen_colors:
            raise ValueError(f"Region {region_id} needs a palette target color")
        regions.append({
            "id": region_id, "runs": runs, "label": [int(label[0]), int(label[1])],
            "target": target if target in seen_colors and not is_background else "",
            "number": next((index + 1 for index, item in enumerate(palette) if item["color"] == target), 0) if not is_background else 0,
            "background": is_background,
        })
    if not 1 <= len(regions) <= 1000:
        raise ValueError("Color activities need 1 to 1000 fillable regions")
    required_ids = [region["id"] for region in regions if not region["background"]]
    if not required_ids:
        raise ValueError("Color activities need at least one non-background region")
    background = parse_background_definition(definition.get("background", {}))
    progressive = parse_progressive_definition(definition.get("progressive", {}), regions, width, height)
    return {
        "schema": "puzzary.color.v1", "mode": mode, "width": width, "height": height,
        "line_art": normalized_line_art, "palette": palette, "regions": regions,
        "background_region_ids": [region["id"] for region in regions if region["background"]],
        "background_mask": {"region_ids": [region["id"] for region in regions if region["background"]]},
        "background": background,
        "progressive": progressive,
        "allow_custom": bool(definition.get("allow_custom", mode == "free")),
        "incorrect_feedback": bool(definition.get("incorrect_feedback", True)),
    }


def parse_background_definition(raw: Any) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    customizable = bool(raw.get("customizable", False))
    default = raw.get("default", {}) if isinstance(raw.get("default"), dict) else {}
    kind = str(default.get("kind", "none"))
    if kind not in {"none", "color", "image"}:
        kind = "none"
    value = ""
    if kind == "color":
        value = str(default.get("value", "")).upper()
        if not COLOR.fullmatch(value):
            raise ValueError("Default background color must use #RRGGBB")
    elif kind == "image":
        value = validate_background_image(str(default.get("value", "")), MAX_DATA_BYTES)
    fit = str(default.get("fit", "cover"))
    position = str(default.get("position", "center"))
    return {
        "customizable": customizable,
        "default": {
            "kind": kind, "value": value,
            "fit": fit if fit in {"cover", "contain", "stretch"} else "cover",
            "position": position if position in {"center", "top", "bottom", "left", "right"} else "center",
        },
    }


def validate_background_image(value: str, max_chars: int) -> str:
    if len(value) > max_chars:
        raise ValueError("Background image is too large")
    match = DATA_URL.fullmatch(value)
    if not match:
        raise ValueError("Background image must be an embedded PNG, JPEG, WebP, or sanitized SVG")
    decoded = base64.b64decode(match.group(2), validate=True)
    validated_image(decoded, match.group(1))
    return value


def region_adjacency(regions: list[dict], width: int, height: int) -> dict[str, list[str]]:
    eligible = [region for region in regions if not region.get("background")]
    owner = [-1] * (width * height)
    for index, region in enumerate(eligible):
        for y, start, end in region["runs"]:
            for x in range(start, end + 1):
                owner[y * width + x] = index
    neighbors = [set() for _region in eligible]
    # Detected fill regions are separated by the authored line pixels, so they
    # almost never touch directly.  Look across a small, scale-aware line gap
    # and connect the first region found on the other side of that outline.
    bridge = max(6, min(16, math.ceil(min(width, height) / 80)))
    for y in range(height):
        for x in range(width):
            current = owner[y * width + x]
            if current < 0:
                continue
            for dx, dy in ((1, 0), (0, 1)):
                adjacent_x, adjacent_y = x + dx, y + dy
                if adjacent_x >= width or adjacent_y >= height:
                    continue
                if owner[adjacent_y * width + adjacent_x] == current:
                    continue
                for distance in range(1, bridge + 1):
                    next_x, next_y = x + dx * distance, y + dy * distance
                    if next_x >= width or next_y >= height:
                        break
                    other = owner[next_y * width + next_x]
                    if other == current:
                        break
                    if other >= 0:
                        neighbors[current].add(other); neighbors[other].add(current)
                        break
    return {region["id"]: sorted(eligible[index]["id"] for index in values)
            for region, values in zip(eligible, neighbors)}


def adjacency_components(adjacency: dict[str, list[str]], eligible: list[str]) -> list[set[str]]:
    unseen = set(eligible)
    components = []
    while unseen:
        root = next(iter(unseen)); component = {root}; queue = [root]; unseen.remove(root)
        while queue:
            item = queue.pop()
            for neighbor in adjacency.get(item, []):
                if neighbor in unseen:
                    unseen.remove(neighbor); component.add(neighbor); queue.append(neighbor)
        components.append(component)
    return components


def connect_adjacency_components(adjacency: dict[str, list[str]], regions: list[dict]) -> dict[str, list[str]]:
    eligible_regions = [region for region in regions if not region.get("background")]
    eligible = [region["id"] for region in eligible_regions]
    labels = {region["id"]: region["label"] for region in eligible_regions}
    graph = {item: set(adjacency.get(item, [])) for item in eligible}
    components = adjacency_components(adjacency, eligible)
    while len(components) > 1:
        best = None
        for left_index, left in enumerate(components):
            for right_index in range(left_index + 1, len(components)):
                right = components[right_index]
                for left_id in left:
                    for right_id in right:
                        distance = ((labels[left_id][0] - labels[right_id][0]) ** 2
                                    + (labels[left_id][1] - labels[right_id][1]) ** 2)
                        candidate = (distance, left_id, right_id, left_index, right_index)
                        if best is None or candidate < best:
                            best = candidate
        _distance, left_id, right_id, left_index, right_index = best
        graph[left_id].add(right_id); graph[right_id].add(left_id)
        merged = components[left_index] | components[right_index]
        components = [component for index, component in enumerate(components)
                      if index not in {left_index, right_index}]
        components.append(merged)
    return {item: sorted(graph[item]) for item in eligible}


def distributed_region_order(regions: list[dict], preferred: list[str]) -> list[str]:
    by_id = {region["id"]: region for region in regions if not region.get("background")}
    remaining = set(by_id)
    result = []
    for region_id in preferred:
        if region_id in remaining:
            result.append(region_id); remaining.remove(region_id)
    if not result and remaining:
        first = min(remaining, key=lambda item: (by_id[item]["label"][0] + by_id[item]["label"][1], item))
        result.append(first); remaining.remove(first)
    while remaining:
        next_id = max(remaining, key=lambda item: (
            min((by_id[item]["label"][0] - by_id[selected]["label"][0]) ** 2
                + (by_id[item]["label"][1] - by_id[selected]["label"][1]) ** 2 for selected in result),
            item,
        ))
        result.append(next_id); remaining.remove(next_id)
    return result


def parse_progressive_definition(raw: Any, regions: list[dict], width: int, height: int) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    eligible = [region["id"] for region in regions if not region.get("background")]
    eligible_set = set(eligible)
    enabled = bool(raw.get("enabled", False))
    rule = str(raw.get("rule", "adjacent"))
    if rule not in {"adjacent", "sequential"}:
        rule = "adjacent"
    starting = list(dict.fromkeys(str(item) for item in raw.get("starting_region_ids", []) if str(item) in eligible_set))
    if not starting:
        starting = [eligible[0]]
    saved_adjacency = raw.get("adjacency")
    if enabled and rule == "adjacent" and len(starting) > 1 and isinstance(saved_adjacency, dict):
        saved_components = adjacency_components(saved_adjacency, eligible)
        if len(saved_components) == len(starting) and all(len(component.intersection(starting)) == 1 for component in saved_components):
            # Color 0.1.12 and earlier added one automatic start for every
            # disconnected component.  Once components are bridged below,
            # retain only the intended first start.
            starting = [starting[0]]
    adjacency = region_adjacency(regions, width, height)
    if enabled and rule == "adjacent":
        adjacency = connect_adjacency_components(adjacency, regions)
    sequence = list(dict.fromkeys(str(item) for item in raw.get("sequence", []) if str(item) in eligible_set))
    sequence.extend(item for item in eligible if item not in sequence)
    candidates = list(dict.fromkeys(str(item) for item in raw.get("candidate_region_ids", []) if str(item) in eligible_set))
    candidates = distributed_region_order(regions, candidates or starting)
    return {
        "enabled": enabled, "rule": rule,
        "starting_region_ids": starting, "sequence": sequence,
        "adjacency": adjacency,
        "scale_starting_regions": bool(raw.get("scale_starting_regions", False)),
        "candidate_region_ids": candidates,
    }


def assemble(definition: dict, title: str = "Color") -> GeneratedPuzzle:
    public = {**definition, "kind": "color"}
    solution = {
        "kind": "color",
        "mode": definition["mode"],
        "targets": {region["id"]: region["target"] for region in definition["regions"] if region["target"] and not region.get("background")},
        "region_ids": [region["id"] for region in definition["regions"] if not region.get("background")],
        "background_region_ids": definition["background_region_ids"],
        "background": definition["background"],
        "progressive": definition["progressive"],
    }
    prompt = "Color each numbered region using the legend." if definition["mode"] == "numbers" else "Choose colors and fill the artwork. Mark it complete when you are happy with it."
    return GeneratedPuzzle(
        title=title, prompt=prompt, print_payload=public, play_payload=public,
        solution_payload=solution, hints=["Use Undo to reverse the most recent fill.", "Zoom in for smaller regions."],
        metadata={"generator": "manual.color.v1", "mode": definition["mode"],
                  "region_count": len(definition["regions"]), "background_region_count": len(definition["background_region_ids"]),
                  "progressive_reveal": definition["progressive"]["enabled"]},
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
            "background": False,
        })
    return {
        "schema": "puzzary.color.v1", "mode": "free", "width": 200, "height": 200,
        "line_art": data_url(svg, "image/svg+xml"), "palette": palette, "regions": regions,
        "background_region_ids": [], "background_mask": {"region_ids": []},
        "background": parse_background_definition({}),
        "progressive": parse_progressive_definition({}, regions, 200, 200),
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
        key = str(key)
        raw_value = str(value)
        value = raw_value if key == "__background" else raw_value.upper()
        if key == "__complete" and solution.get("mode") == "free" and value == "1":
            result[key] = value
        elif key == "__background" and solution.get("background", {}).get("customizable"):
            normalized = normalize_player_background(str(raw_value))
            if normalized:
                result[key] = normalized
        elif key in allowed and COLOR.fullmatch(value):
            result[key] = value
    return result


def normalize_player_background(value: str) -> str:
    if not value or len(value) > MAX_PLAYER_BACKGROUND_CHARS:
        return ""
    try:
        item = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return ""
    if not isinstance(item, dict) or item.get("kind") not in {"color", "image"}:
        return ""
    kind = item["kind"]
    raw_value = str(item.get("value", ""))
    if kind == "color":
        raw_value = raw_value.upper()
        if not COLOR.fullmatch(raw_value):
            return ""
    else:
        try:
            raw_value = validate_background_image(raw_value, MAX_PLAYER_BACKGROUND_CHARS)
        except (ValueError, binascii.Error):
            return ""
    fit = str(item.get("fit", "cover"))
    position = str(item.get("position", "center"))
    return json.dumps({
        "kind": kind, "value": raw_value,
        "fit": fit if fit in {"cover", "contain", "stretch"} else "cover",
        "position": position if position in {"center", "top", "bottom", "left", "right"} else "center",
    }, separators=(",", ":"))


def background_state(answers: dict, solution: dict) -> dict:
    custom = normalize_player_background(str(answers.get("__background", "")))
    if custom:
        return json.loads(custom)
    return {"kind": "default"}


def scaled_starting_regions(progressive: dict, participants: int) -> list[str]:
    starts = list(progressive.get("starting_region_ids", []))
    if progressive.get("scale_starting_regions"):
        target = max(len(starts), max(1, participants))
        starts.extend(item for item in progressive.get("candidate_region_ids", []) if item not in starts)
        starts = starts[:target]
    return starts


def valid_reveal_fill(region_id: str, answers: dict, solution: dict) -> bool:
    value = answers.get(region_id)
    if not value:
        return False
    return solution.get("mode") == "free" or value == solution.get("targets", {}).get(region_id)


def revealed_regions(answers: dict, solution: dict, participants: int = 1, existing: Any = None) -> list[str]:
    progressive = solution.get("progressive", {})
    eligible = list(solution.get("region_ids", []))
    if not progressive.get("enabled"):
        return eligible
    # Reveal state is derived from the authored starts and valid fills.  Do not
    # trust a persisted reveal list here: a puzzle that is changed from normal
    # play to progressive play may still have the old "everything revealed"
    # state saved against it.
    revealed = set(scaled_starting_regions(progressive, participants))
    if progressive.get("rule") == "sequential":
        sequence = progressive.get("sequence", eligible)
        while True:
            painted = sum(valid_reveal_fill(item, answers, solution) for item in revealed)
            desired = min(len(sequence), len(scaled_starting_regions(progressive, participants)) + painted)
            before = len(revealed)
            for item in sequence:
                if len(revealed) >= desired:
                    break
                revealed.add(item)
            if len(revealed) == before:
                break
    else:
        while True:
            unlocked = set(revealed)
            for item in revealed:
                if valid_reveal_fill(item, answers, solution):
                    unlocked.update(progressive.get("adjacency", {}).get(item, []))
            if unlocked == revealed:
                break
            revealed = unlocked
    return [item for item in eligible if item in revealed]


def collaboration(state: dict, action: dict, solution: dict) -> dict:
    """Apply one authoritative Group Solve action to shared Color state."""
    result = deepcopy(state if isinstance(state, dict) else {})
    answers = normalized_answers(SimpleNamespace(answers=result.get("answers", {})), solution)
    kind = str(action.get("kind", "patch"))
    participants = len(action.get("_participants", [])) or 1
    before_revealed = revealed_regions(answers, solution, participants, result.get("revealed", []))
    if kind == "reset":
        if not action.get("_can_moderate"):
            raise ValueError("Only the group host or a moderator can reset the shared artwork.")
        return {"answers": {}, "revealed": revealed_regions({}, solution, participants),
                "background": background_state({}, solution)}
    if kind == "check":
        if action.get("changes"):
            raise ValueError("Color checking does not change shared regions.")
        result["answers"] = answers
        result["revealed"] = before_revealed
        result["background"] = background_state(answers, solution)
        return result
    if kind != "patch":
        raise ValueError("Unsupported Color group action.")

    valid_regions = set(solution.get("region_ids", []))
    mode = solution.get("mode")
    for raw_key, raw_value in action.get("changes", {}).items():
        key = str(raw_key)
        raw_text = str(raw_value)
        value = raw_text if key == "__background" else raw_text.upper()
        if key == "__complete":
            if mode != "free" or value not in {"", "1"}:
                raise ValueError("Invalid shared completion state.")
        elif key == "__background":
            if value and not normalize_player_background(raw_text):
                raise ValueError("Invalid shared background state.")
        elif key not in before_revealed and solution.get("progressive", {}).get("enabled"):
            raise ValueError("That Color region has not been revealed yet.")
        elif key not in valid_regions or (value and not COLOR.fullmatch(value)):
            raise ValueError("Invalid Color region update.")
        normalized_value = normalize_player_background(raw_text) if key == "__background" and value else value
        if normalized_value:
            answers[key] = normalized_value
        else:
            answers.pop(key, None)
        if key not in {"__complete", "__background"}:
            answers.pop("__complete", None)
    result["answers"] = answers
    result["revealed"] = revealed_regions(answers, solution, participants, before_revealed)
    result["background"] = background_state(answers, solution)
    return result


def normalize_progress(payload: Any, solution: dict) -> dict:
    answers = normalized_answers(payload, solution)
    return {"answers": answers, "revealed": revealed_regions(answers, solution),
            "background": background_state(answers, solution)}


def merge_progress(payload: Any, solution: dict, current: dict) -> dict:
    result = dict(current or {})
    answers = dict(result.get("answers", {}))
    supplied = getattr(payload, "answers", {}) if payload is not None else {}
    if isinstance(supplied, dict):
        for key, raw_value in supplied.items():
            key = str(key)
            raw_text = str(raw_value)
            value = raw_text if key == "__background" else raw_text.upper()
            if value == "":
                answers.pop(key, None)
            else:
                candidate = normalized_answers(SimpleNamespace(answers={key: value}), solution)
                if key in candidate:
                    answers[key] = candidate[key]
    result["answers"] = answers
    result["revealed"] = revealed_regions(answers, solution, 1, result.get("revealed", []))
    result["background"] = background_state(answers, solution)
    return result


def collaboration_setup(state: dict, _options: dict, solution: dict) -> dict:
    result = deepcopy(state if isinstance(state, dict) else {})
    answers = normalized_answers(SimpleNamespace(answers=result.get("answers", {})), solution)
    result["answers"] = answers
    result["revealed"] = revealed_regions(answers, solution)
    result["background"] = background_state(answers, solution)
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
    return {"kind": "color", "mode": print_payload.get("mode", "free"), "region_count": len(print_payload.get("regions", [])),
            "meta": f"{metadata.get('region_count', 0)} regions, {metadata.get('background_region_count', 0)} background"}


offline = {}
if "offline_game_data" in PuzzleType.__dataclass_fields__:
    offline = {
        "supports_offline": True,
        "offline_progress_fields": ("answers",),
        "offline_notes": "Artwork, background assets, progressive reveal, region geometry, palette, fills, undo, and completion checks work offline.",
        "offline_validation": "local_rules",
    }


image_export = {}
if "image_exports" in PuzzleType.__dataclass_fields__:
    from app.puzzles import ImageExport

    image_export["image_exports"] = (ImageExport("artwork", "Download artwork", offline=True),)


register_puzzle_type(PuzzleType(
    slug="color", label="Color", generator=generate, source_builder=build_source,
    answer_checker=check_answer, progress_normalizer=normalize_progress, progress_merger=merge_progress,
    progress_counter=count_progress, description="Interactive and printable region coloring, with optional Color by Numbers.",
    supports_print=True, supports_web_play=True, source_requirements=(), theme_mode="free_text",
    **({"supports_current_print": True} if "supports_current_print" in PuzzleType.__dataclass_fields__ else {}),
    generation_fields=(GenerationField("definition", "Color artwork and regions", "textarea", required=True, help_text="Choose an artwork file in the Color editor. Advanced users can inspect or edit the generated definition."),),
    manual_editor_fields=(GenerationField("definition", "Artwork and regions", "textarea", required=True, help_text="Use the artwork editor below, or edit the versioned JSON definition directly."),),
    manual_builder=manual, manual_editor_script="/plugins/color/static/color-editor.js?v=2",
    play_script="/plugins/color/static/color.js?v=10", router=router, preview_builder=preview,
    collaboration=collaboration, collaboration_setup=collaboration_setup, collaboration_value_limit=MAX_PLAYER_BACKGROUND_CHARS,
    private_metadata_keys=("manual_editor_options",), supports_solution_reveal=False,
    print_layout=PrintLayout(slug="color", sheet_class="print-layout-color", page_size="letter", include_open_link=False, instructions="Color the artwork.", max_width_px=900),
    **offline, **image_export,
))
